"""
Finalized bills after checkout (BACKEND_PLAN.md → BILLING B.8): who may see
which bills, mark paid (one or several), undo paid, and cancel with a credit note.

A bill itself never changes; only its payment fields and its "cancelled"
marker do, through these functions, each audited.
"""

from datetime import date

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from apps.accounts.services import require_permission
from apps.audit import actions
from apps.audit.services import log_event
from apps.core.errors import DomainError, bad_request, field_errors
from apps.parties.models import Customer

from ..models import (
    CreditNote,
    CreditNoteLine,
    Invoice,
    InvoiceStatus,
    PaymentMode,
    PaymentStatus,
    RefundMode,
    Series,
)
from .numbering import next_document_number

MARK_PAID = "payments.record"
UNDO_PAID = "payments.void"
CANCEL = "sales.cancel_invoice"
VIEW_HISTORY = "sales.view_history"
COUNTER_BILL = "sales.counter_bill"
REASON_MIN, REASON_MAX = 3, 200


def _conflict(code: str, message: str, **details) -> DomainError:
    """A 409 DomainError."""
    return DomainError(message, code=code, details=details)


def _clean_reason(reason: str, field_name: str = "reason") -> str:
    """A reason of 3-200 characters (400 otherwise)."""
    reason = (reason or "").strip()
    if not REASON_MIN <= len(reason) <= REASON_MAX:
        raise field_errors(
            {field_name: [f"Give a reason of {REASON_MIN}-{REASON_MAX} characters."]}
        )
    return reason


def _lock(invoice: Invoice) -> Invoice:
    """Re-read the bill with a row lock inside the current transaction."""
    return Invoice.objects.select_for_update().select_related("customer").get(pk=invoice.pk)


def _change_outstanding(customer_id: int, delta) -> None:
    """Add `delta` (may be negative) to the customer's cached outstanding balance."""
    Customer.objects.filter(pk=customer_id).update(
        outstanding_balance=F("outstanding_balance") + delta
    )


# ===========================================================================
# Who sees what
# ===========================================================================
def visible_invoices(actor):
    """Bills the actor may see (BILLING B.10).

    * sales.view_history (Owner, Manager): every bill.
    * otherwise (e.g. Cashier): today's bills, any unpaid (credit) bill of any
      date (to mark it paid), and any bill whose payment status changed today
      (so a wrong "paid" can be undone).
    """
    bills = Invoice.objects.select_related("customer", "finalized_by", "payment_updated_by")
    if actor.has_permission_code(VIEW_HISTORY):
        return bills
    today = timezone.localdate()
    return bills.filter(
        Q(invoice_date=today)
        | Q(status=InvoiceStatus.FINALIZED, payment_status=PaymentStatus.CREDIT)
        | Q(payment_updated_at__date=today)
    )


def visible_credit_notes(actor):
    """Credit notes the actor may see: all with sales.view_history, else today's."""
    notes = CreditNote.objects.select_related("invoice", "customer", "created_by")
    if actor.has_permission_code(VIEW_HISTORY):
        return notes
    return notes.filter(note_date=timezone.localdate())


# ===========================================================================
# Paid / credit
# ===========================================================================
def _check_paid_on(invoice: Invoice, paid_on: date | None) -> date:
    """The date the money came in: default today; not before the bill, not in
    the future (400 INVALID_PAID_DATE)."""
    today = timezone.localdate()
    paid_on = paid_on or today
    if paid_on < invoice.invoice_date or paid_on > today:
        raise bad_request(
            "INVALID_PAID_DATE",
            f"The paid date must be between the bill date ({invoice.invoice_date}) and today.",
            {"paid_on": [f"Between {invoice.invoice_date} and {today}."]},
        )
    return paid_on


def _mark_one_paid(actor, invoice: Invoice, payment_mode: str, paid_on: date | None) -> Invoice:
    """CREDIT → PAID for one locked bill (shared by single and bulk)."""
    if invoice.status == InvoiceStatus.CANCELLED:
        raise _conflict(
            "INVOICE_CANCELLED", f"{invoice.number} is cancelled.", number=invoice.number
        )
    if invoice.payment_status == PaymentStatus.PAID:
        raise _conflict("ALREADY_PAID", f"{invoice.number} is already paid.", number=invoice.number)
    paid_on = _check_paid_on(invoice, paid_on)
    invoice.payment_status = PaymentStatus.PAID
    invoice.payment_mode = payment_mode
    invoice.paid_on = paid_on
    invoice.payment_updated_by = actor
    invoice.payment_updated_at = timezone.now()
    invoice.save(
        update_fields=[
            "payment_status",
            "payment_mode",
            "paid_on",
            "payment_updated_by",
            "payment_updated_at",
            "updated_at",
        ]
    )
    _change_outstanding(invoice.customer_id, -invoice.grand_total)
    log_event(
        actions.INVOICE_PAYMENT_STATUS_CHANGED,
        actor=actor,
        target=invoice,
        changes={
            "payment_status": [PaymentStatus.CREDIT, PaymentStatus.PAID],
            "payment_mode": [None, payment_mode],
            "paid_on": [None, paid_on.isoformat()],
        },
        metadata={"number": invoice.number, "amount": str(invoice.grand_total)},
    )
    return invoice


def _check_mode(payment_mode) -> str:
    """CASH or UPI (400 PAYMENT_MODE_REQUIRED otherwise)."""
    if payment_mode not in PaymentMode.values:
        raise bad_request(
            "PAYMENT_MODE_REQUIRED",
            "Choose how the bill was paid: CASH or UPI (the full amount).",
            {"payment_mode": ["Use CASH or UPI."]},
        )
    return payment_mode


@transaction.atomic
def mark_paid(
    actor, invoice: Invoice, *, payment_mode: str, paid_on: date | None = None
) -> Invoice:
    """Mark a credit bill paid, in full, by CASH or UPI.

    Rules: needs `payments.record` (Owner, Manager, Cashier); not for cancelled
    bills (409 INVOICE_CANCELLED) or bills already paid (409 ALREADY_PAID);
    `paid_on` defaults to today, not before the bill date or in the future.
    The customer's outstanding goes down by the bill total.
    Audit: invoice.payment_status_changed.
    """
    require_permission(actor, MARK_PAID)
    return _mark_one_paid(actor, _lock(invoice), _check_mode(payment_mode), paid_on)


@transaction.atomic
def mark_paid_bulk(
    actor, invoice_ids: list[int], *, payment_mode: str, paid_on: date | None = None
) -> list[Invoice]:
    """Mark several credit bills of **one** customer paid at once (e.g. a
    hotel settles three days of bills). All or nothing.

    Rules: as `mark_paid` for every bill; the ids must exist and be distinct
    (400); all bills must belong to the same customer (400 MIXED_CUSTOMERS).
    Audit: one invoice.payment_status_changed per bill plus invoice.bulk_marked_paid.
    """
    require_permission(actor, MARK_PAID)
    mode = _check_mode(payment_mode)
    ids = list(invoice_ids or [])
    if not ids or len(ids) != len(set(ids)):
        raise field_errors({"invoice_ids": ["Send one or more different bill ids."]})
    bills = list(
        Invoice.objects.select_for_update().filter(pk__in=ids).order_by("invoice_date", "sequence")
    )
    missing = sorted(set(ids) - {b.pk for b in bills})
    if missing:
        raise field_errors({"invoice_ids": [f"Unknown bill ids: {missing}"]})
    customers = {b.customer_id for b in bills}
    if len(customers) > 1:
        raise bad_request(
            "MIXED_CUSTOMERS",
            "All the bills must belong to the same customer.",
            {"invoice_ids": ["Bills of different customers."]},
        )
    done = [_mark_one_paid(actor, bill, mode, paid_on) for bill in bills]
    log_event(
        actions.INVOICE_BULK_MARKED_PAID,
        actor=actor,
        target_repr=f"{len(done)} bill(s) of {bills[0].customer_name}",
        metadata={
            "numbers": [b.number for b in done],
            "total": str(sum(b.grand_total for b in done)),
            "payment_mode": mode,
        },
    )
    return done


@transaction.atomic
def undo_paid(actor, invoice: Invoice, *, reason: str) -> Invoice:
    """Set a paid bill back to credit (a correction, e.g. marked paid by mistake).

    Rules: needs `payments.void` (Owner, Manager, Cashier); a reason of 3-200
    characters (kept in the audit log); wholesale bills only, since walk-in bills
    are always paid (409 WALK_IN_MUST_PAY); not for cancelled bills or bills
    that aren't paid (409 NOT_PAID). The bill is due again from its original
    due date (or the day after the bill, if it was paid at the counter).
    The customer's outstanding goes up by the bill total.
    Audit: invoice.payment_status_changed (with the reason).
    """
    require_permission(actor, UNDO_PAID)
    reason = _clean_reason(reason)
    invoice = _lock(invoice)
    if invoice.status == InvoiceStatus.CANCELLED:
        raise _conflict(
            "INVOICE_CANCELLED", f"{invoice.number} is cancelled.", number=invoice.number
        )
    if invoice.customer.is_walk_in:
        raise _conflict("WALK_IN_MUST_PAY", "Walk-in bills are always paid.")
    if invoice.payment_status != PaymentStatus.PAID:
        raise _conflict("NOT_PAID", f"{invoice.number} isn't marked paid.", number=invoice.number)
    before = {"payment_mode": invoice.payment_mode, "paid_on": invoice.paid_on.isoformat()}
    invoice.payment_status = PaymentStatus.CREDIT
    invoice.payment_mode = None
    invoice.paid_on = None
    invoice.payment_updated_by = actor
    invoice.payment_updated_at = timezone.now()
    invoice.save(
        update_fields=[
            "payment_status",
            "payment_mode",
            "paid_on",
            "payment_updated_by",
            "payment_updated_at",
            "updated_at",
        ]
    )
    _change_outstanding(invoice.customer_id, invoice.grand_total)
    log_event(
        actions.INVOICE_PAYMENT_STATUS_CHANGED,
        actor=actor,
        target=invoice,
        changes={
            "payment_status": [PaymentStatus.PAID, PaymentStatus.CREDIT],
            "payment_mode": [before["payment_mode"], None],
            "paid_on": [before["paid_on"], None],
        },
        metadata={"number": invoice.number, "amount": str(invoice.grand_total), "reason": reason},
    )
    return invoice


# ===========================================================================
# Cancellation (credit note)
# ===========================================================================
@transaction.atomic
def cancel_invoice(
    actor, invoice: Invoice, *, reason: str, refund_mode: str | None = None
) -> CreditNote:
    """Cancel a whole bill with a credit note (CN260000001 ...). No partial returns.

    * Paid bill: the **full amount** is given back; `refund_mode` CASH or UPI
      (default: how the bill was paid). Outstanding doesn't change.
    * Credit bill: nothing is given back (refund NONE; sending CASH/UPI is an
      error) and the customer's outstanding goes down by the bill total.
    Rules: needs `sales.cancel_invoice` (Owner, Manager); reason 3-200
    characters; a bill can be cancelled only once (409 INVOICE_CANCELLED).
    The bill keeps its number and becomes CANCELLED; the credit note copies
    the customer details and every line.
    Audit: invoice.cancelled and credit_note.created.
    """
    require_permission(actor, CANCEL)
    reason = _clean_reason(reason)
    invoice = _lock(invoice)
    if invoice.status == InvoiceStatus.CANCELLED:
        raise _conflict(
            "INVOICE_CANCELLED", f"{invoice.number} is already cancelled.", number=invoice.number
        )

    if invoice.payment_status == PaymentStatus.PAID:
        mode = refund_mode or invoice.payment_mode
        if mode not in (RefundMode.CASH, RefundMode.UPI):
            raise bad_request(
                "REFUND_MODE_REQUIRED",
                "Say how the full amount was given back: CASH or UPI.",
                {"refund_mode": ["Use CASH or UPI."]},
            )
        refund_amount = invoice.grand_total
    else:
        if refund_mode not in (None, "", RefundMode.NONE):
            raise field_errors(
                {"refund_mode": ["A credit bill wasn't paid, so nothing is refunded."]}
            )
        mode, refund_amount = RefundMode.NONE, 0

    today = timezone.localdate()
    number = next_document_number(Series.CREDIT_NOTE, today)
    note = CreditNote.objects.create(
        number=number.number,
        fy_start_year=number.fy_start_year,
        sequence=number.sequence,
        note_date=today,
        invoice=invoice,
        customer=invoice.customer,
        customer_code=invoice.customer_code,
        customer_name=invoice.customer_name,
        customer_phone=invoice.customer_phone,
        customer_address=invoice.customer_address,
        amount=invoice.grand_total,
        reason=reason,
        invoice_was=invoice.payment_status,
        refund_mode=mode,
        refund_amount=refund_amount,
        created_by=actor,
    )
    for line in invoice.lines.all():
        CreditNoteLine.objects.create(
            credit_note=note,
            line_no=line.line_no,
            product=line.product,
            product_code=line.product_code,
            product_name=line.product_name,
            unit_code=line.unit_code,
            unit_symbol=line.unit_symbol,
            quantity=line.quantity,
            unit_price=line.unit_price,
            gross_amount=line.gross_amount,
            discount_amount=line.discount_amount,
            bill_discount_share=line.bill_discount_share,
            net_amount=line.net_amount,
            created_by=actor,
        )

    was = invoice.payment_status
    invoice.status = InvoiceStatus.CANCELLED
    invoice.save(update_fields=["status", "updated_at"])
    if was == PaymentStatus.CREDIT:
        _change_outstanding(invoice.customer_id, -invoice.grand_total)

    log_event(
        actions.INVOICE_CANCELLED,
        actor=actor,
        target=invoice,
        changes={"status": [InvoiceStatus.FINALIZED, InvoiceStatus.CANCELLED]},
        metadata={"number": invoice.number, "credit_note": note.number, "reason": reason},
    )
    log_event(
        actions.CREDIT_NOTE_CREATED,
        actor=actor,
        target=note,
        metadata={
            "invoice": invoice.number,
            "amount": str(note.amount),
            "invoice_was": was,
            "refund_mode": mode,
            "refund_amount": str(note.refund_amount),
        },
    )
    return note
