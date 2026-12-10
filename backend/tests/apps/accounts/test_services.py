from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts import services
from apps.accounts.models import Role, RolePermission, User
from apps.audit import actions
from apps.audit.context import request_context
from apps.audit.models import AuditLog
from apps.core.exceptions import DomainError
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db

NEW_PW = "Fresh-Bread-2025!"


@pytest.fixture
def owner(make_user):
    return make_user("owner", role=Role.OWNER)


@pytest.fixture
def manager(make_user):
    return make_user("manager", role=Role.MANAGER)


@pytest.fixture
def cashier(make_user):
    return make_user("cashier", role=Role.CASHIER)


def last_entry(action):
    return AuditLog.objects.filter(action=action).first()


def error_code(excinfo):
    return excinfo.value.code


def token_is_usable(refresh: str) -> bool:
    try:
        RefreshToken(refresh)
        return True
    except TokenError:
        return False


# ===========================================================================
# Login
# ===========================================================================
class TestLogin:
    def test_success_resets_counters_and_audits(self, cashier):
        User.objects.filter(pk=cashier.pk).update(failed_login_attempts=4)
        with request_context(ip_address="192.168.1.20", user_agent="POS"):
            user = services.authenticate_user("cashier", PASSWORD)
        assert user.pk == cashier.pk
        assert user.failed_login_attempts == 0 and user.last_login is not None
        entry = last_entry(actions.AUTH_LOGIN)
        assert entry.status == "SUCCESS" and entry.actor == cashier
        assert (entry.ip_address, entry.user_agent) == ("192.168.1.20", "POS")

    def test_username_is_case_insensitive(self, cashier):
        assert services.authenticate_user("  CaShIeR ", PASSWORD).pk == cashier.pk

    def test_wrong_password_counts_and_audits(self, cashier):
        with pytest.raises(services.InvalidCredentials):
            services.authenticate_user("cashier", "wrong")
        cashier.refresh_from_db()
        assert cashier.failed_login_attempts == 1
        entry = last_entry(actions.AUTH_LOGIN)
        assert entry.status == "FAILURE" and entry.actor is None
        assert entry.target_id == str(cashier.pk)
        assert entry.metadata == {
            "attempted_username": "cashier",
            "reason": "wrong_password",
            "failed_attempts": 1,
        }

    def test_unknown_user_gets_same_error(self, db):
        with pytest.raises(services.InvalidCredentials):
            services.authenticate_user("ghost", "whatever")
        entry = last_entry(actions.AUTH_LOGIN)
        assert entry.metadata["reason"] == "unknown_user" and entry.target_id == ""

    def test_inactive_user_gets_same_error_and_is_not_counted(self, cashier):
        User.objects.filter(pk=cashier.pk).update(is_active=False)
        with pytest.raises(services.InvalidCredentials):
            services.authenticate_user("cashier", PASSWORD)
        cashier.refresh_from_db()
        assert cashier.failed_login_attempts == 0
        assert last_entry(actions.AUTH_LOGIN).metadata["reason"] == "inactive"

    def test_locks_after_max_failures_and_refuses_correct_password(self, cashier, settings):
        settings.LOGIN_MAX_FAILED_ATTEMPTS = 3
        settings.LOGIN_LOCKOUT_MINUTES = 15
        for _ in range(2):
            with pytest.raises(services.InvalidCredentials):
                services.authenticate_user("cashier", "wrong")
        with pytest.raises(services.AccountLocked) as exc:
            services.authenticate_user("cashier", "wrong")
        assert "locked_until" in exc.value.details
        cashier.refresh_from_db()
        assert cashier.is_locked
        assert last_entry(actions.AUTH_ACCOUNT_LOCKED).metadata["failed_attempts"] == 3

        with pytest.raises(services.AccountLocked):
            services.authenticate_user("cashier", PASSWORD)
        assert last_entry(actions.AUTH_LOGIN).metadata["reason"] == "locked"

    def test_expired_lock_lets_user_in_and_resets(self, cashier):
        User.objects.filter(pk=cashier.pk).update(
            failed_login_attempts=10, locked_until=timezone.now() - timedelta(minutes=1)
        )
        user = services.authenticate_user("cashier", PASSWORD)
        assert (user.failed_login_attempts, user.locked_until) == (0, None)

    def test_failure_after_expired_lock_starts_counting_again(self, cashier):
        User.objects.filter(pk=cashier.pk).update(
            failed_login_attempts=10, locked_until=timezone.now() - timedelta(minutes=1)
        )
        with pytest.raises(services.InvalidCredentials):
            services.authenticate_user("cashier", "wrong")
        cashier.refresh_from_db()
        assert (cashier.failed_login_attempts, cashier.locked_until) == (1, None)

    def test_must_change_password_does_not_block_login(self, cashier):
        User.objects.filter(pk=cashier.pk).update(must_change_password=True)
        assert services.authenticate_user("cashier", PASSWORD).must_change_password


# ===========================================================================
# Tokens, logout, sessions
# ===========================================================================
class TestSessions:
    def test_issue_tokens_has_role_claims(self, cashier):
        tokens = services.issue_tokens(cashier)
        refresh = RefreshToken(tokens["refresh"])
        assert refresh["role"] == "CASHIER" and refresh["must_change_password"] is False

    def test_logout_blacklists_and_audits(self, cashier):
        tokens = services.issue_tokens(cashier)
        services.logout(cashier, tokens["refresh"])
        assert not token_is_usable(tokens["refresh"])
        assert last_entry(actions.AUTH_LOGOUT).actor == cashier

    def test_logout_rejects_someone_elses_token(self, cashier, manager):
        tokens = services.issue_tokens(manager)
        with pytest.raises(DomainError) as exc:
            services.logout(cashier, tokens["refresh"])
        assert error_code(exc) == "TOKEN_USER_MISMATCH"
        assert token_is_usable(tokens["refresh"])

    def test_logout_rejects_garbage(self, cashier):
        with pytest.raises(DomainError) as exc:
            services.logout(cashier, "not-a-token")
        assert error_code(exc) == "TOKEN_NOT_VALID"

    def test_revoke_all_sessions(self, cashier, manager):
        mine = [services.issue_tokens(cashier)["refresh"] for _ in range(3)]
        other = services.issue_tokens(manager)["refresh"]
        assert services.revoke_all_sessions(cashier) == 3
        assert services.revoke_all_sessions(cashier) == 0  # nothing left
        assert not any(token_is_usable(t) for t in mine)
        assert token_is_usable(other)


# ===========================================================================
# Own account
# ===========================================================================
class TestOwnAccount:
    def test_change_password(self, cashier):
        old = services.issue_tokens(cashier)["refresh"]
        User.objects.filter(pk=cashier.pk).update(must_change_password=True)
        tokens = services.change_own_password(cashier, PASSWORD, NEW_PW)
        cashier.refresh_from_db()
        assert cashier.check_password(NEW_PW)
        assert not cashier.must_change_password and cashier.password_changed_at
        assert not token_is_usable(old) and token_is_usable(tokens["refresh"])
        entry = last_entry(actions.AUTH_PASSWORD_CHANGED)
        assert entry.metadata == {"was_required": True, "sessions_ended": 1}

    @pytest.mark.parametrize(
        "old,new,code",
        [
            ("wrong", NEW_PW, "WRONG_PASSWORD"),
            (PASSWORD, PASSWORD, "SAME_PASSWORD"),
            (PASSWORD, "12345678", "INVALID_PASSWORD"),
        ],
    )
    def test_change_password_rules(self, cashier, old, new, code):
        with pytest.raises(DomainError) as exc:
            services.change_own_password(cashier, old, new)
        assert error_code(exc) == code
        cashier.refresh_from_db()
        assert cashier.check_password(PASSWORD)
        assert not AuditLog.objects.filter(action=actions.AUTH_PASSWORD_CHANGED).exists()

    def test_update_own_profile(self, cashier):
        services.update_own_profile(cashier, phone=" 9876543210 ", email="A@EXAMPLE.COM")
        cashier.refresh_from_db()
        assert cashier.phone == "9876543210" and cashier.email == "A@example.com"
        assert set(last_entry(actions.USER_UPDATED).changes) == {"phone", "email"}

    def test_update_own_profile_cannot_change_role(self, cashier):
        with pytest.raises(DomainError) as exc:
            services.update_own_profile(cashier, role=Role.OWNER)
        assert error_code(exc) == "UNKNOWN_FIELD"

    def test_update_own_profile_without_changes_is_not_audited(self, cashier):
        services.update_own_profile(cashier, phone="")
        assert not AuditLog.objects.filter(action=actions.USER_UPDATED).exists()


# ===========================================================================
# Staff accounts
# ===========================================================================
class TestCreateUser:
    def test_owner_creates_employee_by_default(self, owner):
        user = services.create_user(owner, username="asha", password=NEW_PW, first_name="Asha")
        assert user.role == Role.EMPLOYEE and user.must_change_password
        assert user.check_password(NEW_PW) and not user.is_staff
        entry = last_entry(actions.USER_CREATED)
        assert entry.actor == owner and entry.target_id == str(user.pk)
        assert entry.changes["role"] == [None, "EMPLOYEE"]
        assert "password" not in entry.changes

    def test_owner_can_create_owner(self, owner):
        user = services.create_user(owner, username="co-owner", password=NEW_PW, role=Role.OWNER)
        assert user.role == Role.OWNER and user.is_staff

    def test_needs_users_manage(self, manager):
        with pytest.raises(services.PermissionDeniedError) as exc:
            services.create_user(manager, username="asha", password=NEW_PW)
        assert exc.value.details == {"required": "users.manage"}
        assert not User.objects.filter(username="asha").exists()

    def test_non_owner_with_users_manage_still_cannot_create_owner(self, manager, monkeypatch):
        # users.manage is Owner-only; simulate a future mistake that grants it.
        monkeypatch.setattr(User, "has_permission_code", lambda self, code: True)
        with pytest.raises(services.OwnerOnly):
            services.create_user(manager, username="boss2", password=NEW_PW, role=Role.OWNER)

    @pytest.mark.parametrize(
        "username,field",
        [("OWNER", "username"), ("ab", "username"), ("bad name!", "username")],
    )
    def test_username_rules(self, owner, username, field):
        with pytest.raises(DomainError) as exc:
            services.create_user(owner, username=username, password=NEW_PW)
        assert error_code(exc) == "VALIDATION_ERROR" and field in exc.value.details

    def test_weak_password_rejected(self, owner):
        with pytest.raises(DomainError) as exc:
            services.create_user(owner, username="asha", password="password")
        assert error_code(exc) == "INVALID_PASSWORD" and "password" in exc.value.details

    def test_unknown_role_rejected(self, owner):
        with pytest.raises(DomainError) as exc:
            services.create_user(owner, username="asha", password=NEW_PW, role="BAKER")
        assert "role" in exc.value.details


class TestUpdateUser:
    def test_role_change_and_profile_change_are_separate_entries(self, owner, cashier):
        user = services.update_user(owner, cashier, role=Role.MANAGER, phone="999")
        assert user.role == Role.MANAGER and user.phone == "999"
        assert last_entry(actions.USER_ROLE_CHANGED).changes == {"role": ["CASHIER", "MANAGER"]}
        assert last_entry(actions.USER_UPDATED).changes == {"phone": ["", "999"]}

    def test_role_change_applies_on_next_load(self, owner, cashier):
        services.update_user(owner, cashier, role=Role.EMPLOYEE)
        fresh = User.objects.get(pk=cashier.pk)
        assert not fresh.has_permission_code("sales.counter_bill")

    def test_no_change_no_audit(self, owner, cashier):
        services.update_user(owner, cashier, role=Role.CASHIER, phone="")
        assert not AuditLog.objects.exclude(action=actions.AUTH_LOGIN).exists()

    def test_cannot_change_own_role(self, owner, make_user):
        make_user("owner2", role=Role.OWNER)
        with pytest.raises(services.CannotModifySelf):
            services.update_user(owner, owner, role=Role.MANAGER)

    def test_owner_can_edit_own_profile_fields(self, owner):
        assert services.update_user(owner, owner, first_name="Ravi").first_name == "Ravi"

    def test_promote_and_demote_owner(self, owner, manager):
        services.update_user(owner, manager, role=Role.OWNER)
        manager.refresh_from_db()
        assert manager.is_staff
        services.update_user(owner, manager, role=Role.MANAGER)  # another Owner remains
        manager.refresh_from_db()
        assert not manager.is_staff and not manager.is_superuser

    def test_last_owner_guard(self, owner):
        with pytest.raises(services.LastOwner):
            services._ensure_not_last_owner(owner)

    def test_non_owner_cannot_touch_owner(self, manager, owner, monkeypatch):
        monkeypatch.setattr(User, "has_permission_code", lambda self, code: True)
        with pytest.raises(services.OwnerOnly):
            services.update_user(manager, owner, phone="1")
        with pytest.raises(services.OwnerOnly):
            services.deactivate_user(manager, owner, "leaving")
        with pytest.raises(services.OwnerOnly):
            services.reset_password(manager, owner, NEW_PW)

    def test_unknown_field(self, owner, cashier):
        with pytest.raises(DomainError) as exc:
            services.update_user(owner, cashier, is_active=False)
        assert error_code(exc) == "UNKNOWN_FIELD"

    def test_bad_email(self, owner, cashier):
        with pytest.raises(DomainError) as exc:
            services.update_user(owner, cashier, email="not-an-email")
        assert "email" in exc.value.details


class TestDeactivateActivate:
    def test_deactivate_ends_sessions_and_audits(self, owner, cashier):
        refresh = services.issue_tokens(cashier)["refresh"]
        services.deactivate_user(owner, cashier, "  Left the job  ")
        cashier.refresh_from_db()
        assert not cashier.is_active and not token_is_usable(refresh)
        entry = last_entry(actions.USER_DEACTIVATED)
        assert entry.metadata == {"reason": "Left the job", "sessions_ended": 1}

    def test_reason_required(self, owner, cashier):
        with pytest.raises(DomainError) as exc:
            services.deactivate_user(owner, cashier, " x ")
        assert "reason" in exc.value.details

    def test_cannot_deactivate_self(self, owner):
        with pytest.raises(services.CannotModifySelf):
            services.deactivate_user(owner, owner, "testing")

    def test_can_deactivate_another_owner(self, owner, make_user):
        other = make_user("owner2", role=Role.OWNER)
        assert not services.deactivate_user(owner, other, "retired").is_active

    def test_deactivate_twice_is_a_no_op(self, owner, cashier):
        services.deactivate_user(owner, cashier, "left")
        services.deactivate_user(owner, cashier, "left")
        assert AuditLog.objects.filter(action=actions.USER_DEACTIVATED).count() == 1

    def test_activate(self, owner, cashier):
        services.deactivate_user(owner, cashier, "left")
        services.activate_user(owner, cashier)
        services.activate_user(owner, cashier)  # no-op
        cashier.refresh_from_db()
        assert cashier.is_active
        assert AuditLog.objects.filter(action=actions.USER_ACTIVATED).count() == 1
        assert services.authenticate_user("cashier", PASSWORD).pk == cashier.pk


class TestResetPasswordAndUnlock:
    def test_reset_password(self, owner, cashier):
        refresh = services.issue_tokens(cashier)["refresh"]
        User.objects.filter(pk=cashier.pk).update(
            failed_login_attempts=10, locked_until=timezone.now() + timedelta(minutes=10)
        )
        services.reset_password(owner, cashier, NEW_PW)
        cashier.refresh_from_db()
        assert cashier.must_change_password and not cashier.is_locked
        assert not token_is_usable(refresh)
        assert services.authenticate_user("cashier", NEW_PW).pk == cashier.pk
        assert last_entry(actions.USER_PASSWORD_RESET).metadata == {"sessions_ended": 1}

    def test_reset_own_password_not_allowed(self, owner):
        with pytest.raises(services.CannotModifySelf):
            services.reset_password(owner, owner, NEW_PW)

    def test_reset_needs_strong_password(self, owner, cashier):
        with pytest.raises(DomainError) as exc:
            services.reset_password(owner, cashier, "123")
        assert error_code(exc) == "INVALID_PASSWORD"

    def test_unlock(self, owner, cashier):
        until = timezone.now() + timedelta(minutes=10)
        User.objects.filter(pk=cashier.pk).update(failed_login_attempts=10, locked_until=until)
        services.unlock_user(owner, cashier)
        cashier.refresh_from_db()
        assert not cashier.is_locked and cashier.failed_login_attempts == 0
        assert last_entry(actions.USER_UNLOCKED).metadata["failed_attempts"] == 10

    def test_unlock_without_lock_is_a_no_op(self, owner, cashier):
        services.unlock_user(owner, cashier)
        assert not AuditLog.objects.filter(action=actions.USER_UNLOCKED).exists()


# ===========================================================================
# Roles & permissions
# ===========================================================================
class TestRolePermissions:
    def test_switch_on_and_off(self, owner):
        result = services.set_role_permissions(
            owner, Role.CASHIER, {"sales.cancel_invoice": True, "payments.record": False}
        )
        assert "sales.cancel_invoice" in result["permissions"]
        assert "payments.record" not in result["permissions"]
        assert result["overrides"] == {"payments.record": False, "sales.cancel_invoice": True}
        entry = last_entry(actions.ROLE_PERMISSIONS_CHANGED)
        assert entry.changes == {
            "added": ["sales.cancel_invoice"],
            "removed": ["payments.record"],
        }
        assert entry.target_repr == "Role: Cashier" and entry.metadata["role"] == "CASHIER"

    def test_switch_back_to_default_removes_row(self, owner):
        services.set_role_permissions(owner, Role.MANAGER, {"costs.view": True})
        services.set_role_permissions(owner, Role.MANAGER, {"costs.view": False})  # = default
        assert not RolePermission.objects.exists()
        services.set_role_permissions(owner, Role.MANAGER, {"costs.view": True})
        services.set_role_permissions(owner, Role.MANAGER, {"costs.view": None})
        assert not RolePermission.objects.exists()

    def test_takes_effect_for_users_on_next_load(self, owner, manager):
        services.set_role_permissions(owner, Role.MANAGER, {"costs.view": True})
        assert User.objects.get(pk=manager.pk).has_permission_code("costs.view")

    def test_no_effective_change_no_audit(self, owner):
        services.set_role_permissions(owner, Role.CASHIER, {"sales.counter_bill": True})
        assert not AuditLog.objects.filter(action=actions.ROLE_PERMISSIONS_CHANGED).exists()

    @pytest.mark.parametrize(
        "role,changes,code",
        [
            (Role.OWNER, {"costs.view": False}, "OWNER_ROLE_LOCKED"),
            ("BAKER", {"costs.view": True}, "UNKNOWN_ROLE"),
            (Role.CASHIER, {"made.up": True}, "UNKNOWN_PERMISSION"),
            (Role.MANAGER, {"users.manage": True}, "PERMISSION_LOCKED"),
            (Role.MANAGER, {"costs.view": "yes"}, "VALIDATION_ERROR"),
            (Role.MANAGER, {}, "VALIDATION_ERROR"),
        ],
    )
    def test_rejected_changes(self, owner, role, changes, code):
        with pytest.raises(DomainError) as exc:
            services.set_role_permissions(owner, role, changes)
        assert error_code(exc) == code
        assert not RolePermission.objects.exists()

    def test_needs_roles_manage(self, manager):
        with pytest.raises(services.PermissionDeniedError):
            services.set_role_permissions(manager, Role.CASHIER, {"costs.view": True})

    def test_reset(self, owner):
        services.set_role_permissions(owner, Role.EMPLOYEE, {"inventory.purchase": True})
        result = services.reset_role_permissions(owner, Role.EMPLOYEE)
        assert result["overrides"] == {} and "inventory.purchase" not in result["permissions"]
        entry = last_entry(actions.ROLE_PERMISSIONS_CHANGED)
        assert entry.metadata["reset"] is True and entry.changes["removed"] == [
            "inventory.purchase"
        ]

    def test_describe_role(self, owner, cashier):
        info = services.describe_role(Role.CASHIER)
        assert info["label"] == "Cashier" and info["editable"] and info["user_count"] == 1
        assert services.describe_role(Role.OWNER)["editable"] is False
        assert len(services.describe_role(Role.OWNER)["permissions"]) == 28

    def test_effective_permissions(self, owner, make_user):
        inactive = make_user("gone", role=Role.MANAGER, is_active=False)
        assert services.get_effective_permissions(owner) >= {"users.manage", "audit.view"}
        assert services.get_effective_permissions(inactive) == frozenset()


# ===========================================================================
# Permission denials
# ===========================================================================
def test_permission_denied_is_logged_once_per_minute(cashier):
    assert services.record_permission_denied(cashier, "sales.cancel_invoice", "/api/v1/x/")
    assert not services.record_permission_denied(cashier, "sales.cancel_invoice")
    assert services.record_permission_denied(cashier, "costs.view")
    entry = AuditLog.objects.filter(action=actions.PERMISSION_DENIED).last()
    assert entry.status == "FAILURE" and entry.metadata["permission"] == "sales.cancel_invoice"
    assert AuditLog.objects.filter(action=actions.PERMISSION_DENIED).count() == 2
