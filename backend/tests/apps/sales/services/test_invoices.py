"""apps/sales/services/invoices.py: who sees which bills, mark paid (one / many),
undo paid, cancel with a credit note; outstanding stays right after every step."""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from freezegun import freeze_time

from apps.accounts.services import PermissionDeniedError
from apps.audit import actions
from apps.audit.models import AuditLog
from apps.core.errors import DomainError
from apps.parties.models import Customer
from apps.sales.models import CreditNote, Invoice
from apps.sales.services import invoices
from apps.sales.services.outstanding import recompute_outstanding

pytestmark = pytest.mark.django_db


def outstanding(customer):
    return Customer.objects.get(pk=customer.pk).outstanding_balance


def code_of(excinfo):
    return excinfo.value.code


@pytest.fixture
def credit_bill(bill_factory, hotel, egg_puff):
    """WS bill of ₹120.00 on credit for Hotel Sagar."""
    return bill_factory([(egg_puff, 10)], customer=hotel, payment_status="CREDIT")


@pytest.fixture
def cash_bill(bill_factory, egg_puff, tea_cake):
    """CB bill of ₹154.92, paid by cash."""
    return bill_factory([(egg_puff, 2), (tea_cake, "0.347")])


# ===========================================================================
# Mark paid
# ===========================================================================
class TestMarkPaid:
    @pytest.mark.parametrize("role", ["owner_user", "manager_user", "cashier_user"])
    def test_owner_manager_cashier_can_mark_paid(self, request, credit_bill, hotel, role):
        actor = request.getfixturevalue(role)
        invoice = invoices.mark_paid(actor, credit_bill, payment_mode="UPI")
        assert (invoice.payment_status, invoice.payment_mode, invoice.paid_on) == (
            "PAID",
            "UPI",
            date.today(),
        )
        assert invoice.payment_updated_by == actor and outstanding(hotel) == 0
        entry = AuditLog.objects.get(action=actions.INVOICE_PAYMENT_STATUS_CHANGED)
        assert entry.changes["payment_status"] == ["CREDIT", "PAID"] and entry.actor == actor

    def test_employee_cannot(self, employee_user, credit_bill):
        with pytest.raises(PermissionDeniedError):
            invoices.mark_paid(employee_user, credit_bill, payment_mode="CASH")

    def test_bill_itself_does_not_change(self, cashier_user, credit_bill):
        invoices.mark_paid(cashier_user, credit_bill, payment_mode="CASH")
        bill = Invoice.objects.get(pk=credit_bill.pk)
        assert (bill.grand_total, bill.number, bill.due_date) == (
            credit_bill.grand_total,
            credit_bill.number,
            credit_bill.due_date,
        )

    @pytest.mark.parametrize("mode", [None, "CARD", "CASH+UPI"])
    def test_one_mode_for_the_full_amount(self, cashier_user, credit_bill, mode):
        with pytest.raises(DomainError) as exc:
            invoices.mark_paid(cashier_user, credit_bill, payment_mode=mode)
        assert code_of(exc) == "PAYMENT_MODE_REQUIRED"

    def test_already_paid(self, cashier_user, cash_bill):
        with pytest.raises(DomainError) as exc:
            invoices.mark_paid(cashier_user, cash_bill, payment_mode="CASH")
        assert code_of(exc) == "ALREADY_PAID"

    def test_paid_date_rules(self, cashier_user, bill_factory, hotel, egg_puff):
        with freeze_time("2026-11-20 10:00:00+05:30"):
            bill = bill_factory([(egg_puff, 1)], customer=hotel, payment_status="CREDIT")
        with freeze_time("2026-11-22 10:00:00+05:30"):
            for bad in (date(2026, 11, 19), date(2026, 11, 23)):
                with pytest.raises(DomainError) as exc:
                    invoices.mark_paid(cashier_user, bill, payment_mode="CASH", paid_on=bad)
                assert code_of(exc) == "INVALID_PAID_DATE"
            paid = invoices.mark_paid(
                cashier_user, bill, payment_mode="CASH", paid_on=date(2026, 11, 21)
            )
        assert paid.paid_on == date(2026, 11, 21)

    def test_cancelled_bill(self, owner_user, cashier_user, credit_bill):
        invoices.cancel_invoice(owner_user, credit_bill, reason="Duplicate")
        with pytest.raises(DomainError) as exc:
            invoices.mark_paid(cashier_user, credit_bill, payment_mode="CASH")
        assert code_of(exc) == "INVOICE_CANCELLED"


class TestBulkMarkPaid:
    def test_several_bills_of_one_customer(
        self, cashier_user, bill_factory, hotel, egg_puff, tea_cake
    ):
        bills = [
            bill_factory([(egg_puff, n)], customer=hotel, payment_status="CREDIT")
            for n in (1, 2, 3)
        ]
        assert outstanding(hotel) == D("72.00")
        done = invoices.mark_paid_bulk(cashier_user, [b.pk for b in bills], payment_mode="CASH")
        assert [b.payment_status for b in done] == ["PAID"] * 3 and outstanding(hotel) == 0
        assert AuditLog.objects.filter(action=actions.INVOICE_PAYMENT_STATUS_CHANGED).count() == 3
        bulk = AuditLog.objects.get(action=actions.INVOICE_BULK_MARKED_PAID)
        assert bulk.metadata["total"] == "72.00" and len(bulk.metadata["numbers"]) == 3

    def test_all_or_nothing(self, cashier_user, bill_factory, hotel, egg_puff):
        unpaid = bill_factory([(egg_puff, 1)], customer=hotel, payment_status="CREDIT")
        paid = bill_factory([(egg_puff, 1)], customer=hotel, payment_mode="CASH")
        with pytest.raises(DomainError) as exc:
            invoices.mark_paid_bulk(cashier_user, [unpaid.pk, paid.pk], payment_mode="UPI")
        assert code_of(exc) == "ALREADY_PAID"
        assert Invoice.objects.get(pk=unpaid.pk).payment_status == "CREDIT"
        assert outstanding(hotel) == D("12.00")

    def test_one_customer_only(self, owner_user, cashier_user, bill_factory, hotel, egg_puff):
        from apps.parties.services import create_customer
        from tests.apps.parties.conftest import STALL_PLACE

        other, _ = create_customer(
            owner_user, name="Tea Shop", phone="9000000001", credit_limit=D("500"), **STALL_PLACE
        )
        a = bill_factory([(egg_puff, 1)], customer=hotel, payment_status="CREDIT")
        b = bill_factory([(egg_puff, 1)], customer=other, payment_status="CREDIT")
        with pytest.raises(DomainError) as exc:
            invoices.mark_paid_bulk(cashier_user, [a.pk, b.pk], payment_mode="CASH")
        assert code_of(exc) == "MIXED_CUSTOMERS"

    @pytest.mark.parametrize("ids", [[], [999], "dup"])
    def test_bad_ids(self, cashier_user, credit_bill, ids):
        ids = [credit_bill.pk, credit_bill.pk] if ids == "dup" else ids
        with pytest.raises(DomainError) as exc:
            invoices.mark_paid_bulk(cashier_user, ids, payment_mode="CASH")
        assert "invoice_ids" in exc.value.details


# ===========================================================================
# Undo paid
# ===========================================================================
class TestUndoPaid:
    @pytest.mark.parametrize("role", ["owner_user", "manager_user", "cashier_user"])
    def test_owner_manager_cashier_can_undo(self, request, cashier_user, credit_bill, hotel, role):
        invoices.mark_paid(cashier_user, credit_bill, payment_mode="UPI")
        actor = request.getfixturevalue(role)
        invoice = invoices.undo_paid(actor, credit_bill, reason="Marked by mistake")
        assert (invoice.payment_status, invoice.payment_mode, invoice.paid_on) == (
            "CREDIT",
            None,
            None,
        )
        assert invoice.due_date == credit_bill.due_date and outstanding(hotel) == D("120.00")
        entry = AuditLog.objects.filter(action=actions.INVOICE_PAYMENT_STATUS_CHANGED).first()
        assert entry.metadata["reason"] == "Marked by mistake" and entry.actor == actor

    def test_employee_cannot(self, cashier_user, employee_user, credit_bill):
        invoices.mark_paid(cashier_user, credit_bill, payment_mode="UPI")
        with pytest.raises(PermissionDeniedError):
            invoices.undo_paid(employee_user, credit_bill, reason="Marked by mistake")

    def test_reason_required(self, cashier_user, credit_bill):
        invoices.mark_paid(cashier_user, credit_bill, payment_mode="UPI")
        with pytest.raises(DomainError) as exc:
            invoices.undo_paid(cashier_user, credit_bill, reason=" x ")
        assert "reason" in exc.value.details

    def test_walk_in_bills_stay_paid(self, cashier_user, cash_bill):
        with pytest.raises(DomainError) as exc:
            invoices.undo_paid(cashier_user, cash_bill, reason="Marked by mistake")
        assert code_of(exc) == "WALK_IN_MUST_PAY"

    def test_not_paid(self, cashier_user, credit_bill):
        with pytest.raises(DomainError) as exc:
            invoices.undo_paid(cashier_user, credit_bill, reason="Marked by mistake")
        assert code_of(exc) == "NOT_PAID"

    def test_wholesale_bill_paid_at_the_counter_becomes_due(
        self, cashier_user, bill_factory, hotel, egg_puff
    ):
        bill = bill_factory([(egg_puff, 5)], customer=hotel, payment_mode="CASH")  # paid at once
        invoice = invoices.undo_paid(cashier_user, bill, reason="Cash was not received")
        assert invoice.payment_status == "CREDIT" and outstanding(hotel) == D("60.00")


# ===========================================================================
# Cancel with a credit note
# ===========================================================================
class TestCancel:
    def test_paid_bill_full_refund_in_the_same_mode(self, owner_user, cash_bill):
        note = invoices.cancel_invoice(owner_user, cash_bill, reason="Wrong items billed")
        assert note.number.startswith("CN") and note.number.endswith("0000001")
        assert (note.amount, note.refund_amount, note.refund_mode, note.invoice_was) == (
            D("154.92"),
            D("154.92"),
            "CASH",
            "PAID",
        )
        bill = Invoice.objects.get(pk=cash_bill.pk)
        assert (bill.status, bill.number) == ("CANCELLED", cash_bill.number)
        assert [(ln.product_name, ln.net_amount) for ln in note.lines.all()] == [
            ("Egg Puff", D("30.00")),
            ("Tea Cake", D("124.92")),
        ]
        assert (
            AuditLog.objects.get(action=actions.INVOICE_CANCELLED).metadata["credit_note"]
            == note.number
        )
        assert (
            AuditLog.objects.get(action=actions.CREDIT_NOTE_CREATED).metadata["refund_amount"]
            == "154.92"
        )

    def test_paid_bill_refund_by_upi(self, owner_user, cash_bill):
        assert (
            invoices.cancel_invoice(
                owner_user, cash_bill, reason="Wrong", refund_mode="UPI"
            ).refund_mode
            == "UPI"
        )

    def test_credit_bill_nothing_returned_and_no_longer_owed(self, owner_user, credit_bill, hotel):
        assert outstanding(hotel) == D("120.00")
        note = invoices.cancel_invoice(owner_user, credit_bill, reason="Duplicate bill")
        assert (note.refund_mode, note.refund_amount, note.invoice_was) == (
            "NONE",
            D("0.00"),
            "CREDIT",
        )
        assert outstanding(hotel) == 0

    def test_cancelling_a_paid_credit_bill_leaves_outstanding_alone(
        self, owner_user, cashier_user, credit_bill, hotel
    ):
        invoices.mark_paid(cashier_user, credit_bill, payment_mode="UPI")
        note = invoices.cancel_invoice(owner_user, credit_bill, reason="Returned")
        assert (note.refund_mode, outstanding(hotel)) == ("UPI", 0)

    def test_credit_bill_cannot_be_refunded(self, owner_user, credit_bill):
        with pytest.raises(DomainError) as exc:
            invoices.cancel_invoice(owner_user, credit_bill, reason="Duplicate", refund_mode="CASH")
        assert "refund_mode" in exc.value.details

    def test_refund_mode_must_be_cash_or_upi(self, owner_user, cash_bill):
        with pytest.raises(DomainError) as exc:
            invoices.cancel_invoice(owner_user, cash_bill, reason="Wrong", refund_mode="NONE")
        assert code_of(exc) == "REFUND_MODE_REQUIRED"

    def test_only_once(self, owner_user, cash_bill):
        invoices.cancel_invoice(owner_user, cash_bill, reason="Wrong")
        with pytest.raises(DomainError) as exc:
            invoices.cancel_invoice(owner_user, cash_bill, reason="Wrong again")
        assert code_of(exc) == "INVOICE_CANCELLED" and CreditNote.objects.count() == 1

    @pytest.mark.parametrize("role", ["cashier_user", "employee_user"])
    def test_owner_and_manager_only(self, request, cash_bill, role):
        with pytest.raises(PermissionDeniedError):
            invoices.cancel_invoice(request.getfixturevalue(role), cash_bill, reason="Wrong")

    def test_manager_can_cancel(self, manager_user, cash_bill):
        assert invoices.cancel_invoice(manager_user, cash_bill, reason="Wrong").pk

    def test_credit_note_numbers_run_on(self, owner_user, bill_factory, egg_puff):
        bills = [bill_factory([(egg_puff, 1)]) for _ in range(3)]
        numbers = [invoices.cancel_invoice(owner_user, b, reason="Wrong").number for b in bills]
        yy = numbers[0][2:4]
        assert numbers == [f"CN{yy}0000001", f"CN{yy}0000002", f"CN{yy}0000003"]

    def test_cancel_after_paid_then_undone(self, owner_user, cashier_user, credit_bill, hotel):
        invoices.mark_paid(cashier_user, credit_bill, payment_mode="CASH")
        invoices.undo_paid(cashier_user, credit_bill, reason="Marked by mistake")
        invoices.cancel_invoice(owner_user, credit_bill, reason="Duplicate")
        assert outstanding(hotel) == 0 and recompute_outstanding() == []


# ===========================================================================
# Who sees what
# ===========================================================================
class TestVisibility:
    def test_owner_and_manager_see_everything(
        self, owner_user, manager_user, bill_factory, egg_puff
    ):
        with freeze_time("2026-11-01 10:00:00+05:30"):
            old = bill_factory([(egg_puff, 1)])
        assert old in invoices.visible_invoices(owner_user)
        assert old in invoices.visible_invoices(manager_user)

    def test_cashier_sees_today_unpaid_and_payment_changed_today(
        self, cashier_user, owner_user, bill_factory, hotel, egg_puff
    ):
        with freeze_time("2026-11-01 10:00:00+05:30"):
            old_paid = bill_factory([(egg_puff, 1)])
            old_unpaid = bill_factory([(egg_puff, 1)], customer=hotel, payment_status="CREDIT")
            old_settled = bill_factory([(egg_puff, 2)], customer=hotel, payment_status="CREDIT")
            old_cancelled = bill_factory([(egg_puff, 3)], customer=hotel, payment_status="CREDIT")
        with freeze_time("2026-11-10 10:00:00+05:30"):
            invoices.cancel_invoice(owner_user, old_cancelled, reason="Duplicate")
        with freeze_time("2026-11-22 10:00:00+05:30"):
            today = bill_factory([(egg_puff, 1)])
            invoices.mark_paid(cashier_user, old_settled, payment_mode="CASH")  # changed today
            seen = set(invoices.visible_invoices(cashier_user))
        assert seen == {old_unpaid, old_settled, today}
        assert old_paid not in seen and old_cancelled not in seen

    def test_credit_notes_cashier_sees_today_only(
        self, owner_user, cashier_user, bill_factory, egg_puff
    ):
        with freeze_time("2026-11-01 10:00:00+05:30"):
            old = invoices.cancel_invoice(owner_user, bill_factory([(egg_puff, 1)]), reason="Wrong")
        new = invoices.cancel_invoice(owner_user, bill_factory([(egg_puff, 1)]), reason="Wrong")
        assert list(invoices.visible_credit_notes(cashier_user)) == [new]
        assert set(invoices.visible_credit_notes(owner_user)) == {old, new}


def test_due_date_is_the_next_day(bill_factory, hotel, egg_puff):
    with freeze_time("2026-12-31 20:00:00+05:30"):
        bill = bill_factory([(egg_puff, 1)], customer=hotel, payment_status="CREDIT")
    assert bill.due_date == bill.invoice_date + timedelta(days=1) == date(2027, 1, 1)


def test_undo_paid_on_a_cancelled_bill(owner_user, cashier_user, credit_bill):
    invoices.mark_paid(cashier_user, credit_bill, payment_mode="CASH")
    invoices.cancel_invoice(owner_user, credit_bill, reason="Returned")
    with pytest.raises(DomainError) as exc:
        invoices.undo_paid(cashier_user, credit_bill, reason="Marked by mistake")
    assert code_of(exc) == "INVOICE_CANCELLED"
