"""users/, roles/ and auth/permissions/ endpoints, including the staff-list filters."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services
from apps.accounts.models import Role, User
from apps.audit import actions
from apps.audit.models import AuditLog

pytestmark = pytest.mark.django_db


def as_user(user):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {services.issue_tokens(user)['access']}")
    return client


def usernames(res):
    return [row["username"] for row in res.data["results"]]


@pytest.fixture
def owner(make_user):
    return make_user("owner", role=Role.OWNER)


@pytest.fixture
def staff(make_user, owner):
    """A small shop: owner, manager, two cashiers (one locked), an inactive employee."""
    make_user("manager", role=Role.MANAGER, first_name="Meena", phone="98450")
    make_user("cash1", role=Role.CASHIER, first_name="Ravi")
    make_user(
        "cash2",
        role=Role.CASHIER,
        locked_until=timezone.now() + timedelta(minutes=10),
        must_change_password=True,
    )
    make_user("baker", role=Role.EMPLOYEE, is_active=False)
    return as_user(owner)


# ===========================================================================
# users/
# ===========================================================================
class TestUserList:
    def test_list_is_paginated_and_sorted(self, staff):
        res = staff.get("/api/v1/users/")
        assert res.status_code == 200
        assert res.data["count"] == 5
        assert usernames(res) == ["baker", "cash1", "cash2", "manager", "owner"]
        assert "permissions" not in res.data["results"][0]  # short list rows

    @pytest.mark.parametrize(
        "query,expected",
        [
            ("role=CASHIER", ["cash1", "cash2"]),
            ("role__in=OWNER,MANAGER", ["manager", "owner"]),
            ("is_active=false", ["baker"]),
            ("is_locked=true", ["cash2"]),
            ("is_locked=false&role=CASHIER", ["cash1"]),
            ("must_change_password=true", ["cash2"]),
            ("search=ravi", ["cash1"]),
            ("search=98450", ["manager"]),
            ("ordering=-username&role=CASHIER", ["cash2", "cash1"]),
            (f"joined_from={timezone.localdate()}&role=EMPLOYEE", ["baker"]),
            ("joined_to=2000-01-01", []),
        ],
    )
    def test_filters(self, staff, query, expected):
        res = staff.get(f"/api/v1/users/?{query}")
        assert res.status_code == 200, res.data
        assert usernames(res) == expected

    def test_invalid_filter_value(self, staff):
        res = staff.get("/api/v1/users/?role=BAKER")
        assert res.status_code == 400 and res.data["error"]["code"] == "VALIDATION_ERROR"

    @pytest.mark.parametrize("role", [Role.MANAGER, Role.CASHIER, Role.EMPLOYEE])
    def test_owner_only(self, make_user, role):
        res = as_user(make_user("x", role=role)).get("/api/v1/users/")
        assert res.status_code == 403 and res.data["error"]["code"] == "PERMISSION_DENIED"


class TestUserDetailAndActions:
    def test_retrieve(self, staff):
        user = User.objects.get(username="cash1")
        res = staff.get(f"/api/v1/users/{user.pk}/")
        assert res.status_code == 200 and res.data["role"] == "CASHIER"
        assert "payments.record" in res.data["permissions"]

    def test_patch_role(self, staff, owner):
        user = User.objects.get(username="cash1")
        res = staff.patch(f"/api/v1/users/{user.pk}/", {"role": "MANAGER", "username": "zzz"})
        assert res.status_code == 200
        assert (res.data["role"], res.data["username"]) == ("MANAGER", "cash1")
        assert AuditLog.objects.filter(action=actions.USER_ROLE_CHANGED).exists()

    def test_cannot_change_own_role(self, staff, owner):
        res = staff.patch(f"/api/v1/users/{owner.pk}/", {"role": "MANAGER"})
        assert res.status_code == 409 and res.data["error"]["code"] == "CANNOT_MODIFY_SELF"

    def test_no_create_put_or_delete(self, staff):
        user = User.objects.get(username="cash1")
        assert staff.post("/api/v1/users/", {"username": "x"}).status_code == 405
        assert staff.put(f"/api/v1/users/{user.pk}/", {}).status_code == 405
        assert staff.delete(f"/api/v1/users/{user.pk}/").status_code == 405
        assert User.objects.filter(pk=user.pk).exists()

    def test_deactivate_and_activate(self, staff):
        user = User.objects.get(username="cash1")
        bad = staff.post(f"/api/v1/users/{user.pk}/deactivate/", {})
        assert bad.status_code == 400 and "reason" in bad.data["error"]["details"]
        res = staff.post(f"/api/v1/users/{user.pk}/deactivate/", {"reason": "Left"})
        assert res.status_code == 200 and res.data["is_active"] is False
        res = staff.post(f"/api/v1/users/{user.pk}/activate/")
        assert res.status_code == 200 and res.data["is_active"] is True

    def test_unlock(self, staff):
        user = User.objects.get(username="cash2")
        res = staff.post(f"/api/v1/users/{user.pk}/unlock/")
        assert res.status_code == 200 and res.data["is_locked"] is False

    def test_unknown_user(self, staff):
        res = staff.get("/api/v1/users/99999/")
        assert res.status_code == 404 and res.data["error"]["code"] == "NOT_FOUND"


# ===========================================================================
# roles/ and auth/permissions/
# ===========================================================================
class TestRoles:
    def test_list(self, owner):
        res = as_user(owner).get("/api/v1/roles/")
        assert res.status_code == 200
        assert [r["role"] for r in res.data] == ["OWNER", "MANAGER", "CASHIER", "EMPLOYEE"]
        assert res.data[0]["editable"] is False

    def test_retrieve_ignores_case(self, owner):
        res = as_user(owner).get("/api/v1/roles/cashier/")
        assert res.status_code == 200 and res.data["role"] == "CASHIER"

    def test_unknown_role(self, owner):
        assert as_user(owner).get("/api/v1/roles/baker/").status_code == 404

    def test_patch_and_reset(self, owner, make_user):
        client = as_user(owner)
        res = client.patch(
            "/api/v1/roles/MANAGER/", {"permissions": {"costs.view": True}}, format="json"
        )
        assert res.status_code == 200 and res.data["overrides"] == {"costs.view": True}
        manager = make_user("m", role=Role.MANAGER)
        assert "costs.view" in as_user(manager).get("/api/v1/auth/profile/").data["permissions"]
        res = client.post("/api/v1/roles/MANAGER/reset/")
        assert res.status_code == 200 and res.data["overrides"] == {}

    @pytest.mark.parametrize(
        "role,body,status,code",
        [
            ("OWNER", {"permissions": {"costs.view": False}}, 409, "OWNER_ROLE_LOCKED"),
            ("CASHIER", {"permissions": {"users.manage": True}}, 400, "PERMISSION_LOCKED"),
            ("CASHIER", {"permissions": {"nope": True}}, 400, "UNKNOWN_PERMISSION"),
            ("CASHIER", {"permissions": {}}, 400, "VALIDATION_ERROR"),
        ],
    )
    def test_rejected_patches(self, owner, role, body, status, code):
        res = as_user(owner).patch(f"/api/v1/roles/{role}/", body, format="json")
        assert res.status_code == status and res.data["error"]["code"] == code

    def test_owner_only(self, make_user):
        client = as_user(make_user("m", role=Role.MANAGER))
        assert client.get("/api/v1/roles/").status_code == 403
        assert client.post("/api/v1/roles/CASHIER/reset/").status_code == 403


def test_permission_catalogue_for_any_user(make_user):
    res = as_user(make_user("e", role=Role.EMPLOYEE)).get("/api/v1/auth/permissions/")
    assert res.status_code == 200
    assert sum(len(group["permissions"]) for group in res.data) == 28
