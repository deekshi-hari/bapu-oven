"""apps/sales/filters.py: bill, credit-note and cart list filters."""

from datetime import date

import pytest
from freezegun import freeze_time

from apps.sales.filters import CartFilter, CreditNoteFilter, InvoiceFilter
from apps.sales.models import Cart, CreditNote, Invoice
from apps.sales.services import carts, invoices
from tests.apps.sales.conftest import make_bill

pytestmark = pytest.mark.django_db


class Request:
    def __init__(self, user):
        self.user = user


@pytest.fixture
def bills(owner_user, hotel, egg_puff):
    with freeze_time("2026-11-20 10:00:00+05:30"):
        overdue = make_bill(owner_user, [(egg_puff, 1)], customer=hotel, payment_status="CREDIT")
        upi = make_bill(owner_user, [(egg_puff, 1)], payment_mode="UPI")
    with freeze_time("2026-11-22 10:00:00+05:30"):
        today = make_bill(owner_user, [(egg_puff, 2)], customer=hotel, payment_status="CREDIT")
        cash = make_bill(owner_user, [(egg_puff, 3)])
        invoices.cancel_invoice(owner_user, cash, reason="Wrong")
    return {"overdue": overdue, "upi": upi, "today": today, "cash": cash}


@freeze_time("2026-11-22 12:00:00+05:30")
@pytest.mark.parametrize(
    "params,expected",
    [
        ({"overdue": "true"}, ["overdue"]),
        ({"overdue": "false"}, ["upi", "today", "cash"]),
        ({"date_from": "2026-11-21"}, ["today", "cash"]),
        ({"date_to": "2026-11-20"}, ["overdue", "upi"]),
        ({"payment_mode": "UPI"}, ["upi"]),
        ({"status": "CANCELLED"}, ["cash"]),
        ({"channel": "RETAIL"}, ["upi", "cash"]),
        ({"number": "WS"}, ["overdue", "today"]),
    ],
)
def test_invoice_filters(bills, params, expected):
    found = set(InvoiceFilter(params, queryset=Invoice.objects.all()).qs)
    assert found == {bills[name] for name in expected}


def test_invoice_filter_by_customer(bills, hotel):
    assert set(InvoiceFilter({"customer": hotel.pk}, queryset=Invoice.objects.all()).qs) == {
        bills["overdue"],
        bills["today"],
    }


def test_credit_note_filters(bills):
    qs = CreditNote.objects.all()
    assert (
        CreditNoteFilter({"invoice_was": "PAID", "refund_mode": "CASH"}, queryset=qs).qs.count()
        == 1
    )
    assert CreditNoteFilter({"date_to": date(2026, 11, 21)}, queryset=qs).qs.count() == 0


def test_cart_filter_mine(owner_user, cashier_user):
    mine = carts.create_cart(cashier_user)
    carts.create_cart(owner_user)
    qs = Cart.objects.all()
    assert list(CartFilter({"mine": "true"}, queryset=qs, request=Request(cashier_user)).qs) == [
        mine
    ]
    assert CartFilter({"mine": "false"}, queryset=qs, request=Request(cashier_user)).qs.count() == 1


def test_filters_ignore_empty_values(bills):
    assert InvoiceFilter({"overdue": ""}, queryset=Invoice.objects.all()).qs.count() == 4
    assert (
        CartFilter({"mine": ""}, queryset=Cart.objects.all(), request=None).qs.count()
        == Cart.objects.count()
    )
