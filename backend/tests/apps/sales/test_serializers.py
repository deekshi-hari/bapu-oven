"""apps/sales/serializers.py: writable vs read-only fields and reply shapes."""

from decimal import Decimal as D

import pytest

from apps.sales import serializers as s
from apps.sales.services import carts
from tests.apps.sales.conftest import make_bill, make_cart

pytestmark = pytest.mark.django_db


def writable(serializer):
    return {n for n, f in serializer.fields.items() if not f.read_only}


@pytest.mark.parametrize(
    "serializer,fields",
    [
        (s.CartSerializer(), set()),
        (s.CartBriefSerializer(), set()),
        (s.CartCreateSerializer(), {"customer", "label", "note"}),
        (
            s.CartUpdateSerializer(),
            {"customer", "label", "note", "status", "bill_discount_type", "bill_discount_value"},
        ),
        (s.CartItemAddSerializer(), {"product", "quantity", "discount_type", "discount_value"}),
        (s.CartItemUpdateSerializer(), {"quantity", "discount_type", "discount_value"}),
        (
            s.CheckoutSerializer(),
            {"payment_status", "payment_mode", "amount_tendered", "acknowledged_warnings"},
        ),
        (s.InvoiceListSerializer(), set()),
        (s.InvoiceDetailSerializer(), set()),
        (s.MarkPaidSerializer(), {"payment_mode", "paid_on"}),
        (s.BulkMarkPaidSerializer(), {"invoice_ids", "payment_mode", "paid_on"}),
        (s.UndoPaidSerializer(), {"reason"}),
        (s.CancelInvoiceSerializer(), {"reason", "refund_mode"}),
        (s.CreditNoteListSerializer(), set()),
        (s.CreditNoteDetailSerializer(), set()),
        (s.OutstandingSummarySerializer(), set()),
        (s.CustomerOutstandingSerializer(), set()),
        (s.SequenceSerializer(), set()),
    ],
    ids=lambda v: type(v).__name__ if not isinstance(v, set) else "",
)
def test_writable_fields(serializer, fields):
    assert writable(serializer) == fields


def test_payment_modes_are_cash_or_upi_only():
    assert set(s.CheckoutSerializer().fields["payment_mode"].choices) == {"CASH", "UPI"}
    assert set(s.CartUpdateSerializer().fields["status"].choices) == {"OPEN", "HELD"}


def test_money_has_two_decimals_and_quantities_three(cashier_user, tea_cake):
    view = carts.cart_view(make_cart(cashier_user, [(tea_cake, "0.347")]))
    data = s.CartSerializer(view).data
    assert data["items"][0]["quantity"] == "0.347" and data["items"][0]["gross_amount"] == "124.92"
    assert (
        data["totals"]["grand_total"] == "124.92" and data["totals"]["discount_limit_pct"] == "2.00"
    )


def test_unavailable_items_and_invoice_link(owner_user, cashier_user, egg_puff, tea_cake):
    from apps.catalog.services import set_product_active

    cart = make_cart(cashier_user, [(egg_puff, 1), (tea_cake, 1)])
    set_product_active(owner_user, tea_cake, False)
    data = s.CartSerializer(carts.cart_view(cart)).data
    assert data["unavailable_items"][0]["code"] == "PRODUCT_INACTIVE"
    assert data["items"][1]["available"] is False and data["items"][1]["unit_price"] is None
    assert data["invoice"] is None


def test_checkout_serializer_rejects_three_decimals_of_cash():
    serializer = s.CheckoutSerializer(
        data={"payment_status": "PAID", "payment_mode": "CASH", "amount_tendered": "10.005"}
    )
    assert not serializer.is_valid() and "amount_tendered" in serializer.errors


def test_invoice_detail_shape(owner_user, hotel, egg_puff):
    bill = make_bill(owner_user, [(egg_puff, 10)], customer=hotel, payment_status="CREDIT")
    data = s.InvoiceDetailSerializer(bill).data
    assert set(data) >= {"number", "lines", "credit_note", "due_date", "is_overdue", "grand_total"}
    assert data["grand_total"] == "120.00" and data["credit_note"] is None
    assert D(data["lines"][0]["net_amount"]) == D("120.00")
