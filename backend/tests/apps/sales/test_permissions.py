"""apps/sales/permissions.py: every role × every billing endpoint (defaults, BILLING B.10),
plus the customer account endpoints (CUSTOMER ACCOUNT A.6).

Allowed roles must never get 403; the others get 403 PERMISSION_DENIED naming
the code(s) they lack."""

import pytest

from apps.accounts import services as account_services
from apps.accounts.models import Role
from apps.sales import permissions, views
from tests.apps.sales.conftest import make_bill, make_cart

pytestmark = pytest.mark.django_db

OWN, MGR, CSH, EMP = Role.OWNER, Role.MANAGER, Role.CASHIER, Role.EMPLOYEE
BASE = "/api/v1/sales"

# (method, url, allowed roles). {cart}, {item}, {bill}, {paid}, {customer} are filled in.
# URLs are under /api/v1/sales/ unless they start with "/".
ENDPOINTS = [
    ("get", "carts/", {OWN, MGR, CSH}),
    ("post", "carts/", {OWN, MGR, CSH}),
    ("get", "carts/{cart}/", {OWN, MGR, CSH}),
    ("patch", "carts/{cart}/", {OWN, MGR, CSH}),
    ("post", "carts/{cart}/items/", {OWN, MGR, CSH}),
    ("patch", "carts/{cart}/items/{item}/", {OWN, MGR, CSH}),
    ("delete", "carts/{cart}/items/{item}/", {OWN, MGR, CSH}),
    ("post", "carts/{cart}/clear/", {OWN, MGR, CSH}),
    ("post", "carts/{cart}/discard/", {OWN, MGR, CSH}),
    ("post", "carts/{cart}/checkout/", {OWN, MGR, CSH}),
    ("get", "invoices/", {OWN, MGR, CSH}),
    ("get", "invoices/{bill}/", {OWN, MGR, CSH}),
    ("post", "invoices/{bill}/mark-paid/", {OWN, MGR, CSH}),
    ("post", "invoices/mark-paid/", {OWN, MGR, CSH}),
    ("post", "invoices/{paid}/undo-paid/", {OWN, MGR, CSH}),
    ("post", "invoices/{paid}/cancel/", {OWN, MGR}),
    ("get", "credit-notes/", {OWN, MGR, CSH}),
    ("get", "credit-notes/1/", {OWN, MGR, CSH}),
    ("get", "outstanding/", {OWN, MGR, CSH}),
    ("get", "outstanding/{customer}/", {OWN, MGR, CSH}),
    ("get", "sequences/", {OWN, MGR}),
    # Feature 4: customers.view AND sales.view_history → Owner and Manager only.
    ("get", "/api/v1/customers/{customer}/account/", {OWN, MGR}),
    ("get", "/api/v1/customers/{customer}/purchases/", {OWN, MGR}),
]


def test_every_action_has_a_permission():
    for viewset, table in (
        (views.CartViewSet, permissions.CART_PERMISSIONS),
        (views.InvoiceViewSet, permissions.INVOICE_PERMISSIONS),
        (views.CreditNoteViewSet, permissions.CREDIT_NOTE_PERMISSIONS),
        (views.OutstandingViewSet, permissions.OUTSTANDING_PERMISSIONS),
        (views.SequenceViewSet, permissions.SEQUENCE_PERMISSIONS),
        (views.CustomerHistoryViewSet, permissions.CUSTOMER_HISTORY_PERMISSIONS),
    ):
        defined = {"list", "retrieve", "create", "partial_update", "update_credit", "remove_item"}
        defined = {a for a in defined if hasattr(viewset, a)}
        defined |= {a.__name__ for a in viewset.get_extra_actions()}
        assert defined == set(table), viewset.__name__


def test_the_table_above_covers_all_23_endpoints():
    assert len(ENDPOINTS) == 23


@pytest.mark.parametrize("role", [OWN, MGR, CSH, EMP])
@pytest.mark.parametrize("method,url,allowed", ENDPOINTS, ids=[f"{m} {u}" for m, u, _ in ENDPOINTS])
def test_role_access(make_user, client_as, owner_user, hotel, egg_puff, role, method, url, allowed):
    cart = make_cart(owner_user, [(egg_puff, 1)])
    bill = make_bill(owner_user, [(egg_puff, 1)], customer=hotel, payment_status="CREDIT")
    paid = make_bill(owner_user, [(egg_puff, 1)], customer=hotel, payment_mode="CASH")
    path = url.format(
        cart=cart.pk, item=cart.items.get().pk, bill=bill.pk, paid=paid.pk, customer=hotel.pk
    )
    path = path if path.startswith("/") else f"{BASE}/{path}"
    client = client_as(make_user("someone", role=role))
    res = getattr(client, method)(path, {}, format="json")
    if role in allowed:
        assert res.status_code != 403, (res.status_code, res.data)
    else:
        assert res.status_code == 403
        assert res.data["error"]["code"] == "PERMISSION_DENIED"
        assert set(res.data["error"]["details"]) & {"required", "required_any"}


def test_billing_tables_use_known_codes():
    from apps.accounts import permissions_catalog as catalog

    for table in (
        permissions.CART_PERMISSIONS,
        permissions.INVOICE_PERMISSIONS,
        permissions.CREDIT_NOTE_PERMISSIONS,
        permissions.OUTSTANDING_PERMISSIONS,
        permissions.SEQUENCE_PERMISSIONS,
        permissions.CUSTOMER_HISTORY_PERMISSIONS,
    ):
        for codes in table.values():
            for code in codes if isinstance(codes, tuple) else [codes]:  # AnyOf is a tuple
                assert catalog.is_known(code), code


def test_customer_history_needs_both_codes(make_user, client_as, owner_user, hotel):
    """The 403 names the missing code; if the Owner switches sales.view_history on
    for cashiers (roles screen), cashiers see customer history too."""
    url = f"/api/v1/customers/{hotel.pk}/account/"
    employee = client_as(make_user("emp", role=EMP)).get(url)
    assert employee.data["error"]["details"] == {"required": "customers.view"}
    cashier = client_as(make_user("cash", role=CSH))
    assert cashier.get(url).data["error"]["details"] == {"required": "sales.view_history"}
    account_services.set_role_permissions(owner_user, CSH, {"sales.view_history": True})
    assert cashier.get(url).status_code == 200
