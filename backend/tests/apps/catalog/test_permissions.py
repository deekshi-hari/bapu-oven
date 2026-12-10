"""apps/catalog/permissions.py: every role × every catalogue endpoint.

Defaults (Feature 1 catalogue): catalog.view → Owner, Manager, Cashier, Employee;
catalog.manage → Owner, Manager. Allowed roles must never get 403; the others
get 403 PERMISSION_DENIED naming the code.
"""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.models import Role
from apps.catalog import permissions, views

pytestmark = pytest.mark.django_db

VIEW, MANAGE = "catalog.view", "catalog.manage"
ALLOWED = {
    VIEW: {Role.OWNER, Role.MANAGER, Role.CASHIER, Role.EMPLOYEE},
    MANAGE: {Role.OWNER, Role.MANAGER},
}
BASE = "/api/v1/catalog"

# (method, url template, permission). {unit}, {category}, {product} are filled with real ids.
ENDPOINTS = [
    ("get", "units/", VIEW),
    ("post", "units/", MANAGE),
    ("get", "units/{unit}/", VIEW),
    ("patch", "units/{unit}/", MANAGE),
    ("post", "units/{unit}/deactivate/", MANAGE),
    ("post", "units/{unit}/activate/", MANAGE),
    ("get", "categories/", VIEW),
    ("post", "categories/", MANAGE),
    ("get", "categories/{category}/", VIEW),
    ("patch", "categories/{category}/", MANAGE),
    ("post", "categories/{category}/deactivate/", MANAGE),
    ("post", "categories/{category}/activate/", MANAGE),
    ("post", "categories/reorder/", MANAGE),
    ("get", "products/", VIEW),
    ("post", "products/", MANAGE),
    ("get", "products/{product}/", VIEW),
    ("patch", "products/{product}/", MANAGE),
    ("post", "products/{product}/deactivate/", MANAGE),
    ("post", "products/{product}/activate/", MANAGE),
    ("get", "products/screen/?channel=retail", VIEW),
    ("post", "products/bulk-price-update/", MANAGE),
    ("get", "products/export/", VIEW),
    ("get", "products/import-template/", MANAGE),
    ("post", "products/import/", MANAGE),
]


def test_every_action_has_a_permission():
    for viewset, table in (
        (views.UnitViewSet, permissions.UNIT_PERMISSIONS),
        (views.CategoryViewSet, permissions.CATEGORY_PERMISSIONS),
        (views.ProductViewSet, permissions.PRODUCT_PERMISSIONS),
    ):
        actions = {a.__name__ for a in viewset.get_extra_actions()} | {
            "list",
            "retrieve",
            "create",
            "partial_update",
        }
        assert actions == set(table), viewset.__name__


def test_the_table_above_covers_all_24_endpoints():
    assert len(ENDPOINTS) == 24


@pytest.mark.parametrize("role", [Role.OWNER, Role.MANAGER, Role.CASHIER, Role.EMPLOYEE])
@pytest.mark.parametrize("method,url,code", ENDPOINTS, ids=[f"{m} {u}" for m, u, _ in ENDPOINTS])
def test_role_access(make_user, client_as, egg_puff, puffs, pcs, role, method, url, code):
    client = client_as(make_user("someone", role=role))
    path = f"{BASE}/" + url.format(unit=pcs.pk, category=puffs.pk, product=egg_puff.pk)
    data = {}
    if url == "products/import/":
        data = {"file": SimpleUploadedFile("p.csv", b"name\nX\n")}
    res = getattr(client, method)(path, data, format="multipart" if data else "json")
    if role in ALLOWED[code]:
        assert res.status_code != 403, res.data
    else:
        assert res.status_code == 403
        assert res.data["error"] == {
            "code": "PERMISSION_DENIED",
            "message": "You don't have permission to do this.",
            "details": {"required": code},
        }
