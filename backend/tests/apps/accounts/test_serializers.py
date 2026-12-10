"""Serializers: writable vs read-only fields, and that saving goes through the services."""

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.accounts import permissions_catalog as catalog
from apps.accounts.models import Role
from apps.accounts.serializers import (
    ChangePasswordSerializer,
    DeactivateSerializer,
    MeSerializer,
    PermissionGroupSerializer,
    ResetPasswordSerializer,
    RolePermissionsUpdateSerializer,
    RoleSerializer,
    UserCreateSerializer,
    UserDetailSerializer,
    UserListSerializer,
    UserUpdateSerializer,
)
from apps.audit import actions
from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer
from apps.audit.services import log_event
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db
NEW_PW = "Fresh-Bread-2025!"


class FakeRequest:
    def __init__(self, user):
        self.user = user
        self.path = "/"


def ctx(user):
    return {"request": FakeRequest(user)}


@pytest.fixture
def owner(make_user):
    return make_user("owner", role=Role.OWNER)


@pytest.fixture
def cashier(make_user):
    return make_user("cashier", role=Role.CASHIER)


def read_only_names(serializer):
    return {n for n, f in serializer.fields.items() if f.read_only}


def writable_names(serializer):
    return {n for n, f in serializer.fields.items() if not f.read_only}


# --- field contracts -------------------------------------------------------------------
@pytest.mark.parametrize(
    "serializer,writable",
    [
        (MeSerializer(), {"first_name", "last_name", "email", "phone"}),
        (ChangePasswordSerializer(), {"old_password", "new_password"}),
        (
            UserCreateSerializer(),
            {"username", "password", "role", "first_name", "last_name", "email", "phone"},
        ),
        (UserUpdateSerializer(), {"first_name", "last_name", "email", "phone", "role"}),
        (ResetPasswordSerializer(), {"new_password"}),
        (DeactivateSerializer(), {"reason"}),
        (RolePermissionsUpdateSerializer(), {"permissions"}),
        (UserListSerializer(), set()),
        (UserDetailSerializer(), set()),
        (RoleSerializer(), set()),
        (PermissionGroupSerializer(), set()),
        (AuditLogSerializer(), set()),
    ],
    ids=lambda v: type(v).__name__ if not isinstance(v, set) else "",
)
def test_writable_fields(serializer, writable):
    assert writable_names(serializer) == writable


def test_me_read_only_fields():
    assert read_only_names(MeSerializer()) == {
        "id", "username", "full_name", "role", "role_label",
        "must_change_password", "permissions", "last_login",
    }  # fmt: skip


def test_passwords_are_write_only_and_never_trimmed():
    for serializer, name in [
        (ChangePasswordSerializer(), "old_password"),
        (ChangePasswordSerializer(), "new_password"),
        (UserCreateSerializer(), "password"),
        (ResetPasswordSerializer(), "new_password"),
    ]:
        field = serializer.fields[name]
        assert field.write_only and field.trim_whitespace is False


# --- MeSerializer ------------------------------------------------------------------------
def test_me_ignores_read_only_input_and_saves_through_service(cashier):
    s = MeSerializer(
        cashier,
        data={
            "phone": "98765",
            "role": "OWNER",
            "username": "hacker",
            "must_change_password": True,
        },
        partial=True,
        context=ctx(cashier),
    )
    assert s.is_valid(), s.errors
    user = s.save()
    user.refresh_from_db()
    assert (user.phone, user.role, user.username) == ("98765", "CASHIER", "cashier")
    assert not user.must_change_password
    assert AuditLog.objects.get(action=actions.USER_UPDATED).changes == {"phone": ["", "98765"]}


def test_me_output(cashier):
    data = MeSerializer(cashier).data
    assert data["role_label"] == "Cashier"
    assert data["permissions"] == sorted(catalog.DEFAULT_ROLE_PERMISSIONS["CASHIER"])


# --- Login (through the API) ----------------------------------------------------------------
def test_login_reply_shape(api_client, cashier):
    res = api_client.post("/api/v1/auth/login/", {"username": "CASHIER", "password": PASSWORD})
    assert res.status_code == 200
    assert set(res.data) == {"access", "refresh", "user"}
    assert "password" not in res.data["user"]
    assert "sales.counter_bill" in res.data["user"]["permissions"]


def test_login_keeps_spaces_in_password(api_client, make_user):
    user = make_user("spacey")
    user.set_password(" spaced pass ")
    user.save()
    ok = api_client.post("/api/v1/auth/login/", {"username": "spacey", "password": " spaced pass "})
    bad = api_client.post("/api/v1/auth/login/", {"username": "spacey", "password": "spaced pass"})
    assert ok.status_code == 200 and bad.status_code == 401


def test_login_lockout_through_api(api_client, cashier, settings):
    settings.LOGIN_MAX_FAILED_ATTEMPTS = 2
    api_client.post("/api/v1/auth/login/", {"username": "cashier", "password": "x"})
    res = api_client.post("/api/v1/auth/login/", {"username": "cashier", "password": "x"})
    assert res.status_code == 403 and res.data["error"]["code"] == "ACCOUNT_LOCKED"
    assert "locked_until" in res.data["error"]["details"]


# --- Staff account serializers ----------------------------------------------------------------
def test_create_user_defaults_to_employee_and_replies_with_detail(owner):
    s = UserCreateSerializer(data={"username": "asha", "password": NEW_PW}, context=ctx(owner))
    assert s.is_valid(), s.errors
    s.save()
    data = s.data
    assert data["role"] == "EMPLOYEE" and data["must_change_password"] is True
    assert set(data) == set(UserDetailSerializer().fields)
    assert "password" not in data


def test_create_user_shape_errors(owner):
    s = UserCreateSerializer(data={"role": "BAKER", "email": "nope"}, context=ctx(owner))
    assert not s.is_valid()
    assert set(s.errors) == {"username", "password", "role", "email"}


def test_create_user_needs_request_context():
    s = UserCreateSerializer(data={"username": "asha", "password": NEW_PW})
    assert s.is_valid()
    with pytest.raises(ImproperlyConfigured):
        s.save()


def test_update_user_ignores_read_only_fields(owner, cashier):
    s = UserUpdateSerializer(
        cashier,
        data={"role": "MANAGER", "username": "renamed", "is_active": False, "password": "x"},
        partial=True,
        context=ctx(owner),
    )
    assert s.is_valid(), s.errors
    s.save()
    cashier.refresh_from_db()
    assert (cashier.role, cashier.username, cashier.is_active) == ("MANAGER", "cashier", True)
    assert cashier.check_password(PASSWORD)
    assert s.data["role"] == "MANAGER"


def test_reset_password(owner, cashier):
    s = ResetPasswordSerializer(cashier, data={"new_password": NEW_PW}, context=ctx(owner))
    assert s.is_valid()
    s.save()
    cashier.refresh_from_db()
    assert cashier.must_change_password and cashier.check_password(NEW_PW)
    assert s.data == {}  # nothing is returned


def test_deactivate(owner, cashier):
    assert not DeactivateSerializer(cashier, data={"reason": "x"}, context=ctx(owner)).is_valid()
    s = DeactivateSerializer(cashier, data={"reason": "Left the job"}, context=ctx(owner))
    assert s.is_valid()
    s.save()
    assert s.data["is_active"] is False


# --- Roles & permissions ------------------------------------------------------------------------
def test_role_permissions_update(owner):
    s = RolePermissionsUpdateSerializer(
        Role.CASHIER,
        data={"permissions": {"sales.cancel_invoice": True, "payments.record": None}},
        context=ctx(owner),
    )
    assert s.is_valid(), s.errors
    s.save()
    assert s.data["overrides"] == {"sales.cancel_invoice": True}
    assert "sales.cancel_invoice" in s.data["permissions"]


def test_role_permissions_update_shape_errors(owner):
    for data in ({}, {"permissions": {}}, {"permissions": {"costs.view": "maybe"}}):
        assert not RolePermissionsUpdateSerializer(
            Role.CASHIER, data=data, context=ctx(owner)
        ).is_valid()


def test_role_permissions_update_representation_before_save():
    data = RolePermissionsUpdateSerializer(Role.EMPLOYEE).data
    assert data["role"] == "EMPLOYEE" and data["editable"] is True


def test_permission_catalogue_grouped():
    data = PermissionGroupSerializer(catalog.grouped_catalogue(), many=True).data
    assert [g["group"] for g in data] == [
        "Administration", "Sales", "Master data", "Inventory & production", "Money insight",
    ]  # fmt: skip
    assert sum(len(g["permissions"]) for g in data) == 28
    assert data[0]["permissions"][0] == {
        "code": "users.manage", "label": "Manage staff accounts",
        "group": "Administration", "locked": True,
    }  # fmt: skip


# --- Audit log ---------------------------------------------------------------------
def test_audit_log_output(owner, cashier):
    entry = log_event(
        actions.USER_ROLE_CHANGED,
        actor=owner,
        target=cashier,
        changes={"role": ["CASHIER", "MANAGER"]},
    )
    data = AuditLogSerializer(entry).data
    assert data["target_type"] == "accounts.user" and data["target_id"] == str(cashier.pk)
    assert data["actor"] == owner.pk and data["actor_username"] == "owner"
    assert AuditLogSerializer(log_event("auth.login")).data["target_type"] is None
