"""
Accounts serializers (BACKEND_PLAN.md → Feature1 → F1.7).

Serializers only check the *shape* of input (types, lengths, choices) and
shape the output. Every business rule (lockout, Owner protection, last
Owner, password strength, audit logging, ...) is applied by
`apps/accounts/services.py`, which the serializers call from `save()`.

Each serializer's docstring lists:
  * Writable fields  - accepted in the request body.
  * Read-only fields - only ever returned in the response; if a client sends
                       them they are silently ignored (DRF drops read-only
                       input), so e.g. a user can't change their own role by
                       adding "role" to a profile update.
  * Write-only fields - accepted but never returned (passwords, tokens).

Serializers that change data need `context={"request": request}` (the acting
user is `request.user`); DRF's generic views pass it automatically.
"""

from django.core.exceptions import ImproperlyConfigured
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import (
    PasswordField,
    TokenObtainPairSerializer,
    TokenRefreshSerializer,
)
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import get_md5_hash_password

from . import services
from .models import Role, User


def _password_field(**kwargs):
    """A write-only password input. Whitespace is kept (never trimmed), so the
    password that is checked is exactly the one the user typed."""
    return serializers.CharField(
        write_only=True, trim_whitespace=False, style={"input_type": "password"}, **kwargs
    )


class ActorMixin:
    """Gives serializers `self.actor`: the logged-in user making the request."""

    @property
    def actor(self) -> User:
        """The acting user, taken from `context["request"].user`."""
        request = self.context.get("request")
        if request is None:
            raise ImproperlyConfigured(
                f"{type(self).__name__} needs context={{'request': request}} to know who acts."
            )
        return request.user


# ===========================================================================
# Own account
# ===========================================================================
class MeSerializer(serializers.ModelSerializer):
    """The logged-in user's own profile (GET/PATCH auth/me/, and `user` in the login reply).

    Writable fields:
        first_name, last_name, email, phone
    Read-only fields:
        id                    - database id.
        username              - the login name; only set when the account is created.
        full_name             - "first last", calculated.
        role                  - only the Owner can change roles (users/ endpoints),
                                never the user themselves.
        role_label            - human name of the role, e.g. "Cashier".
        must_change_password  - set by the system after create/reset; cleared
                                only by changing the password.
        permissions           - effective permission codes (role defaults +
                                Owner switches), sorted; the frontend uses them
                                to show or hide screens.
        last_login            - set by the login service.

    Saving calls `services.update_own_profile` (audited as user.updated).
    """

    full_name = serializers.SerializerMethodField()
    role_label = serializers.CharField(read_only=True)
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "full_name",
            "email",
            "phone",
            "role",
            "role_label",
            "must_change_password",
            "permissions",
            "last_login",
        ]
        read_only_fields = ["id", "username", "role", "must_change_password", "last_login"]

    def get_full_name(self, obj) -> str:
        """First and last name joined, or "" if neither is set."""
        return obj.get_full_name()

    def get_permissions(self, obj) -> list[str]:
        """The user's effective permission codes, sorted alphabetically."""
        return sorted(services.get_effective_permissions(obj))

    def update(self, instance, validated_data):
        """Save profile changes through the service (validation + audit)."""
        return services.update_own_profile(instance, **validated_data)


class LoginSerializer(TokenObtainPairSerializer):
    """POST auth/token/: log in with username + password.

    Writable (write-only) fields:
        username   - matched ignoring case.
        password   - never returned, never trimmed.
    Read-only fields (response only):
        access     - short-lived JWT for the Authorization header.
        refresh    - longer-lived JWT to get new access tokens / log out.
        user       - the profile (MeSerializer), incl. role and permissions.

    `services.authenticate_user` applies the lockout rules and writes the
    audit entries. Errors: INVALID_CREDENTIALS (401), ACCOUNT_LOCKED (403).
    """

    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)
    user = MeSerializer(read_only=True)

    def __init__(self, *args, **kwargs):
        """Replace simplejwt's password field with one that doesn't trim whitespace."""
        super().__init__(*args, **kwargs)
        self.fields["password"] = PasswordField(trim_whitespace=False)

    def validate(self, attrs):
        """Authenticate through the service and build the reply (tokens + profile).

        Deliberately doesn't call simplejwt's own `validate`: the service does
        the password check, lockout, `last_login` and audit in one place.
        """
        user = services.authenticate_user(attrs[self.username_field], attrs["password"])
        self.user = user
        tokens = services.issue_tokens(user)
        return {**tokens, "user": MeSerializer(user, context=self.context).data}


class RefreshSerializer(TokenRefreshSerializer):
    """POST auth/token/refresh/: swap a refresh token for a new token pair.

    Writable (write-only in practice) fields:
        refresh   - the current refresh token. It is blacklisted once used
                    (rotation), so each refresh token works only once.
    Read-only fields (response only):
        access    - a new access token.
        refresh   - a new refresh token (replaces the one sent).

    On top of simplejwt's checks (signature, expiry, blacklist, active user)
    this also refuses:
      * a user whose account is locked after failed logins (ACCOUNT_LOCKED);
      * a token issued before the user's password was last changed or reset
        (TOKEN_NOT_VALID). Those are blacklisted anyway, this is a second guard.
    """

    def validate(self, attrs):
        """Run the extra checks, then let simplejwt rotate the token."""
        token = RefreshToken(attrs["refresh"])  # TokenError -> 401 in the view
        user = User.objects.filter(pk=token.get(jwt_settings.USER_ID_CLAIM)).first()
        if user is None or not user.is_active:
            raise InvalidToken("This account is not active.")
        if user.is_locked:
            raise services.AccountLocked(user.locked_until)
        if jwt_settings.CHECK_REVOKE_TOKEN and token.get(
            jwt_settings.REVOKE_TOKEN_CLAIM
        ) != get_md5_hash_password(user.password):
            raise InvalidToken("The password has been changed since this token was issued.")
        return super().validate(attrs)


class LogoutSerializer(ActorMixin, serializers.Serializer):
    """POST auth/logout/: end this session.

    Writable (write-only) fields:
        refresh   - the refresh token to blacklist; must belong to the caller.
    Read-only fields:
        none (the endpoint answers 205 with no body).

    `save()` calls `services.logout` (audited as auth.logout).
    """

    refresh = serializers.CharField(write_only=True)

    def save(self, **kwargs):
        """Blacklist the token through the service. Returns None."""
        services.logout(self.actor, self.validated_data["refresh"])


class ChangePasswordSerializer(ActorMixin, serializers.Serializer):
    """POST auth/change-password/: change your own password.

    Writable (write-only) fields:
        old_password   - the current password.
        new_password   - must pass the password rules and differ from the old one.
    Read-only fields (response only):
        access, refresh - a fresh token pair; every older session has been ended.

    `save()` calls `services.change_own_password`, which also clears
    `must_change_password` (audited as auth.password_changed).
    Errors: WRONG_PASSWORD, SAME_PASSWORD, INVALID_PASSWORD (400).
    """

    old_password = _password_field()
    new_password = _password_field()
    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)

    def save(self, **kwargs):
        """Change the password through the service; return and keep the new tokens,
        so `serializer.data` is {"access": ..., "refresh": ...}."""
        tokens = services.change_own_password(
            self.actor,
            self.validated_data["old_password"],
            self.validated_data["new_password"],
        )
        self.instance = tokens
        return tokens


# ===========================================================================
# Staff accounts (Owner: users.manage)
# ===========================================================================
class UserListSerializer(serializers.ModelSerializer):
    """One row in the staff list (GET users/).

    Writable fields:
        none - this serializer is output only.
    Read-only fields (all of them):
        id, username, full_name, role, role_label, phone,
        is_active             - False once deactivated (accounts are never deleted).
        is_locked             - True while a login lock is in force.
        must_change_password  - True until the user replaces a temporary password.
        last_login, date_joined
    """

    full_name = serializers.SerializerMethodField()
    role_label = serializers.CharField(read_only=True)
    is_locked = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "full_name",
            "role",
            "role_label",
            "phone",
            "is_active",
            "is_locked",
            "must_change_password",
            "last_login",
            "date_joined",
        ]
        read_only_fields = fields

    def get_full_name(self, obj) -> str:
        """First and last name joined, or "" if neither is set."""
        return obj.get_full_name()


class UserDetailSerializer(UserListSerializer):
    """One staff account in full (GET users/{id}/ and the reply to every user action).

    Writable fields:
        none - output only. Changes go through UserCreate/UserUpdate/
        ResetPassword/Deactivate serializers.
    Read-only fields (all of them):
        everything in UserListSerializer, plus
        first_name, last_name, email,
        locked_until           - when the current lock ends (null if not locked).
        failed_login_attempts  - wrong passwords in a row.
        password_changed_at    - last change or reset.
        permissions            - effective permission codes, sorted.
    """

    permissions = serializers.SerializerMethodField()

    class Meta(UserListSerializer.Meta):
        fields = [
            *UserListSerializer.Meta.fields,
            "first_name",
            "last_name",
            "email",
            "locked_until",
            "failed_login_attempts",
            "password_changed_at",
            "permissions",
        ]
        read_only_fields = fields

    def get_permissions(self, obj) -> list[str]:
        """The user's effective permission codes, sorted alphabetically."""
        return sorted(services.get_effective_permissions(obj))


class UserCreateSerializer(ActorMixin, serializers.Serializer):
    """POST users/: the Owner creates a staff account.

    Writable fields:
        username     - required; 3-150 letters/digits/._-; unique ignoring case
                       (checked by the service).
        role         - optional, defaults to EMPLOYEE; only an Owner can create an Owner.
        first_name, last_name, email, phone - optional.
    Write-only fields:
        password     - the temporary password; never returned. The user must
                       change it at first login.
    Read-only fields:
        none are accepted; the response is the new account as
        UserDetailSerializer (id, is_active, must_change_password, ... are
        all set by the system).

    `save()` calls `services.create_user` (audited as user.created).
    """

    username = serializers.CharField(max_length=150)
    password = _password_field()
    role = serializers.ChoiceField(choices=Role.choices, default=Role.EMPLOYEE)
    first_name = serializers.CharField(max_length=150, allow_blank=True, default="")
    last_name = serializers.CharField(max_length=150, allow_blank=True, default="")
    email = serializers.EmailField(allow_blank=True, default="")
    phone = serializers.CharField(max_length=20, allow_blank=True, default="")

    def create(self, validated_data):
        """Create the account through the service."""
        return services.create_user(self.actor, **validated_data)

    def to_representation(self, instance):
        """Reply with the full account (UserDetailSerializer)."""
        return UserDetailSerializer(instance, context=self.context).data


class UserUpdateSerializer(ActorMixin, serializers.Serializer):
    """PATCH users/{id}/: the Owner edits a staff account. Send only what changes.

    Writable fields (all optional):
        first_name, last_name, email, phone,
        role         - nobody can change their own role; only an Owner can
                       make or edit an Owner; the last active Owner can't be demoted.
    Read-only fields:
        username     - fixed once the account exists.
        is_active    - changed only by the deactivate/activate actions.
        password     - changed only by reset-password / change-password.
        everything else in the response (UserDetailSerializer).

    `save()` calls `services.update_user` (audited as user.updated and/or
    user.role_changed).
    """

    first_name = serializers.CharField(max_length=150, allow_blank=True, required=False)
    last_name = serializers.CharField(max_length=150, allow_blank=True, required=False)
    email = serializers.EmailField(allow_blank=True, required=False)
    phone = serializers.CharField(max_length=20, allow_blank=True, required=False)
    role = serializers.ChoiceField(choices=Role.choices, required=False)

    def update(self, instance, validated_data):
        """Apply the changes through the service."""
        return services.update_user(self.actor, instance, **validated_data)

    def to_representation(self, instance):
        """Reply with the full account (UserDetailSerializer)."""
        return UserDetailSerializer(instance, context=self.context).data


class ResetPasswordSerializer(ActorMixin, serializers.Serializer):
    """POST users/{id}/reset-password/: the Owner sets a temporary password.

    Writable (write-only) fields:
        new_password - must pass the password rules; never returned.
    Read-only fields:
        none (the endpoint answers 204). The user's must_change_password is
        set, their lock is cleared and all their sessions end.

    Use with the target account as the instance:
        ResetPasswordSerializer(user, data=..., context=...)
    `save()` calls `services.reset_password` (audited as user.password_reset).
    """

    new_password = _password_field()

    def update(self, instance, validated_data):
        """Reset the password through the service."""
        return services.reset_password(self.actor, instance, validated_data["new_password"])


class ForgotPasswordSerializer(ActorMixin, serializers.Serializer):
    """POST auth/forgot-password/: the Owner sets a temporary password for a
    staff member who forgot theirs (there is no email/SMS reset; see plan F1.1).

    Writable fields:
        username      - the staff member's login name (matched ignoring case).
    Write-only fields:
        new_password  - the temporary password; must pass the password rules;
                        never returned.
    Read-only fields:
        none (the endpoint answers 204). The user must change the password at
        their next login, their login lock is cleared, and **all their
        sessions end**: every refresh token is blacklisted and every access
        token stops working.

    `save()` calls `services.reset_password` (audited as user.password_reset).
    The Owner can't use this on their own account: use change-password.
    """

    username = serializers.CharField(max_length=150)
    new_password = _password_field()

    def validate_username(self, value):
        """Find the account; keep it for `save()`. Unknown username -> 400."""
        user = User.objects.filter(username__iexact=value.strip()).first()
        if user is None:
            raise serializers.ValidationError("No staff account has this username.")
        self._target = user
        return user.username

    def save(self, **kwargs):
        """Reset the password through the service. Returns the staff account."""
        self.instance = services.reset_password(
            self.actor, self._target, self.validated_data["new_password"]
        )
        return self.instance

    def to_representation(self, instance):
        """Nothing is returned (204); kept empty so passwords can never leak."""
        return {}


class DeactivateSerializer(ActorMixin, serializers.Serializer):
    """POST users/{id}/deactivate/: switch off a staff account.

    Writable fields:
        reason   - required, 3-200 characters; stored in the audit log.
    Read-only fields:
        everything in the response (UserDetailSerializer); is_active becomes False.

    Use with the target account as the instance. `save()` calls
    `services.deactivate_user` (audited as user.deactivated).
    """

    reason = serializers.CharField(
        min_length=services.DEACTIVATE_REASON_MIN, max_length=services.DEACTIVATE_REASON_MAX
    )

    def update(self, instance, validated_data):
        """Deactivate through the service (ends all the user's sessions)."""
        return services.deactivate_user(self.actor, instance, validated_data["reason"])

    def to_representation(self, instance):
        """Reply with the full account (UserDetailSerializer)."""
        return UserDetailSerializer(instance, context=self.context).data


# ===========================================================================
# Roles & permissions (Owner: roles.manage)
# ===========================================================================
class PermissionSerializer(serializers.Serializer):
    """One entry of the permission catalogue (GET auth/permissions/).

    Writable fields:
        none - the catalogue is defined in code (permissions_catalog.py).
    Read-only fields (all of them):
        code     - e.g. "sales.cancel_invoice".
        label    - what it allows, in plain words.
        group    - screen section, e.g. "Sales".
        locked   - True for Owner-only permissions that can't be switched.
    """

    code = serializers.CharField(read_only=True)
    label = serializers.CharField(read_only=True)
    group = serializers.CharField(read_only=True)
    locked = serializers.BooleanField(read_only=True)


class PermissionGroupSerializer(serializers.Serializer):
    """A group of catalogue entries, as returned by `permissions_catalog.grouped_catalogue()`.

    Writable fields:
        none.
    Read-only fields (all of them):
        group         - e.g. "Administration".
        permissions   - list of PermissionSerializer entries.
    """

    group = serializers.CharField(read_only=True)
    permissions = PermissionSerializer(many=True, read_only=True)


class RoleSerializer(serializers.Serializer):
    """One role as shown on the roles screen (GET roles/, roles/{role}/).
    Built from `services.describe_role(role)`.

    Writable fields:
        none - switches are changed with RolePermissionsUpdateSerializer.
    Read-only fields (all of them):
        role         - database value, e.g. "CASHIER".
        label        - e.g. "Cashier".
        editable     - False for OWNER (always has everything).
        defaults     - the role's default permission codes.
        overrides    - the Owner's switches: {code: true/false}.
        permissions  - effective codes (defaults + overrides), sorted.
        user_count   - active users with this role.
    """

    role = serializers.CharField(read_only=True)
    label = serializers.CharField(read_only=True)
    editable = serializers.BooleanField(read_only=True)
    defaults = serializers.ListField(child=serializers.CharField(), read_only=True)
    overrides = serializers.DictField(child=serializers.BooleanField(), read_only=True)
    permissions = serializers.ListField(child=serializers.CharField(), read_only=True)
    user_count = serializers.IntegerField(read_only=True)


class RolePermissionsUpdateSerializer(ActorMixin, serializers.Serializer):
    """PATCH roles/{role}/: the Owner switches permissions for a role.

    Writable fields:
        permissions  - {code: true | false | null}; true gives the permission,
                       false takes it away, null puts it back to the default.
                       Unknown codes, Owner-only codes and the OWNER role are
                       rejected by the service.
    Read-only fields:
        everything in the response (RoleSerializer: the role after the change).

    Use with the role value as the instance:
        RolePermissionsUpdateSerializer("CASHIER", data=..., context=...)
    `save()` calls `services.set_role_permissions`
    (audited as role.permissions_changed).
    """

    permissions = serializers.DictField(
        child=serializers.BooleanField(allow_null=True), allow_empty=False
    )

    def update(self, instance, validated_data):
        """Apply the switches through the service; returns the updated role description."""
        return services.set_role_permissions(self.actor, instance, validated_data["permissions"])

    def to_representation(self, instance):
        """Reply with the role (RoleSerializer). Before saving, `instance` is the
        role value, so it is described first."""
        if isinstance(instance, str):
            instance = services.describe_role(instance)
        return RoleSerializer(instance, context=self.context).data
