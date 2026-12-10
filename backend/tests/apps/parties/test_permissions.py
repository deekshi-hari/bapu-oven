"""apps/parties/permissions.py: every role × every customer endpoint.

Defaults: customers.view → Owner, Manager, Cashier; customers.manage → Owner, Manager.
"""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.models import Role
from apps.parties import permissions, views

pytestmark = pytest.mark.django_db

VIEW, MANAGE = "customers.view", "customers.manage"
ALLOWED = {VIEW: {Role.OWNER, Role.MANAGER, Role.CASHIER}, MANAGE: {Role.OWNER, Role.MANAGER}}
BASE = "/api/v1/customers"

ENDPOINTS = [
    ("get", "", VIEW),
    ("post", "", MANAGE),
    ("get", "{id}/", VIEW),
    ("patch", "{id}/", MANAGE),
    ("post", "{id}/deactivate/", MANAGE),
    ("post", "{id}/activate/", MANAGE),
    ("get", "{id}/credit/", VIEW),
    ("patch", "{id}/credit/", MANAGE),
    ("get", "walk-in/", VIEW),
    ("get", "export/", VIEW),
    ("get", "import-template/", MANAGE),
    ("post", "import/", MANAGE),
]


def test_every_action_has_a_permission():
    actions = {"list", "retrieve", "create", "partial_update", "update_credit"}
    actions |= {a.__name__ for a in views.CustomerViewSet.get_extra_actions()}
    assert actions == set(permissions.CUSTOMER_PERMISSIONS)


def test_the_table_above_covers_all_12_endpoints():
    assert len(ENDPOINTS) == 12


@pytest.mark.parametrize("role", [Role.OWNER, Role.MANAGER, Role.CASHIER, Role.EMPLOYEE])
@pytest.mark.parametrize(
    "method,url,code", ENDPOINTS, ids=[f"{m} {u or '/'}" for m, u, _ in ENDPOINTS]
)
def test_role_access(make_user, client_as, hotel, role, method, url, code):
    client = client_as(make_user("someone", role=role))
    data = {"file": SimpleUploadedFile("c.csv", b"name\nX\n")} if url == "import/" else {}
    res = getattr(client, method)(
        f"{BASE}/" + url.format(id=hotel.pk), data, format="multipart" if data else "json"
    )
    if role in ALLOWED[code]:
        assert res.status_code != 403, res.data
    else:
        assert res.status_code == 403 and res.data["error"]["details"] == {"required": code}
