from datetime import timedelta

import pytest
from django.apps import apps as django_apps
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import Role, RolePermission, User
from apps.core.exceptions import DomainError

pytestmark = pytest.mark.django_db

PW = "Str0ng-Pass!2025"


# --- defaults & superuser -------------------------------------------------
def test_new_user_defaults_to_employee():
    assert User.objects.create_user("asha", password=PW).role == Role.EMPLOYEE
    assert User(username="x").role == Role.EMPLOYEE


def test_createsuperuser_is_owner_with_admin_access():
    owner = User.objects.create_superuser("owner", "o@example.com", PW)
    assert owner.role == Role.OWNER
    assert owner.is_staff and owner.is_superuser


def test_superuser_must_be_owner():
    with pytest.raises(ValueError):
        User.objects.create_superuser("bad", "b@example.com", PW, role=Role.CASHIER)


# --- admin access follows the role ----------------------------------------
def test_only_owners_are_staff():
    u = User.objects.create_user("m", password=PW, role=Role.MANAGER, is_staff=True)
    assert u.is_staff is False
    u.role = Role.OWNER
    u.save()
    assert User.objects.get(pk=u.pk).is_staff is True


def test_demoting_owner_removes_admin_and_superuser_even_with_update_fields():
    owner = User.objects.create_superuser("owner", "o@example.com", PW)
    owner.role = Role.MANAGER
    owner.save(update_fields=["role"])
    owner.refresh_from_db()
    assert (owner.role, owner.is_staff, owner.is_superuser) == (Role.MANAGER, False, False)


# --- never deleted ----------------------------------------------------------
def test_users_cannot_be_deleted():
    u = User.objects.create_user("asha", password=PW)
    with pytest.raises(DomainError) as exc:
        u.delete()
    assert exc.value.code == "USER_DELETE_NOT_ALLOWED"
    with pytest.raises(DomainError):
        User.objects.filter(pk=u.pk).delete()
    assert User.objects.filter(pk=u.pk).exists()


# --- username is unique ignoring case ----------------------------------------
def test_username_is_case_insensitive_unique():
    User.objects.create_user("Ravi", password=PW)
    with pytest.raises(ValidationError):
        User(username="ravi").validate_constraints()
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("RAVI", password=PW)


# --- permissions --------------------------------------------------------------
def test_effective_permissions_use_owner_switches(make_user):
    owner = make_user("owner", role=Role.OWNER)
    cashier = make_user("c1", role=Role.CASHIER)
    assert not cashier.has_permission_code("sales.cancel_invoice")

    RolePermission.objects.create(
        role=Role.CASHIER, permission="sales.cancel_invoice", allowed=True, updated_by=owner
    )
    RolePermission.objects.create(
        role=Role.CASHIER, permission="payments.record", allowed=False, updated_by=owner
    )
    # Cached on the instance until cleared / reloaded (i.e. the next request).
    assert not cashier.has_permission_code("sales.cancel_invoice")
    fresh = User.objects.get(pk=cashier.pk)
    assert fresh.has_permission_code("sales.cancel_invoice")
    assert not fresh.has_permission_code("payments.record")


def test_switches_for_one_role_do_not_affect_another(make_user):
    owner = make_user("owner", role=Role.OWNER)
    RolePermission.objects.create(
        role=Role.MANAGER, permission="costs.view", allowed=True, updated_by=owner
    )
    assert make_user("m", role=Role.MANAGER).has_permission_code("costs.view")
    assert not make_user("c", role=Role.CASHIER).has_permission_code("costs.view")


def test_owner_has_all_and_inactive_has_none(make_user):
    owner = make_user("owner", role=Role.OWNER)
    assert owner.has_permission_code("users.manage")
    owner.is_active = False
    owner.save()
    assert owner.get_permissions() == frozenset()


def test_unknown_permission_code_fails_loudly(make_user):
    with pytest.raises(ValueError):
        make_user().has_permission_code("sales.cancel_invoic")  # typo


def test_role_change_clears_cached_permissions(make_user):
    u = make_user("u", role=Role.EMPLOYEE)
    assert not u.has_permission_code("sales.counter_bill")
    u.role = Role.CASHIER
    u.save()
    assert u.has_permission_code("sales.counter_bill")


def test_role_label():
    assert User(role=Role.EMPLOYEE).role_label == "Employee"


# --- login lock ---------------------------------------------------------------
def test_is_locked():
    u = User(username="x")
    assert not u.is_locked
    u.locked_until = timezone.now() + timedelta(minutes=5)
    assert u.is_locked
    u.locked_until = timezone.now() - timedelta(seconds=1)
    assert not u.is_locked


# --- RolePermission rules -----------------------------------------------------
@pytest.mark.parametrize(
    "role,permission",
    [
        (Role.MANAGER, "users.manage"),  # locked
        (Role.CASHIER, "not.a.permission"),  # unknown
        (Role.OWNER, "costs.view"),  # owner can't be switched
    ],
)
def test_role_permission_rejects_bad_rows(make_user, role, permission):
    owner = make_user("owner", role=Role.OWNER)
    with pytest.raises(ValidationError):
        RolePermission.objects.create(
            role=role, permission=permission, allowed=True, updated_by=owner
        )
    assert not RolePermission.objects.exists()


def test_database_rejects_owner_role_switch_even_bypassing_save(make_user):
    owner = make_user("owner", role=Role.OWNER)
    with pytest.raises(IntegrityError), transaction.atomic():
        RolePermission.objects.bulk_create(
            [
                RolePermission(
                    role=Role.OWNER, permission="costs.view", allowed=False, updated_by=owner
                )
            ]
        )


def test_one_switch_per_role_and_permission(make_user):
    owner = make_user("owner", role=Role.OWNER)
    RolePermission.objects.create(
        role=Role.MANAGER, permission="costs.view", allowed=True, updated_by=owner
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        RolePermission.objects.create(
            role=Role.MANAGER, permission="costs.view", allowed=False, updated_by=owner
        )


# --- migration 0002 data step ---------------------------------------------------
def test_migration_renames_production_to_employee_and_syncs_admin_access():
    from importlib import import_module

    migration = import_module("apps.accounts.migrations.0002_roles_employee_and_security_fields")
    a = User.objects.create_user("baker", password=PW)
    b = User.objects.create_user("boss", password=PW, role=Role.OWNER)
    # Simulate rows as they looked before the migration.
    User.objects.filter(pk=a.pk).update(role="PRODUCTION", is_staff=True)
    User.objects.filter(pk=b.pk).update(is_staff=False)

    migration.forwards(django_apps, None)

    a.refresh_from_db()
    b.refresh_from_db()
    assert (a.role, a.is_staff) == (Role.EMPLOYEE, False)
    assert b.is_staff is True
