"""
Account and role business rules (BACKEND_PLAN.md → Feature1 → F1.5).

Every rule about logging in, staff accounts and role permissions lives here.
Views and serializers only check input shape and call these functions, so the
same rules apply whether a change comes from the API, the admin or a script.

Conventions used in this module
-------------------------------
* Functions that change data run inside `transaction.atomic()` and write their
  audit entry in that same transaction: if the change fails, no audit entry
  is left behind, and an audit entry always means the change really happened.
* Rule violations raise `DomainError` subclasses. The API turns them into
  {"error": {"code": ..., "message": ..., "details": ...}} responses.
* `actor` is always the logged-in user performing the action. The services
  check the actor's permission themselves (as well as the views), so they are
  safe to call from anywhere.
* Rows that are checked and then changed are re-read with
  `select_for_update()`. SQLite already serialises writes (IMMEDIATE
  transactions), but this keeps the code correct on PostgreSQL later.
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, password_validation
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit import actions
from apps.audit.models import AuditLog
from apps.audit.services import diff, log_event, snapshot
from apps.core.errors import DomainError

from . import permissions_catalog as catalog
from .models import Role, RolePermission, User

# Fields the Owner may change on a staff account through `update_user`.
USER_EDITABLE_FIELDS = ("first_name", "last_name", "email", "phone", "role")
# Fields a user may change on their own account through `update_own_profile`.
OWN_PROFILE_FIELDS = ("first_name", "last_name", "email", "phone")
# Fields recorded in the audit log when an account is created.
USER_AUDIT_FIELDS = ("username", "role", "first_name", "last_name", "email", "phone")

# New usernames: 3-150 characters, letters, digits, dot, underscore, hyphen.
USERNAME_ALLOWED = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")
USERNAME_MIN_LENGTH = 3

# "permission.denied" is logged at most once per user + permission in this window.
PERMISSION_DENIED_LOG_SECONDS = 60

DEACTIVATE_REASON_MIN, DEACTIVATE_REASON_MAX = 3, 200


# ===========================================================================
# Errors
# ===========================================================================
class PermissionDeniedError(DomainError):
    """The acting user's role doesn't include the permission the action needs."""

    code = "PERMISSION_DENIED"
    status_code = status.HTTP_403_FORBIDDEN
    default_message = "You don't have permission to do this."


class InvalidCredentials(DomainError):
    """Wrong username, wrong password or inactive account (deliberately one error,
    so the response doesn't reveal which usernames exist)."""

    code = "INVALID_CREDENTIALS"
    status_code = status.HTTP_401_UNAUTHORIZED
    default_message = "Incorrect username or password."


class AccountLocked(DomainError):
    """Too many failed logins in a row; login is refused until `locked_until`."""

    code = "ACCOUNT_LOCKED"
    status_code = status.HTTP_403_FORBIDDEN

    def __init__(self, locked_until):
        """Build the message with the unlock time in shop-local time, and put the
        exact time in `details.locked_until` for the frontend."""
        local = timezone.localtime(locked_until)
        super().__init__(
            f"Too many failed login attempts. Try again after {local:%H:%M}, "
            "or ask the Owner to unlock the account.",
            details={"locked_until": local.isoformat()},
        )


class OwnerOnly(DomainError):
    """Only an Owner may create, edit or act on an Owner account."""

    code = "OWNER_ONLY"
    status_code = status.HTTP_403_FORBIDDEN
    default_message = "Only an Owner can do this to an Owner account."


class CannotModifySelf(DomainError):
    """Users may not change their own role, deactivate or reset themselves."""

    code = "CANNOT_MODIFY_SELF"
    status_code = status.HTTP_409_CONFLICT
    default_message = "You can't do this to your own account."


class LastOwner(DomainError):
    """The change would leave the bakery without any active Owner."""

    code = "LAST_OWNER"
    status_code = status.HTTP_409_CONFLICT
    default_message = "There must always be at least one active Owner."


class OwnerRoleLocked(DomainError):
    """The Owner role always has every permission; it can't be adjusted."""

    code = "OWNER_ROLE_LOCKED"
    status_code = status.HTTP_409_CONFLICT
    default_message = "The Owner role always has every permission and can't be changed."


def _bad_request(code: str, message: str, details: dict | None = None) -> DomainError:
    """Build a 400 DomainError (invalid input that only the service can detect)."""
    return DomainError(
        message, code=code, details=details or {}, status_code=status.HTTP_400_BAD_REQUEST
    )


# ===========================================================================
# Internal helpers
# ===========================================================================
def require_permission(actor, code: str) -> None:
    """Raise PermissionDeniedError unless `actor` is an active, logged-in user
    whose role currently includes permission `code`.

    Public: every app's services call it, so rules hold even when a service is
    used outside the API (admin actions, imports, scripts)."""
    if actor is None or not actor.is_authenticated or not actor.has_permission_code(code):
        raise PermissionDeniedError(details={"required": code})


_require_permission = require_permission  # name used inside this module


def require_any_permission(actor, *codes: str) -> None:
    """Raise PermissionDeniedError unless the actor has at least one of `codes`
    (e.g. a cart may be used with either `sales.counter_bill` or
    `sales.wholesale_invoice`)."""
    if (
        actor is None
        or not actor.is_authenticated
        or not any(actor.has_permission_code(code) for code in codes)
    ):
        raise PermissionDeniedError(details={"required_any": list(codes)})


def _ensure_can_manage(actor, target: User, new_role: str | None = None) -> None:
    """Only an Owner may act on an Owner account or make someone an Owner.

    `new_role` is the role being given to `target`, if the action changes it.
    """
    touches_owner = target.role == Role.OWNER or new_role == Role.OWNER
    if touches_owner and actor.role != Role.OWNER:
        raise OwnerOnly()


def _ensure_not_self(actor, target: User, message: str | None = None) -> None:
    """Raise CannotModifySelf if the actor is acting on their own account."""
    if actor.pk == target.pk:
        raise CannotModifySelf(message)


def _ensure_not_last_owner(user: User) -> None:
    """Raise LastOwner if `user` is the only active Owner.

    Call this before demoting or deactivating an active Owner. The other
    Owners' rows are locked so two simultaneous changes can't both pass.
    """
    other_owners = list(
        User.objects.select_for_update()
        .filter(role=Role.OWNER, is_active=True)
        .exclude(pk=user.pk)
        .values_list("pk", flat=True)
    )
    if not other_owners:
        raise LastOwner()


def _lock_user(user: User) -> User:
    """Re-read `user` from the database with a row lock, inside the current transaction.

    Services work on this fresh copy, so they never act on stale data that a
    view loaded before another request changed it.
    """
    return User.objects.select_for_update().get(pk=user.pk)


def _validate_password(password: str, user: User, field: str) -> None:
    """Run Django's password validators (length, common, numeric, similarity).

    Raises a 400 `INVALID_PASSWORD` error with the messages under `field`.
    """
    try:
        password_validation.validate_password(password, user)
    except ValidationError as exc:
        raise _bad_request(
            "INVALID_PASSWORD", "The password is not strong enough.", {field: exc.messages}
        ) from exc


def _validate_username(username: str) -> str:
    """Trim and check a new username; return the cleaned value.

    Rules: 3-150 characters; letters, digits, '.', '_' and '-' only; not
    already taken, ignoring case ("Ravi" and "ravi" are the same account).
    The database constraint enforces uniqueness too; this check just
    reports it against the `username` field for the form.
    """
    username = (username or "").strip()
    if len(username) < USERNAME_MIN_LENGTH or len(username) > 150:
        raise _bad_request(
            "VALIDATION_ERROR",
            "Some fields are invalid.",
            {"username": [f"Use {USERNAME_MIN_LENGTH}-150 characters."]},
        )
    if not set(username) <= USERNAME_ALLOWED:
        raise _bad_request(
            "VALIDATION_ERROR",
            "Some fields are invalid.",
            {"username": ["Use only letters, digits, '.', '_' and '-'."]},
        )
    if User.objects.filter(username__iexact=username).exists():
        raise _bad_request(
            "VALIDATION_ERROR",
            "Some fields are invalid.",
            {"username": ["A user with that username already exists."]},
        )
    return username


def _full_clean(user: User) -> None:
    """Run the model's own validation (field lengths, email format, role choice,
    username unique ignoring case) and turn errors into a 400 response."""
    try:
        user.full_clean(exclude=["password"])
    except ValidationError as exc:
        raise _bad_request(
            "VALIDATION_ERROR", "Some fields are invalid.", exc.message_dict
        ) from exc


def _validate_adjustable_role(role: str) -> None:
    """Make sure `role` exists and is one whose permissions the Owner may switch."""
    if role == Role.OWNER:
        raise OwnerRoleLocked()
    if role not in catalog.ADJUSTABLE_ROLES:
        raise _bad_request("UNKNOWN_ROLE", f"Unknown role {role!r}.", {"role": role})


def _role_overrides(role: str) -> dict[str, bool]:
    """The Owner's current switches for `role` as {permission_code: allowed}."""
    return dict(RolePermission.objects.filter(role=role).values_list("permission", "allowed"))


def _now():
    """Current time (one place, so tests can reason about it)."""
    return timezone.now()


# ===========================================================================
# Tokens & sessions
# ===========================================================================
def issue_tokens(user: User) -> dict[str, str]:
    """Create a new JWT pair for `user` and return {"access": ..., "refresh": ...}.

    Extra claims `role` and `must_change_password` are for the frontend's
    convenience only; the server always re-checks both from the database.
    With the blacklist app installed, the refresh token is also recorded as
    an OutstandingToken, so `revoke_all_sessions` can end it later.
    """
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh["must_change_password"] = user.must_change_password
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


def revoke_all_sessions(user: User) -> int:
    """End every session of `user` by blacklisting all their refresh tokens.

    Their access tokens stop working too: deactivated users fail the
    `is_active` check and password changes invalidate the token's password
    hash claim (`CHECK_REVOKE_TOKEN`). Returns how many tokens were revoked.
    Used by deactivate, reset-password and change-password; not audited on
    its own (the calling action is).
    """
    tokens = OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True)
    revoked = [BlacklistedToken(token=t) for t in tokens]
    BlacklistedToken.objects.bulk_create(revoked, ignore_conflicts=True)
    return len(revoked)


@transaction.atomic
def logout(user: User, refresh_token: str) -> None:
    """Log `user` out by blacklisting the refresh token they send.

    Rules: the token must be valid (not expired, not already blacklisted) and
    must belong to `user`; you can't log someone else out with their token.
    Audit: auth.logout.
    """
    try:
        token = RefreshToken(refresh_token)
    except TokenError as exc:
        raise _bad_request("TOKEN_NOT_VALID", str(exc)) from exc
    if str(token.get(jwt_settings.USER_ID_CLAIM)) != str(user.pk):
        raise _bad_request("TOKEN_USER_MISMATCH", "This token belongs to another user.")
    token.blacklist()
    log_event(actions.AUTH_LOGOUT, actor=user, target=user)


# ===========================================================================
# Login
# ===========================================================================
def authenticate_user(username: str, password: str) -> User:
    """Check a username and password; return the user or raise.

    Steps:
      1. Find the account, ignoring case ("Ravi" logs in as "ravi").
      2. If it is locked, refuse even a correct password (ACCOUNT_LOCKED).
      3. Check the password with Django's `authenticate` (which also refuses
         inactive accounts and takes the same time for unknown usernames).
      4. On failure: count the failure; after LOGIN_MAX_FAILED_ATTEMPTS in a
         row, lock the account for LOGIN_LOCKOUT_MINUTES.
      5. On success: reset the failure counter and set `last_login`.

    Errors: INVALID_CREDENTIALS (401) for every kind of wrong login, so the
    reply doesn't reveal which usernames exist; ACCOUNT_LOCKED (403).
    Audit: auth.login (SUCCESS/FAILURE), auth.account_locked.

    Note: this function is NOT wrapped in one transaction. Failed attempts
    must be saved *and then* the error raised; inside a single atomic block
    the error would roll back the failure counter and its audit entry.
    `must_change_password` doesn't block login: the user needs to log in to
    change the password (the API blocks everything else until they do).
    """
    username = (username or "").strip()
    candidate = User.objects.filter(username__iexact=username).first() if username else None

    if candidate is not None and candidate.is_locked:
        _record_login_failure(username, candidate, reason="locked", count_attempt=False)
        raise AccountLocked(candidate.locked_until)

    user = authenticate(
        request=None,
        username=candidate.username if candidate else username,
        password=password,
    )

    if user is None:
        if candidate is None:
            reason = "unknown_user"
        elif not candidate.is_active:
            reason = "inactive"
        else:
            reason = "wrong_password"
        locked_until = _record_login_failure(
            username, candidate, reason=reason, count_attempt=(reason == "wrong_password")
        )
        if locked_until is not None:
            raise AccountLocked(locked_until)
        raise InvalidCredentials()

    return _record_login_success(user)


@transaction.atomic
def _record_login_failure(
    username: str, candidate: User | None, *, reason: str, count_attempt: bool
):
    """Save a failed login: audit entry, failure counter and maybe a lock.

    `candidate` is the account the username matched (None if none did).
    Only wrong passwords on active accounts are counted towards the lock.
    A lock that has already expired starts a fresh count.
    Returns the new `locked_until` if this failure locked the account, else None.

    The audit entry has no actor (we don't know who typed it); the account
    is recorded as the target and the typed username in metadata.
    """
    metadata = {"attempted_username": username[:150], "reason": reason}
    locked_until = None

    if candidate is not None and count_attempt:
        account = _lock_user(candidate)
        now = _now()
        if account.locked_until is not None and account.locked_until <= now:
            # The previous lock has run out: start counting again from zero.
            account.failed_login_attempts = 0
            account.locked_until = None
        account.failed_login_attempts += 1
        metadata["failed_attempts"] = account.failed_login_attempts
        if account.failed_login_attempts >= settings.LOGIN_MAX_FAILED_ATTEMPTS:
            account.locked_until = locked_until = now + timedelta(
                minutes=settings.LOGIN_LOCKOUT_MINUTES
            )
        account.save(update_fields=["failed_login_attempts", "locked_until"])

    log_event(
        actions.AUTH_LOGIN, target=candidate, metadata=metadata, status=AuditLog.Status.FAILURE
    )
    if locked_until is not None:
        log_event(
            actions.AUTH_ACCOUNT_LOCKED,
            target=candidate,
            metadata={
                "locked_until": locked_until.isoformat(),
                "failed_attempts": metadata["failed_attempts"],
            },
        )
    return locked_until


@transaction.atomic
def _record_login_success(user: User) -> User:
    """Save a successful login: reset the failure counter, set `last_login`,
    write the audit entry. Returns the refreshed user."""
    account = _lock_user(user)
    account.failed_login_attempts = 0
    account.locked_until = None
    account.last_login = _now()
    account.save(update_fields=["failed_login_attempts", "locked_until", "last_login"])
    log_event(actions.AUTH_LOGIN, actor=account, target=account)
    return account


# ===========================================================================
# Own account (any logged-in user)
# ===========================================================================
@transaction.atomic
def change_own_password(user: User, old_password: str, new_password: str) -> dict[str, str]:
    """A user changes their own password; returns a fresh token pair.

    Rules:
      * the current password must be correct (WRONG_PASSWORD);
      * the new one must pass Django's validators (INVALID_PASSWORD) and
        differ from the current one (SAME_PASSWORD);
      * clears `must_change_password` (this is how the forced first-login
        change is completed) and records `password_changed_at`;
      * ends every existing session, then issues new tokens for this one.
    Audit: auth.password_changed.
    """
    account = _lock_user(user)
    if not account.check_password(old_password):
        raise _bad_request(
            "WRONG_PASSWORD",
            "The current password is incorrect.",
            {"old_password": ["The current password is incorrect."]},
        )
    if old_password == new_password:
        raise _bad_request(
            "SAME_PASSWORD",
            "The new password must be different from the current one.",
            {"new_password": ["Choose a password you haven't just used."]},
        )
    _validate_password(new_password, account, field="new_password")

    was_forced = account.must_change_password
    account.set_password(new_password)
    account.must_change_password = False
    account.password_changed_at = _now()
    account.save(update_fields=["password", "must_change_password", "password_changed_at"])

    revoked = revoke_all_sessions(account)
    log_event(
        actions.AUTH_PASSWORD_CHANGED,
        actor=account,
        target=account,
        metadata={"was_required": was_forced, "sessions_ended": revoked},
    )
    return issue_tokens(account)


@transaction.atomic
def update_own_profile(user: User, **fields) -> User:
    """A user edits their own name, email or phone (the "My profile" screen).

    Role, username, active status and security fields can't be changed here;
    passing any other field is an error (UNKNOWN_FIELD).
    Audit: user.updated (only if something actually changed).
    """
    unknown = set(fields) - set(OWN_PROFILE_FIELDS)
    if unknown:
        raise _bad_request(
            "UNKNOWN_FIELD",
            "These fields can't be changed on your own profile.",
            {"fields": sorted(unknown)},
        )
    account = _lock_user(user)
    before = snapshot(account, OWN_PROFILE_FIELDS)
    for name, value in fields.items():
        value = (value or "").strip()
        if name == "email":
            value = User.objects.normalize_email(value)
        setattr(account, name, value)
    _full_clean(account)
    changes = diff(before, snapshot(account, OWN_PROFILE_FIELDS))
    if changes:
        account.save(update_fields=list(changes))
        log_event(actions.USER_UPDATED, actor=account, target=account, changes=changes)
    return account


# ===========================================================================
# Staff accounts (Owner: `users.manage`)
# ===========================================================================
@transaction.atomic
def create_user(
    actor: User,
    *,
    username: str,
    password: str,
    role: str = Role.EMPLOYEE,
    first_name: str = "",
    last_name: str = "",
    email: str = "",
    phone: str = "",
) -> User:
    """Create a staff account with a temporary password.

    Rules:
      * needs `users.manage`;
      * new accounts are Employees unless another role is given;
      * only an Owner can create another Owner (OWNER_ONLY);
      * username: 3-150 of letters/digits/._-, unique ignoring case;
      * the password must pass the validators; it is temporary, so the
        user must change it at first login (`must_change_password=True`).
    Audit: user.created (with the initial values; never the password).
    """
    _require_permission(actor, "users.manage")
    username = _validate_username(username)
    new_user = User(
        username=username,
        role=role,
        first_name=(first_name or "").strip(),
        last_name=(last_name or "").strip(),
        email=User.objects.normalize_email((email or "").strip()),
        phone=(phone or "").strip(),
        must_change_password=True,
    )
    _ensure_can_manage(actor, new_user, new_role=role)
    _full_clean(new_user)
    _validate_password(password, new_user, field="password")

    new_user.set_password(password)
    new_user.password_changed_at = _now()
    new_user.save()

    log_event(
        actions.USER_CREATED,
        actor=actor,
        target=new_user,
        changes=diff({}, snapshot(new_user, USER_AUDIT_FIELDS), USER_AUDIT_FIELDS),
    )
    return new_user


@transaction.atomic
def update_user(actor: User, user: User, **fields) -> User:
    """The Owner edits a staff account: name, email, phone and/or role.

    Rules:
      * needs `users.manage`; only USER_EDITABLE_FIELDS may be passed;
      * only an Owner may edit an Owner or make someone an Owner (OWNER_ONLY);
      * nobody can change their own role (CANNOT_MODIFY_SELF);
      * demoting an active Owner must leave another active Owner (LAST_OWNER).
    A role change takes effect on the user's next request (permissions are
    read from the database each time), so their sessions are kept.
    Audit: user.updated for profile fields and a separate user.role_changed
    for the role, each only if something actually changed.
    """
    _require_permission(actor, "users.manage")
    unknown = set(fields) - set(USER_EDITABLE_FIELDS)
    if unknown:
        raise _bad_request(
            "UNKNOWN_FIELD", "These fields can't be changed here.", {"fields": sorted(unknown)}
        )

    account = _lock_user(user)
    new_role = fields.get("role", account.role)
    _ensure_can_manage(actor, account, new_role=new_role)

    role_changing = new_role != account.role
    if role_changing:
        _ensure_not_self(actor, account, "You can't change your own role.")
        if account.role == Role.OWNER and account.is_active:
            _ensure_not_last_owner(account)

    before = snapshot(account, USER_EDITABLE_FIELDS)
    for name, value in fields.items():
        value = value if name == "role" else (value or "").strip()
        if name == "email":
            value = User.objects.normalize_email(value)
        setattr(account, name, value)
    _full_clean(account)
    changes = diff(before, snapshot(account, USER_EDITABLE_FIELDS))
    if not changes:
        return account

    account.save(update_fields=list(changes))  # save() adds is_staff/is_superuser on role change
    role_change = changes.pop("role", None)
    if changes:
        log_event(actions.USER_UPDATED, actor=actor, target=account, changes=changes)
    if role_change:
        log_event(
            actions.USER_ROLE_CHANGED, actor=actor, target=account, changes={"role": role_change}
        )
    return account


@transaction.atomic
def deactivate_user(actor: User, user: User, reason: str) -> User:
    """Switch off a staff account (people leave; accounts are never deleted).

    Rules:
      * needs `users.manage`; a reason of 3-200 characters is required;
      * you can't deactivate yourself (CANNOT_MODIFY_SELF);
      * only an Owner can deactivate an Owner (OWNER_ONLY), and never the
        last active Owner (LAST_OWNER);
      * all the user's sessions end immediately;
      * deactivating an already inactive account does nothing.
    Audit: user.deactivated with the reason and number of sessions ended.
    """
    _require_permission(actor, "users.manage")
    reason = (reason or "").strip()
    if not DEACTIVATE_REASON_MIN <= len(reason) <= DEACTIVATE_REASON_MAX:
        raise _bad_request(
            "VALIDATION_ERROR",
            "Some fields are invalid.",
            {
                "reason": [
                    f"Give a reason of {DEACTIVATE_REASON_MIN}-{DEACTIVATE_REASON_MAX} characters."
                ]
            },
        )
    account = _lock_user(user)
    _ensure_not_self(actor, account, "You can't deactivate your own account.")
    _ensure_can_manage(actor, account)
    if not account.is_active:
        return account
    if account.role == Role.OWNER:
        _ensure_not_last_owner(account)

    account.is_active = False
    account.save(update_fields=["is_active"])
    revoked = revoke_all_sessions(account)
    log_event(
        actions.USER_DEACTIVATED,
        actor=actor,
        target=account,
        changes={"is_active": [True, False]},
        metadata={"reason": reason, "sessions_ended": revoked},
    )
    return account


@transaction.atomic
def activate_user(actor: User, user: User) -> User:
    """Switch a deactivated staff account back on.

    Rules: needs `users.manage`; only an Owner can reactivate an Owner;
    activating an already active account does nothing. The user logs in
    again with their existing password.
    Audit: user.activated.
    """
    _require_permission(actor, "users.manage")
    account = _lock_user(user)
    _ensure_can_manage(actor, account)
    if account.is_active:
        return account
    account.is_active = True
    account.save(update_fields=["is_active"])
    log_event(
        actions.USER_ACTIVATED, actor=actor, target=account, changes={"is_active": [False, True]}
    )
    return account


@transaction.atomic
def reset_password(actor: User, user: User, new_password: str) -> User:
    """The Owner sets a temporary password for a staff member who forgot theirs.

    Rules:
      * needs `users.manage`; only an Owner can reset an Owner's password;
      * not for your own account: use `change_own_password` (CANNOT_MODIFY_SELF);
      * the password must pass the validators;
      * the user must change it at next login (`must_change_password=True`);
      * the account is unlocked and all existing sessions end.
    Audit: user.password_reset (never the password itself).
    """
    _require_permission(actor, "users.manage")
    account = _lock_user(user)
    _ensure_not_self(actor, account, "Use 'change password' for your own account.")
    _ensure_can_manage(actor, account)
    _validate_password(new_password, account, field="new_password")

    account.set_password(new_password)
    account.must_change_password = True
    account.password_changed_at = _now()
    account.failed_login_attempts = 0
    account.locked_until = None
    account.save(
        update_fields=[
            "password",
            "must_change_password",
            "password_changed_at",
            "failed_login_attempts",
            "locked_until",
        ]
    )
    revoked = revoke_all_sessions(account)
    log_event(
        actions.USER_PASSWORD_RESET,
        actor=actor,
        target=account,
        metadata={"sessions_ended": revoked},
    )
    return account


@transaction.atomic
def unlock_user(actor: User, user: User) -> User:
    """Lift a login lock (and clear the failure count) before it runs out.

    Rules: needs `users.manage`; only an Owner can unlock an Owner; an
    account with no lock and no failures is left as it is.
    Audit: user.unlocked, with the lock and failure count that were cleared.
    """
    _require_permission(actor, "users.manage")
    account = _lock_user(user)
    _ensure_can_manage(actor, account)
    if account.locked_until is None and account.failed_login_attempts == 0:
        return account
    metadata = {
        "was_locked_until": account.locked_until.isoformat() if account.locked_until else None,
        "failed_attempts": account.failed_login_attempts,
    }
    account.failed_login_attempts = 0
    account.locked_until = None
    account.save(update_fields=["failed_login_attempts", "locked_until"])
    log_event(actions.USER_UNLOCKED, actor=actor, target=account, metadata=metadata)
    return account


# ===========================================================================
# Roles & permissions (Owner: `roles.manage`)
# ===========================================================================
def get_effective_permissions(user: User) -> frozenset[str]:
    """The permission codes `user` has right now: their role's defaults with
    the Owner's switches applied; every code for an Owner; none if inactive."""
    return user.get_permissions()


def describe_role(role: str) -> dict:
    """Everything the roles screen needs about one role:

    role, label, editable (False for Owner), defaults, overrides
    ({code: allowed}), permissions (effective, sorted) and user_count
    (active users with this role).
    """
    if role not in Role.values:
        raise _bad_request("UNKNOWN_ROLE", f"Unknown role {role!r}.", {"role": role})
    if role == Role.OWNER:
        defaults, overrides = catalog.ALL_PERMISSIONS, {}
    else:
        defaults, overrides = catalog.DEFAULT_ROLE_PERMISSIONS[role], _role_overrides(role)
    return {
        "role": role,
        "label": Role(role).label,
        "editable": role != Role.OWNER,
        "defaults": sorted(defaults),
        "overrides": dict(sorted(overrides.items())),
        "permissions": sorted(catalog.effective_permissions(role, overrides)),
        "user_count": User.objects.filter(role=role, is_active=True).count(),
    }


@transaction.atomic
def set_role_permissions(actor: User, role: str, changes: dict[str, bool | None]) -> dict:
    """The Owner switches permissions on/off for a role; returns `describe_role(role)`.

    `changes` maps permission code -> True (give), False (take away) or
    None (back to the role's default). A switch that equals the default is
    stored as "no row", so the table only holds real differences.

    Rules:
      * needs `roles.manage`;
      * the Owner role can't be changed (OWNER_ROLE_LOCKED);
      * unknown codes (UNKNOWN_PERMISSION) and Owner-only codes
        (PERMISSION_LOCKED) are rejected; values must be true/false/null;
      * takes effect on each affected user's next request.
    Audit: role.permissions_changed with {"added": [...], "removed": [...]}
    (only if the effective permissions actually changed).
    """
    _require_permission(actor, "roles.manage")
    _validate_adjustable_role(role)
    if not isinstance(changes, dict) or not changes:
        raise _bad_request(
            "VALIDATION_ERROR",
            "Give at least one permission to change.",
            {"permissions": ["This field is required."]},
        )

    unknown = sorted(c for c in changes if not catalog.is_known(c))
    if unknown:
        raise _bad_request(
            "UNKNOWN_PERMISSION", "Unknown permission code(s).", {"permissions": unknown}
        )
    locked = sorted(c for c in changes if not catalog.is_switchable(c))
    if locked:
        raise _bad_request(
            "PERMISSION_LOCKED",
            "These permissions are Owner-only and can't be given to other roles.",
            {"permissions": locked},
        )
    bad_values = sorted(c for c, v in changes.items() if v not in (True, False, None))
    if bad_values:
        raise _bad_request(
            "VALIDATION_ERROR",
            "Each value must be true, false or null.",
            {"permissions": bad_values},
        )

    before = catalog.effective_permissions(role, _role_overrides(role))
    defaults = catalog.DEFAULT_ROLE_PERMISSIONS[role]
    for code, allowed in changes.items():
        if allowed is None or allowed == (code in defaults):
            RolePermission.objects.filter(role=role, permission=code).delete()
        else:
            RolePermission.objects.update_or_create(
                role=role, permission=code, defaults={"allowed": allowed, "updated_by": actor}
            )
    after = catalog.effective_permissions(role, _role_overrides(role))

    _log_role_change(actor, role, before, after, reset=False)
    return describe_role(role)


@transaction.atomic
def reset_role_permissions(actor: User, role: str) -> dict:
    """Put a role back to its default permissions (removes all the Owner's
    switches for it); returns `describe_role(role)`.

    Rules: needs `roles.manage`; not for the Owner role.
    Audit: role.permissions_changed with metadata reset=true (only if
    something actually changed).
    """
    _require_permission(actor, "roles.manage")
    _validate_adjustable_role(role)
    before = catalog.effective_permissions(role, _role_overrides(role))
    RolePermission.objects.filter(role=role).delete()
    after = catalog.DEFAULT_ROLE_PERMISSIONS[role]
    _log_role_change(actor, role, before, after, reset=True)
    return describe_role(role)


def _log_role_change(actor: User, role: str, before, after, *, reset: bool) -> None:
    """Write role.permissions_changed if the effective permission set changed."""
    added, removed = sorted(after - before), sorted(before - after)
    if not added and not removed:
        return
    log_event(
        actions.ROLE_PERMISSIONS_CHANGED,
        actor=actor,
        target_repr=f"Role: {Role(role).label}",
        changes={"added": added, "removed": removed},
        metadata={"role": role, "reset": reset},
    )


# ===========================================================================
# Permission denials (called by the DRF permission classes)
# ===========================================================================
def record_permission_denied(user: User, permission: str, path: str = "") -> bool:
    """Audit that a logged-in user tried something their role doesn't allow.

    Helps the Owner spot a role set up too tightly (or misuse). Logged at most
    once per user + permission every PERMISSION_DENIED_LOG_SECONDS, so a
    screen that retries can't flood the log. Returns True if an entry was written.
    Audit: permission.denied (status FAILURE).
    """
    if user is None or not user.is_authenticated:
        return False
    key = f"audit:denied:{user.pk}:{permission}"
    if not cache.add(key, 1, timeout=PERMISSION_DENIED_LOG_SECONDS):
        return False
    log_event(
        actions.PERMISSION_DENIED,
        actor=user,
        status=AuditLog.Status.FAILURE,
        metadata={"permission": permission, "path": path[:200]},
    )
    return True
