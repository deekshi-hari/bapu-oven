"""audit-logs/ endpoint and its filters."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services
from apps.accounts.models import Role, User
from apps.audit import actions
from apps.audit.context import request_context
from apps.audit.models import AuditLog
from apps.audit.services import log_event

pytestmark = pytest.mark.django_db
URL = "/api/v1/audit-logs/"
RID = "3f1c2a8e-0000-4000-8000-000000000001"


def as_user(user):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {services.issue_tokens(user)['access']}")
    return client


def actions_of(res):
    return [row["action"] for row in res.data["results"]]


@pytest.fixture
def owner(make_user):
    return make_user("owner", role=Role.OWNER)


@pytest.fixture
def history(owner, make_user):
    """A few entries: a role change, a failed login, an old deactivation."""
    ravi = make_user("ravi", role=Role.CASHIER)
    with request_context(request_id=RID):
        services.update_user(owner, ravi, role=Role.MANAGER)  # user.role_changed
    with pytest.raises(services.InvalidCredentials):
        services.authenticate_user("ravi", "wrong")  # auth.login FAILURE
    log_event(actions.USER_DEACTIVATED, actor=owner, target=ravi)
    # Entries are append-only (no updates), so create an "old" one directly:
    AuditLog(
        action="user.unlocked", actor=owner, timestamp=timezone.now() - timedelta(days=40)
    ).save()
    return as_user(owner), ravi


def test_list_newest_first(history):
    client, _ = history
    res = client.get(URL)
    assert res.status_code == 200
    assert actions_of(res)[:3] == ["user.deactivated", "auth.login", "user.role_changed"]
    assert actions_of(res)[-1] == "user.unlocked"


@pytest.mark.parametrize(
    "query,expected",
    [
        ("action=auth.login", ["auth.login"]),
        ("action_prefix=user.", ["user.deactivated", "user.role_changed", "user.unlocked"]),
        ("status=FAILURE", ["auth.login"]),
        ("actor_username=OWNER&action_prefix=user.role", ["user.role_changed"]),
        ("target_type=accounts.user", ["user.deactivated", "auth.login", "user.role_changed"]),
        ("target_type=sales.invoice", []),
        (f"request_id={RID}", ["user.role_changed"]),
        ("search=ravi&status=SUCCESS", ["user.deactivated", "user.role_changed"]),
        (
            "ordering=action&action_prefix=user.",
            ["user.deactivated", "user.role_changed", "user.unlocked"],
        ),
    ],
)
def test_filters(history, query, expected):
    client, _ = history
    res = client.get(f"{URL}?{query}")
    assert res.status_code == 200, res.data
    assert actions_of(res) == expected


def test_filter_by_actor_and_target_id(history, owner):
    client, ravi = history
    res = client.get(f"{URL}?actor={owner.pk}&target_id={ravi.pk}")
    assert actions_of(res) == ["user.deactivated", "user.role_changed"]


def test_date_filters_use_shop_local_dates(history):
    client, _ = history
    today = timezone.localdate()
    res = client.get(f"{URL}?date_from={today}")
    assert "user.unlocked" not in actions_of(res) and len(actions_of(res)) == 3
    res = client.get(f"{URL}?date_to={today - timedelta(days=30)}")
    assert actions_of(res) == ["user.unlocked"]


def test_retrieve(history):
    client, _ = history
    entry = AuditLog.objects.get(action="user.role_changed")
    res = client.get(f"{URL}{entry.pk}/")
    assert res.status_code == 200 and res.data["changes"] == {"role": ["CASHIER", "MANAGER"]}


def test_read_only(history):
    client, _ = history
    entry = AuditLog.objects.first()
    assert client.post(URL, {"action": "x"}).status_code == 405
    assert client.patch(f"{URL}{entry.pk}/", {"action": "x"}).status_code == 405
    assert client.delete(f"{URL}{entry.pk}/").status_code == 405


@pytest.mark.parametrize("role", [Role.MANAGER, Role.CASHIER, Role.EMPLOYEE])
def test_owner_only(make_user, role):
    res = as_user(make_user("x", role=role)).get(URL)
    assert res.status_code == 403


def test_unknown_filter_value(history):
    client, _ = history
    assert client.get(f"{URL}?status=MAYBE").status_code == 400
    assert User.objects.count() == 2
