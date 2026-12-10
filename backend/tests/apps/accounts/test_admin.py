"""Django admin: Owner-only, read-only, and emergency actions go through the services."""

from datetime import timedelta

import pytest
from django.contrib import admin
from django.contrib.auth.models import Group
from django.utils import timezone

from apps.accounts import services
from apps.accounts.models import Role, RolePermission, User
from apps.audit import actions
from apps.audit.models import AuditLog

pytestmark = pytest.mark.django_db
NEW_PW = "Fresh-Bread-2025!"


@pytest.fixture
def superowner(db):
    return User.objects.create_superuser("boss", "b@example.com", NEW_PW)


@pytest.fixture
def owner(superowner):
    """An Owner created through the API (not a Django superuser)."""
    return services.create_user(superowner, username="co-owner", password=NEW_PW, role=Role.OWNER)


@pytest.fixture
def admin_client(client, owner):
    client.force_login(owner)
    return client


def test_models_registered():
    registry = admin.site._registry
    assert User in registry and RolePermission in registry and AuditLog in registry
    assert Group not in registry


def test_non_owner_cannot_open_admin(client, make_user):
    client.force_login(make_user("m", role=Role.MANAGER))
    res = client.get("/admin/")
    assert res.status_code == 302 and "/admin/login/" in res.url


@pytest.mark.parametrize(
    "url",
    [
        "/admin/",
        "/admin/accounts/user/",
        "/admin/accounts/rolepermission/",
        "/admin/audit/auditlog/",
    ],
)
def test_owner_without_superuser_flag_can_view(admin_client, url):
    assert admin_client.get(url).status_code == 200


def test_index_lists_the_apps(admin_client):
    body = admin_client.get("/admin/").content.decode()
    assert "Accounts" in body and "Audit log" in body


def test_detail_pages_are_read_only(admin_client, owner, make_user):
    user = make_user("cash", role=Role.CASHIER)
    services.update_user(owner, user, phone="123")
    entry = AuditLog.objects.first()
    assert admin_client.get(f"/admin/accounts/user/{user.pk}/change/").status_code == 200
    assert admin_client.get(f"/admin/audit/auditlog/{entry.pk}/change/").status_code == 200
    # No add / change / delete / password pages:
    assert admin_client.get("/admin/accounts/user/add/").status_code == 403
    assert admin_client.get(f"/admin/accounts/user/{user.pk}/delete/").status_code == 403
    assert admin_client.get(f"/admin/accounts/user/{user.pk}/password/").status_code == 403
    res = admin_client.post(f"/admin/accounts/user/{user.pk}/change/", {"role": "OWNER"})
    assert res.status_code == 403
    user.refresh_from_db()
    assert user.role == Role.CASHIER


def run_action(client, action, users):
    return client.post(
        "/admin/accounts/user/",
        {"action": action, "_selected_action": [u.pk for u in users]},
        follow=True,
    )


def test_unlock_action_uses_service(admin_client, owner, make_user):
    user = make_user(
        "cash",
        role=Role.CASHIER,
        failed_login_attempts=10,
        locked_until=timezone.now() + timedelta(minutes=10),
    )
    run_action(admin_client, "unlock_accounts", [user])
    user.refresh_from_db()
    assert not user.is_locked
    assert AuditLog.objects.get(action=actions.USER_UNLOCKED).actor == owner


def test_deactivate_and_activate_actions(admin_client, owner, make_user):
    user = make_user("cash", role=Role.CASHIER)
    run_action(admin_client, "deactivate_accounts", [user])
    user.refresh_from_db()
    assert not user.is_active
    entry = AuditLog.objects.get(action=actions.USER_DEACTIVATED)
    assert entry.metadata["reason"] == "Deactivated in the admin"
    run_action(admin_client, "activate_accounts", [user])
    user.refresh_from_db()
    assert user.is_active


def test_rules_still_apply_to_actions(admin_client, owner):
    res = run_action(admin_client, "deactivate_accounts", [owner])
    owner.refresh_from_db()
    assert owner.is_active
    assert "can&#x27;t deactivate your own account" in res.content.decode()
