"""apps/sales/models.py: bills and credit notes are locked (model, QuerySet and
database triggers); only the payment fields and status can change."""

from decimal import Decimal as D

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction

from apps.sales.models import (
    Cart,
    CartItem,
    CreditNote,
    CreditNoteLine,
    DocumentLocked,
    Invoice,
    InvoiceLine,
)
from apps.sales.services import invoices

pytestmark = pytest.mark.django_db


@pytest.fixture
def bill(bill_factory, egg_puff):
    return bill_factory([(egg_puff, 2)])


@pytest.fixture
def credit_note(bill, owner_user):
    return invoices.cancel_invoice(owner_user, bill, reason="Wrong items")


# --- bills -------------------------------------------------------------------------
def test_bill_fields_cannot_change_through_the_model(bill):
    bill.grand_total = D("1.00")
    with pytest.raises(DocumentLocked):
        bill.save()
    with pytest.raises(DocumentLocked):
        bill.save(update_fields=["grand_total"])
    with pytest.raises(DocumentLocked):
        bill.delete()


def test_only_payment_fields_and_status_can_change(bill):
    bill.note = "x"
    with pytest.raises(DocumentLocked) as exc:
        bill.save(update_fields=["note", "payment_mode"])
    assert exc.value.details == {"fields": ["note"]}
    bill.refresh_from_db()
    bill.payment_mode = "UPI"
    bill.save(update_fields=["payment_mode"])  # allowed (services do this)
    assert Invoice.objects.get(pk=bill.pk).payment_mode == "UPI"


def test_bill_queryset_update_and_delete(bill):
    with pytest.raises(DocumentLocked):
        Invoice.objects.filter(pk=bill.pk).update(grand_total=1)
    with pytest.raises(DocumentLocked):
        Invoice.objects.all().delete()
    Invoice.objects.filter(pk=bill.pk).update(payment_mode="UPI")  # payment fields only: fine


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE sales_invoice SET grand_total = 1",
        "UPDATE sales_invoice SET number = 'CB269999999'",
        "DELETE FROM sales_invoice",
        "UPDATE sales_invoiceline SET quantity = 99",
        "DELETE FROM sales_invoiceline",
        "UPDATE sales_creditnote SET amount = 1",
        "DELETE FROM sales_creditnote",
        "UPDATE sales_creditnoteline SET quantity = 99",
        "DELETE FROM sales_creditnoteline",
    ],
)
def test_database_triggers_block_raw_sql(bill, credit_note, sql):
    with pytest.raises(DatabaseError, match="locked"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(sql)
    assert Invoice.objects.get(pk=bill.pk).grand_total == D("30.00")


def test_raw_sql_may_still_update_payment_columns(bill):
    with connection.cursor() as cursor:
        cursor.execute("UPDATE sales_invoice SET payment_mode = 'UPI' WHERE id = %s", [bill.pk])
    assert Invoice.objects.get(pk=bill.pk).payment_mode == "UPI"


# --- lines and credit notes ----------------------------------------------------------
@pytest.mark.parametrize("model", [InvoiceLine, CreditNote, CreditNoteLine])
def test_fully_locked_rows(credit_note, model):
    row = model.objects.first()
    with pytest.raises(DocumentLocked):
        row.save()
    with pytest.raises(DocumentLocked):
        row.delete()
    with pytest.raises(DocumentLocked):
        model.objects.all().update(created_at=row.created_at)
    with pytest.raises(DocumentLocked):
        model.objects.all().delete()


# --- database safety nets ----------------------------------------------------------------
def test_walk_in_bill_cannot_be_credit_in_the_database(bill):
    with pytest.raises(IntegrityError), transaction.atomic():
        Invoice.objects.filter(pk=bill.pk).update(
            payment_status="CREDIT", payment_mode=None, paid_on=None
        )


def test_paid_bill_needs_a_mode_in_the_database(bill):
    with pytest.raises(IntegrityError), transaction.atomic():
        Invoice.objects.filter(pk=bill.pk).update(payment_mode=None)


def test_cart_item_quantity_and_discount_rules_in_the_database(cashier_user, egg_puff):
    cart = Cart.objects.create(customer_id=1, created_by=cashier_user)
    for bad in (
        {"quantity": 0},
        {"discount_type": "PERCENT", "discount_value": 101},
        {"discount_type": "NONE", "discount_value": 5},
    ):
        fields = {"cart": cart, "product": egg_puff, "quantity": 1, **bad}
        with pytest.raises(IntegrityError), transaction.atomic():
            CartItem.objects.create(**fields)


def test_one_line_per_product_in_a_cart(cashier_user, egg_puff):
    cart = Cart.objects.create(customer_id=1, created_by=cashier_user)
    CartItem.objects.create(cart=cart, product=egg_puff, quantity=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        CartItem.objects.create(cart=cart, product=egg_puff, quantity=2)


def test_readable_names(credit_note, bill):
    line = bill.lines.get()
    note_line = credit_note.lines.get()
    assert str(bill) == bill.number and str(credit_note) == credit_note.number
    assert (
        str(line) == f"{bill.number} #1 Egg Puff"
        and str(note_line) == f"{credit_note.number} #1 Egg Puff"
    )
    assert str(bill.cart).startswith("Cart ") and "Egg Puff" in str(bill.cart.items.get())
