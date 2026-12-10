"""
Customer outstanding balances and overdue bills (BACKEND_PLAN.md → BILLING B.6).

  outstanding = Σ grand_total of the customer's FINALIZED bills that are still CREDIT
  overdue     = the same, limited to bills whose due date has passed

`Customer.outstanding_balance` caches the outstanding amount; it is changed in
the same transaction as every checkout, mark paid, undo paid and cancellation.
`recompute_outstanding` proves (and can repair) the cache.
"""

from datetime import date

from django.db import transaction
from django.db.models import Count, Min, Q, Sum
from django.utils import timezone

from apps.audit import actions
from apps.audit.services import log_event
from apps.core.money import q2
from apps.parties.models import Customer

from ..models import Invoice, InvoiceStatus, PaymentStatus

ZERO = q2(0)


def unpaid_invoices(customer=None):
    """Finalized bills still on credit (optionally for one customer)."""
    bills = Invoice.objects.filter(
        status=InvoiceStatus.FINALIZED, payment_status=PaymentStatus.CREDIT
    )
    return bills.filter(customer=customer) if customer is not None else bills


def credit_figures_for(customer, as_of: date | None = None):
    """The figures Feature 2's credit status and credit warnings use.

    outstanding: the cached `outstanding_balance` (kept in step with the bills);
    overdue, oldest_overdue_date, overdue_bills: from the unpaid bills whose
    due date is before `as_of` (default today).
    Called by `parties.services.get_credit_figures`.
    """
    from apps.parties.services import CreditFigures

    as_of = as_of or timezone.localdate()
    overdue = (
        unpaid_invoices(customer)
        .filter(due_date__lt=as_of)
        .aggregate(total=Sum("grand_total"), oldest=Min("due_date"), bills=Count("id"))
    )
    return CreditFigures(
        outstanding=q2(customer.outstanding_balance),
        overdue=q2(overdue["total"] or 0),
        oldest_overdue_date=overdue["oldest"],
        overdue_bills=overdue["bills"],
    )


def outstanding_summary(as_of: date | None = None) -> dict:
    """Everyone who owes money, biggest first: per customer the outstanding and
    overdue amounts, unpaid and overdue bill counts and the oldest due date;
    plus totals. Worked out from the bills themselves."""
    as_of = as_of or timezone.localdate()
    rows = (
        unpaid_invoices()
        .values("customer_id", "customer__code", "customer__name", "customer__phone")
        .annotate(
            outstanding=Sum("grand_total"),
            unpaid_bills=Count("id"),
            overdue=Sum("grand_total", filter=Q(due_date__lt=as_of)),
            overdue_bills=Count("id", filter=Q(due_date__lt=as_of)),
            oldest_due_date=Min("due_date"),
        )
        .order_by("-outstanding", "customer__name")
    )
    customers = [
        {
            "customer_id": r["customer_id"],
            "code": r["customer__code"],
            "name": r["customer__name"],
            "phone": r["customer__phone"],
            "outstanding": q2(r["outstanding"]),
            "unpaid_bills": r["unpaid_bills"],
            "overdue": q2(r["overdue"] or 0),
            "overdue_bills": r["overdue_bills"],
            "oldest_due_date": r["oldest_due_date"],
        }
        for r in rows
    ]
    return {
        "as_of": as_of,
        "total_outstanding": sum((c["outstanding"] for c in customers), ZERO),
        "total_overdue": sum((c["overdue"] for c in customers), ZERO),
        "customers": customers,
    }


def customer_outstanding(customer, as_of: date | None = None) -> dict:
    """One customer's unpaid bills, oldest first, with totals: the screen used
    when the customer comes to pay."""
    as_of = as_of or timezone.localdate()
    bills = list(unpaid_invoices(customer).order_by("invoice_date", "sequence"))
    overdue = [b for b in bills if b.due_date and b.due_date < as_of]
    return {
        "as_of": as_of,
        "customer": customer,
        "outstanding": sum((b.grand_total for b in bills), ZERO),
        "overdue": sum((b.grand_total for b in overdue), ZERO),
        "unpaid_bills": len(bills),
        "overdue_bills": len(overdue),
        "invoices": bills,
    }


@transaction.atomic
def recompute_outstanding(*, customer=None, fix: bool = False, actor=None) -> list[dict]:
    """Compare every customer's cached outstanding balance with their unpaid
    bills. Returns the differences ([{customer, code, cached, actual}]);
    with fix=True also corrects them.
    Audit (only when something is fixed): customer.outstanding_recomputed.
    """
    customers = Customer.objects.filter(is_walk_in=False)
    if customer is not None:
        customers = customers.filter(pk=customer.pk)
    actual = dict(
        unpaid_invoices()
        .values("customer_id")
        .annotate(total=Sum("grand_total"))
        .values_list("customer_id", "total")
    )
    differences = []
    for c in customers.select_for_update().order_by("code"):
        real = q2(actual.get(c.pk) or 0)
        if q2(c.outstanding_balance) != real:
            differences.append(
                {"customer": c, "code": c.code, "cached": q2(c.outstanding_balance), "actual": real}
            )
            if fix:
                Customer.objects.filter(pk=c.pk).update(outstanding_balance=real)
                log_event(
                    actions.CUSTOMER_OUTSTANDING_RECOMPUTED,
                    actor=actor,
                    target=c,
                    changes={"outstanding_balance": [str(c.outstanding_balance), str(real)]},
                )
    return differences
