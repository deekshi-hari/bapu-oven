import uuid

import pytest
from django.db import DatabaseError, connection, transaction

from apps.accounts.models import Role, User
from apps.audit import actions
from apps.audit.models import REDACTED, AppendOnlyError, AuditLog

pytestmark = pytest.mark.django_db

JWT = "eyJhbGciOiJIUzI1NiJ9.eyJ1c2VyX2lkIjoxfQ.c2lnbmF0dXJl"


@pytest.fixture
def owner(make_user):
    return make_user("owner", role=Role.OWNER)


@pytest.fixture
def entry(owner, user):
    log = AuditLog(
        actor=owner, action=actions.USER_ROLE_CHANGED, changes={"role": ["CASHIER", "MANAGER"]}
    )
    log.set_target(user)
    log.save()
    return log


def test_entry_snapshots_actor_and_target(entry, owner, user):
    assert entry.actor_username == "owner"
    assert entry.actor_role == Role.OWNER
    assert entry.target_type.model == "user"
    assert entry.target_id == str(user.pk)
    assert entry.target_repr == str(user)
    assert entry.status == AuditLog.Status.SUCCESS
    assert AuditLog.objects.for_target(user).get() == entry


def test_snapshot_survives_rename_and_role_change(entry, owner):
    owner.username = "owner-renamed"
    owner.role = Role.MANAGER
    owner.save()
    entry.refresh_from_db()
    assert (entry.actor_username, entry.actor_role) == ("owner", Role.OWNER)


def test_failed_login_without_actor():
    log = AuditLog.objects.create(
        action=actions.AUTH_LOGIN,
        status=AuditLog.Status.FAILURE,
        metadata={"attempted_username": "nobody"},
        ip_address="192.168.1.20",
        request_id=uuid.uuid4(),
    )
    assert log.actor is None and log.actor_username == ""


def test_secrets_are_never_stored():
    log = AuditLog.objects.create(
        action=actions.AUTH_PASSWORD_CHANGED,
        changes={
            "password": ["old-hash", "new-hash"],
            "must_change_password": [True, False],  # not a secret: kept
        },
        metadata={
            "new_password": "Secret123!",
            "refresh": JWT,
            "api_token": "abc",
            "client_secret": "xyz",
            "nested": [{"access": JWT, "note": JWT}],
        },
    )
    log.refresh_from_db()
    assert log.changes == {"must_change_password": [True, False]}
    assert log.metadata == {"nested": [{"note": REDACTED}]}


def test_long_text_is_truncated():
    log = AuditLog.objects.create(action="auth.login", user_agent="x" * 1000)
    assert len(log.user_agent) == 255


def test_newest_first(owner):
    first = AuditLog.objects.create(action="auth.login", actor=owner)
    second = AuditLog.objects.create(action="auth.logout", actor=owner)
    assert list(AuditLog.objects.all()[:2]) == [second, first]


# --- append-only: model, queryset, database -------------------------------------
def test_cannot_save_existing_entry(entry):
    entry.action = "something.else"
    with pytest.raises(AppendOnlyError):
        entry.save()


def test_cannot_delete_entry(entry):
    with pytest.raises(AppendOnlyError):
        entry.delete()


@pytest.mark.parametrize("op", ["update", "delete", "bulk_update"])
def test_queryset_cannot_change_entries(entry, op):
    qs = AuditLog.objects.all()
    with pytest.raises(AppendOnlyError):
        if op == "update":
            qs.update(action="x")
        elif op == "delete":
            qs.delete()
        else:
            entry.action = "x"
            AuditLog.objects.bulk_update([entry], ["action"])


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE audit_auditlog SET action = 'tampered'",
        "DELETE FROM audit_auditlog",
    ],
)
def test_database_triggers_block_raw_sql(entry, sql):
    with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(sql)
    entry.refresh_from_db()
    assert entry.action == actions.USER_ROLE_CHANGED


def test_users_with_audit_history_are_protected(entry, owner):
    # Users are never deleted anyway; this documents that history keeps them referenced.
    assert User.objects.filter(pk=owner.pk).exists()
    assert owner.audit_entries.count() == 1
