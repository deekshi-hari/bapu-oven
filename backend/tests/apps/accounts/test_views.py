"""Auth endpoints: login, refresh, logout, profile, change-password, signup,
forgot-password, plus token blacklisting and rate limiting."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from apps.accounts import services
from apps.accounts.models import Role, User
from apps.audit import actions
from apps.audit.models import AuditLog
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db

AUTH = "/api/v1/auth"
NEW_PW = "Fresh-Bread-2025!"


@pytest.fixture
def owner(make_user):
    return make_user("owner", role=Role.OWNER)


@pytest.fixture
def cashier(make_user):
    return make_user("cashier", role=Role.CASHIER)


def as_user(user, tokens=None):
    """A fresh client logged in as `user` (tokens issued directly, so the login
    throttle isn't used up by test setup)."""
    tokens = tokens or services.issue_tokens(user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    return client


def refresh(refresh_token):
    return APIClient().post(f"{AUTH}/token/refresh/", {"refresh": refresh_token})


def error(res):
    return res.data["error"]["code"]


@pytest.fixture
def rates(monkeypatch):
    """Temporarily change a throttle rate, e.g. rates("password", "2/hour")."""

    def _set(scope, rate):
        monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, scope, rate)

    return _set


# ===========================================================================
# POST auth/login/
# ===========================================================================
class TestLogin:
    def test_success(self, api_client, cashier):
        res = api_client.post(f"{AUTH}/login/", {"username": "CASHIER", "password": PASSWORD})
        assert res.status_code == 200
        assert set(res.data) == {"access", "refresh", "user"}
        assert res.data["user"]["role"] == "CASHIER"
        assert "sales.counter_bill" in res.data["user"]["permissions"]

    def test_wrong_password(self, api_client, cashier):
        res = api_client.post(f"{AUTH}/login/", {"username": "cashier", "password": "nope"})
        assert res.status_code == 401 and error(res) == "INVALID_CREDENTIALS"

    def test_missing_fields(self, api_client):
        res = api_client.post(f"{AUTH}/login/", {})
        assert res.status_code == 400 and error(res) == "VALIDATION_ERROR"
        assert {"username", "password"} <= set(res.data["error"]["details"])

    def test_account_lockout(self, api_client, cashier, settings):
        settings.LOGIN_MAX_FAILED_ATTEMPTS = 2
        api_client.post(f"{AUTH}/login/", {"username": "cashier", "password": "x"})
        res = api_client.post(f"{AUTH}/login/", {"username": "cashier", "password": "x"})
        assert res.status_code == 403 and error(res) == "ACCOUNT_LOCKED"
        res = api_client.post(f"{AUTH}/login/", {"username": "cashier", "password": PASSWORD})
        assert res.status_code == 403 and error(res) == "ACCOUNT_LOCKED"

    def test_throttled_per_ip(self, api_client, cashier):
        for _ in range(5):
            api_client.post(f"{AUTH}/login/", {"username": "cashier", "password": "bad"})
        res = api_client.post(f"{AUTH}/login/", {"username": "cashier", "password": PASSWORD})
        assert res.status_code == 429 and error(res) == "THROTTLED"
        assert 0 < res.data["error"]["details"]["retry_after"] <= 60
        assert "Retry-After" in res.headers

    def test_fake_forwarded_for_header_does_not_bypass_throttle(self, api_client, cashier):
        for i in range(5):
            api_client.post(
                f"{AUTH}/login/",
                {"username": "cashier", "password": "bad"},
                HTTP_X_FORWARDED_FOR=f"10.0.0.{i}",
            )
        res = api_client.post(
            f"{AUTH}/login/",
            {"username": "cashier", "password": PASSWORD},
            HTTP_X_FORWARDED_FOR="10.0.0.99",
        )
        assert res.status_code == 429

    def test_other_ip_is_not_throttled(self, cashier):
        for _ in range(5):
            APIClient().post(f"{AUTH}/login/", {"username": "x", "password": "bad"})
        res = APIClient(REMOTE_ADDR="192.168.1.50").post(
            f"{AUTH}/login/", {"username": "cashier", "password": PASSWORD}
        )
        assert res.status_code == 200


# ===========================================================================
# POST auth/token/refresh/
# ===========================================================================
class TestRefresh:
    def test_rotates_and_old_token_is_single_use(self, cashier):
        tokens = services.issue_tokens(cashier)
        res = refresh(tokens["refresh"])
        assert res.status_code == 200 and res.data["refresh"] != tokens["refresh"]
        again = refresh(tokens["refresh"])
        assert again.status_code == 401 and error(again) == "TOKEN_NOT_VALID"

    def test_deactivated_user_refused(self, cashier):
        tokens = services.issue_tokens(cashier)
        User.objects.filter(pk=cashier.pk).update(is_active=False)
        assert refresh(tokens["refresh"]).status_code == 401

    def test_locked_user_refused(self, cashier):
        tokens = services.issue_tokens(cashier)
        User.objects.filter(pk=cashier.pk).update(
            locked_until=timezone.now() + timedelta(minutes=5)
        )
        res = refresh(tokens["refresh"])
        assert res.status_code == 403 and error(res) == "ACCOUNT_LOCKED"

    def test_token_from_before_password_change_refused_even_if_not_blacklisted(self, cashier):
        tokens = services.issue_tokens(cashier)
        cashier.set_password(NEW_PW)  # changed outside the service: no blacklisting
        cashier.save()
        res = refresh(tokens["refresh"])
        assert res.status_code == 401 and error(res) == "TOKEN_NOT_VALID"

    def test_garbage_token(self):
        assert refresh("not-a-token").status_code == 401

    def test_anonymous_rate_limit(self, cashier, rates):
        rates("anon", "2/min")
        tokens = services.issue_tokens(cashier)
        assert refresh(tokens["refresh"]).status_code == 200
        refresh("x")
        assert refresh("y").status_code == 429


# ===========================================================================
# POST auth/logout/
# ===========================================================================
class TestLogout:
    def test_logout_blacklists_refresh_token(self, cashier):
        tokens = services.issue_tokens(cashier)
        res = as_user(cashier, tokens).post(f"{AUTH}/logout/", {"refresh": tokens["refresh"]})
        assert res.status_code == 205
        assert refresh(tokens["refresh"]).status_code == 401
        assert AuditLog.objects.filter(action=actions.AUTH_LOGOUT).count() == 1

    def test_cannot_logout_someone_else(self, cashier, owner):
        other = services.issue_tokens(owner)
        res = as_user(cashier).post(f"{AUTH}/logout/", {"refresh": other["refresh"]})
        assert res.status_code == 400 and error(res) == "TOKEN_USER_MISMATCH"
        assert refresh(other["refresh"]).status_code == 200

    def test_requires_login(self, api_client):
        assert api_client.post(f"{AUTH}/logout/", {"refresh": "x"}).status_code == 401

    def test_allowed_while_password_change_pending(self, make_user):
        user = make_user("temp", must_change_password=True)
        tokens = services.issue_tokens(user)
        res = as_user(user, tokens).post(f"{AUTH}/logout/", {"refresh": tokens["refresh"]})
        assert res.status_code == 205


# ===========================================================================
# GET / PATCH auth/profile/
# ===========================================================================
class TestProfile:
    def test_requires_login(self, api_client):
        res = api_client.get(f"{AUTH}/profile/")
        assert res.status_code == 401 and error(res) == "NOT_AUTHENTICATED"

    def test_get(self, cashier):
        data = as_user(cashier).get(f"{AUTH}/profile/").data
        assert data["username"] == "cashier" and data["role_label"] == "Cashier"
        assert "payments.record" in data["permissions"]

    def test_patch_own_fields_only(self, cashier):
        res = as_user(cashier).patch(
            f"{AUTH}/profile/", {"phone": "9876543210", "role": "OWNER", "username": "x"}
        )
        assert res.status_code == 200
        assert (res.data["phone"], res.data["role"], res.data["username"]) == (
            "9876543210",
            "CASHIER",
            "cashier",
        )

    def test_put_not_allowed(self, cashier):
        assert as_user(cashier).put(f"{AUTH}/profile/", {}).status_code == 405

    def test_allowed_while_password_change_pending(self, make_user):
        user = make_user("temp", must_change_password=True)
        res = as_user(user).get(f"{AUTH}/profile/")
        assert res.status_code == 200 and res.data["must_change_password"] is True


# ===========================================================================
# POST auth/change-password/  (tokens are blacklisted afterwards)
# ===========================================================================
class TestChangePassword:
    def test_all_sessions_end_and_new_tokens_work(self, cashier):
        phone = services.issue_tokens(cashier)  # session 1 (this device)
        tablet = services.issue_tokens(cashier)  # session 2 (another device)
        client = as_user(cashier, phone)

        res = client.post(
            f"{AUTH}/change-password/", {"old_password": PASSWORD, "new_password": NEW_PW}
        )
        assert res.status_code == 200 and set(res.data) == {"access", "refresh"}

        # Every earlier refresh token is blacklisted...
        assert BlacklistedToken.objects.filter(token__user=cashier).count() == 2
        assert refresh(phone["refresh"]).status_code == 401
        assert refresh(tablet["refresh"]).status_code == 401
        # ...and every earlier access token is refused.
        assert client.get(f"{AUTH}/profile/").status_code == 401
        assert as_user(cashier, tablet).get(f"{AUTH}/profile/").status_code == 401
        # The new pair works.
        assert as_user(cashier, res.data).get(f"{AUTH}/profile/").status_code == 200
        assert refresh(res.data["refresh"]).status_code == 200

    def test_wrong_old_password(self, cashier):
        res = as_user(cashier).post(
            f"{AUTH}/change-password/", {"old_password": "wrong", "new_password": NEW_PW}
        )
        assert res.status_code == 400 and error(res) == "WRONG_PASSWORD"
        assert "old_password" in res.data["error"]["details"]

    def test_weak_new_password(self, cashier):
        res = as_user(cashier).post(
            f"{AUTH}/change-password/", {"old_password": PASSWORD, "new_password": "12345678"}
        )
        assert res.status_code == 400 and error(res) == "INVALID_PASSWORD"

    def test_completes_forced_change(self, make_user):
        user = make_user("temp", must_change_password=True)
        client = as_user(user)
        assert client.post(f"{AUTH}/signup/", {}).status_code == 403  # blocked while pending
        res = client.post(
            f"{AUTH}/change-password/", {"old_password": PASSWORD, "new_password": NEW_PW}
        )
        assert res.status_code == 200
        assert as_user(user, res.data).get(f"{AUTH}/profile/").data["must_change_password"] is False

    def test_throttled_per_user(self, cashier, rates):
        rates("password", "2/hour")
        client = as_user(cashier)
        body = {"old_password": "wrong", "new_password": NEW_PW}
        client.post(f"{AUTH}/change-password/", body)
        client.post(f"{AUTH}/change-password/", body)
        res = client.post(f"{AUTH}/change-password/", body)
        assert res.status_code == 429 and error(res) == "THROTTLED"


# ===========================================================================
# POST auth/signup/  (Owner creates a staff account)
# ===========================================================================
class TestSignup:
    def test_owner_creates_employee_by_default(self, owner):
        res = as_user(owner).post(f"{AUTH}/signup/", {"username": "asha", "password": NEW_PW})
        assert res.status_code == 201
        assert res.data["role"] == "EMPLOYEE" and res.data["must_change_password"] is True
        assert "password" not in res.data

    def test_new_account_must_change_password_first(self, owner, api_client):
        as_user(owner).post(
            f"{AUTH}/signup/", {"username": "ravi", "password": NEW_PW, "role": "CASHIER"}
        )
        login = api_client.post(f"{AUTH}/login/", {"username": "ravi", "password": NEW_PW})
        assert login.status_code == 200 and login.data["user"]["must_change_password"] is True
        res = as_user(None, login.data).post(f"{AUTH}/signup/", {})
        assert res.status_code == 403 and error(res) == "PASSWORD_CHANGE_REQUIRED"

    def test_owner_can_create_owner(self, owner):
        res = as_user(owner).post(
            f"{AUTH}/signup/", {"username": "co-owner", "password": NEW_PW, "role": "OWNER"}
        )
        assert res.status_code == 201 and res.data["role"] == "OWNER"

    @pytest.mark.parametrize("role", [Role.MANAGER, Role.CASHIER, Role.EMPLOYEE])
    def test_other_roles_cannot_sign_anyone_up(self, make_user, role):
        user = make_user("someone", role=role)
        res = as_user(user).post(f"{AUTH}/signup/", {"username": "asha", "password": NEW_PW})
        assert res.status_code == 403 and error(res) == "PERMISSION_DENIED"
        assert res.data["error"]["details"] == {"required": "users.manage"}
        assert not User.objects.filter(username="asha").exists()

    def test_no_public_signup(self, api_client):
        res = api_client.post(f"{AUTH}/signup/", {"username": "asha", "password": NEW_PW})
        assert res.status_code == 401

    def test_duplicate_username_ignoring_case(self, owner, cashier):
        res = as_user(owner).post(f"{AUTH}/signup/", {"username": "Cashier", "password": NEW_PW})
        assert res.status_code == 400 and "username" in res.data["error"]["details"]

    def test_weak_password(self, owner):
        res = as_user(owner).post(f"{AUTH}/signup/", {"username": "asha", "password": "password"})
        assert res.status_code == 400 and error(res) == "INVALID_PASSWORD"


# ===========================================================================
# POST auth/forgot-password/  (Owner resets a staff member's password)
# ===========================================================================
class TestForgotPassword:
    def test_reset_ends_all_sessions(self, owner, cashier, api_client):
        cashier_tokens = services.issue_tokens(cashier)
        res = as_user(owner).post(
            f"{AUTH}/forgot-password/", {"username": "CASHIER", "new_password": NEW_PW}
        )
        assert res.status_code == 204 and not res.content

        assert refresh(cashier_tokens["refresh"]).status_code == 401  # blacklisted
        assert as_user(cashier, cashier_tokens).get(f"{AUTH}/profile/").status_code == 401

        login = api_client.post(f"{AUTH}/login/", {"username": "cashier", "password": NEW_PW})
        assert login.status_code == 200 and login.data["user"]["must_change_password"] is True
        assert AuditLog.objects.filter(action=actions.USER_PASSWORD_RESET).count() == 1

    def test_also_unlocks(self, owner, cashier):
        User.objects.filter(pk=cashier.pk).update(
            failed_login_attempts=10, locked_until=timezone.now() + timedelta(minutes=10)
        )
        as_user(owner).post(
            f"{AUTH}/forgot-password/", {"username": "cashier", "new_password": NEW_PW}
        )
        cashier.refresh_from_db()
        assert not cashier.is_locked

    def test_unknown_username(self, owner):
        res = as_user(owner).post(
            f"{AUTH}/forgot-password/", {"username": "ghost", "new_password": NEW_PW}
        )
        assert res.status_code == 400 and "username" in res.data["error"]["details"]

    def test_not_for_own_account(self, owner):
        res = as_user(owner).post(
            f"{AUTH}/forgot-password/", {"username": "owner", "new_password": NEW_PW}
        )
        assert res.status_code == 409 and error(res) == "CANNOT_MODIFY_SELF"

    def test_only_owner(self, make_user, cashier):
        manager = make_user("manager", role=Role.MANAGER)
        res = as_user(manager).post(
            f"{AUTH}/forgot-password/", {"username": "cashier", "new_password": NEW_PW}
        )
        assert res.status_code == 403 and error(res) == "PERMISSION_DENIED"

    def test_public_access_refused(self, api_client, cashier):
        res = api_client.post(
            f"{AUTH}/forgot-password/", {"username": "cashier", "new_password": NEW_PW}
        )
        assert res.status_code == 401

    def test_throttled(self, owner, cashier, rates):
        rates("password", "2/hour")
        client = as_user(owner)
        body = {"username": "cashier", "new_password": NEW_PW}
        assert client.post(f"{AUTH}/forgot-password/", body).status_code == 204
        assert client.post(f"{AUTH}/forgot-password/", body).status_code == 204
        assert client.post(f"{AUTH}/forgot-password/", body).status_code == 429


# ===========================================================================
# Other rate limits
# ===========================================================================
def test_health_is_never_throttled(api_client, rates):
    rates("anon", "1/min")
    assert all(api_client.get("/api/v1/health/").status_code == 200 for _ in range(3))


def test_logged_in_rate_limit(cashier, rates):
    rates("user", "3/min")
    client = as_user(cashier)
    codes = [client.get(f"{AUTH}/profile/").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
