import uuid
from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import AnonymousUser

from apps.audit.context import get_request_context, request_context
from apps.audit.services import diff, log_event, snapshot

pytestmark = pytest.mark.django_db


def test_log_event_uses_request_context(user):
    rid = uuid.uuid4()
    with request_context(ip_address="10.0.0.7", user_agent="Chrome", request_id=rid):
        entry = log_event("user.updated", actor=user, target=user, changes={"phone": ["", "1"]})
    assert (entry.ip_address, entry.user_agent, entry.request_id) == ("10.0.0.7", "Chrome", rid)
    assert get_request_context().ip_address is None  # restored afterwards


def test_anonymous_actor_is_stored_as_none():
    entry = log_event("auth.login", actor=AnonymousUser(), target_repr="something")
    assert entry.actor is None and entry.target_repr == "something"


def test_diff_only_changed_and_jsonable():
    before = {"a": 1, "b": Decimal("1.50"), "c": date(2025, 4, 1), "d": "same"}
    after = {"a": 2, "b": Decimal("2.00"), "c": date(2025, 4, 1), "d": "same"}
    assert diff(before, after) == {"a": [1, 2], "b": ["1.50", "2.00"]}
    assert diff({}, {"x": 1}, fields=["x", "y"]) == {"x": [None, 1]}


def test_snapshot(user):
    assert snapshot(user, ["username", "role"]) == {"username": "cashier1", "role": "CASHIER"}
