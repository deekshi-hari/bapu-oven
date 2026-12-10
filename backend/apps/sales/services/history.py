"""
A wholesale customer's account and purchase history
(BACKEND_PLAN.md → CUSTOMER ACCOUNT A.3, A.5).

Read only: nothing changes and nothing is audited. Who may call it is checked
by the view (`customers.view` and `sales.view_history`: Owner and Manager).

What counts as a purchase (A.3):
  * the customer's FINALIZED bills, paid or on credit, by bill date;
  * CANCELLED bills are left out of quantities and amounts (their credit note
    undid them) but still listed, marked, in the day-by-day history;
  * quantities are added per product in the product's own unit (pieces or kg);
    fixed-weight packs are separate products, so they always have their own
    row and are never added into the weighed product's kg;
  * amounts are the lines' net amounts (after line discounts and the share of
    the bill discount): exactly what the customer paid, 2 decimals, never rounded;
  * outstanding money is always as of today, whatever the date filter.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Count, Max, Min, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date

from apps.catalog.models import Product
from apps.core.errors import bad_request, field_errors
from apps.core.money import q2
from apps.parties.models import Customer
from apps.parties.services import WalkInCustomer, credit_status

from ..models import Invoice, InvoiceLine, InvoiceStatus, PaymentStatus
from .outstanding import credit_figures_for, unpaid_invoices

ZERO = q2(0)
QTY_STEP = Decimal("0.001")
# ?ordering= for the items list: name → how to sort the rows.
ITEM_ORDERINGS = {
    "-amount": lambda row: (-row["amount"], row["name"].lower()),
    "-quantity": lambda row: (-row["quantity"], row["name"].lower()),
    "name": lambda row: (row["name"].lower(), row["code"]),
    "-last_bought": lambda row: (-row["last_bought"].toordinal(), row["name"].lower()),
}
DEFAULT_ITEM_ORDERING = "-amount"


# ===========================================================================
# Checks and building blocks
# ===========================================================================
def _ensure_account(customer: Customer) -> None:
    """409 WALK_IN_CUSTOMER: the walk-in customer is anonymous and has no account."""
    if customer.is_walk_in:
        raise WalkInCustomer(
            "The walk-in customer is anonymous, so it has no account or purchase history."
        )


def _as_date(value, name: str) -> date | None:
    """A date from a date or "YYYY-MM-DD" text; None/"" → None; unreadable → 400."""
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        parsed = parse_date(str(value).strip())
    except ValueError:
        parsed = None
    if parsed is None:
        raise bad_request(
            "INVALID_DATE_RANGE",
            f"{name} must be a date like 2026-04-01.",
            {name: ["Enter a date as YYYY-MM-DD."]},
        )
    return parsed


def purchase_period(date_from=None, date_to=None, *, on=None) -> tuple[date | None, date | None]:
    """The date filter as (date_from, date_to); None = not limited on that side.

    Both are optional and inclusive (dates or "YYYY-MM-DD"). `on` picks a
    single day (the `?date=` filter) and can't be combined with the other two.
    Errors: 400 INVALID_DATE_RANGE (unreadable date, date_from after date_to,
    `date` together with date_from/date_to).
    """
    day = _as_date(on, "date")
    date_from, date_to = _as_date(date_from, "date_from"), _as_date(date_to, "date_to")
    if day is not None:
        if date_from is not None or date_to is not None:
            raise bad_request(
                "INVALID_DATE_RANGE",
                "Use either date (one day) or date_from/date_to, not both.",
                {"date": ["Leave out date_from and date_to when using date."]},
            )
        return day, day
    if date_from is not None and date_to is not None and date_from > date_to:
        raise bad_request(
            "INVALID_DATE_RANGE",
            "date_from is after date_to.",
            {"date_from": [f"Must be on or before {date_to.isoformat()}."]},
        )
    return date_from, date_to


def customer_bills(customer: Customer, date_from=None, date_to=None):
    """All the customer's bills (finalized and cancelled) with a bill date in
    the period (both ends inclusive, None = open)."""
    bills = Invoice.objects.filter(customer=customer)
    if date_from is not None:
        bills = bills.filter(invoice_date__gte=date_from)
    if date_to is not None:
        bills = bills.filter(invoice_date__lte=date_to)
    return bills


def _purchase_lines(customer: Customer, date_from=None, date_to=None):
    """Lines of the customer's FINALIZED bills in the period (what was bought)."""
    lines = InvoiceLine.objects.filter(
        invoice__customer=customer, invoice__status=InvoiceStatus.FINALIZED
    )
    if date_from is not None:
        lines = lines.filter(invoice__invoice_date__gte=date_from)
    if date_to is not None:
        lines = lines.filter(invoice__invoice_date__lte=date_to)
    return lines


def _qty(value) -> Decimal:
    """A quantity with 3 decimals (exact: bill quantities have at most 3)."""
    return Decimal(value or 0).quantize(QTY_STEP, rounding=ROUND_HALF_UP)


def _products(ids) -> dict[int, Product]:
    """The products (with their unit) by id, for current names and codes."""
    return Product.objects.select_related("unit").in_bulk(set(ids))


def _product_row(product: Product) -> dict:
    """The product part of an item row: its id and *current* code, name and unit
    (a renamed product stays one row under its new name)."""
    return {
        "product_id": product.pk,
        "code": product.code,
        "name": product.name,
        "unit": {"code": product.unit.code, "symbol": product.unit.symbol},
    }


# ===========================================================================
# Outstanding (as of today) and period totals
# ===========================================================================
def account_outstanding(customer: Customer, as_of: date | None = None) -> dict:
    """What the customer owes now, **not** limited by any date filter.

    outstanding, overdue, overdue_bills: Feature 3's `credit_figures_for` (the
    figures the credit warnings use); unpaid_bills and oldest_due_date: from the
    unpaid bills; credit_status: Feature 2's status word (OK, OVERDUE, ...).
    """
    as_of = as_of or timezone.localdate()
    # The cached balance is re-read so a customer object loaded earlier can't be stale.
    customer.refresh_from_db(fields=["outstanding_balance"])
    figures = credit_figures_for(customer, as_of)
    unpaid = unpaid_invoices(customer).aggregate(bills=Count("id"), oldest=Min("due_date"))
    return {
        "as_of": as_of,
        "outstanding": figures.outstanding,
        "overdue": figures.overdue,
        "unpaid_bills": unpaid["bills"],
        "overdue_bills": figures.overdue_bills,
        "oldest_due_date": unpaid["oldest"],
        "credit_status": credit_status(customer, figures)["status"],
    }


def period_totals(customer: Customer, date_from=None, date_to=None) -> tuple[dict, dict]:
    """(period, totals) for the customer's bills in the period.

    period: date_from, date_to (None = not limited), first_purchase and
    last_purchase (dates of the first and last finalized bill in the period).
    totals: bills (finalized), amount (their grand totals), paid_amount and
    unpaid_amount (the part of `amount` paid / still on credit), cancelled_bills.
    """
    finalized = Q(status=InvoiceStatus.FINALIZED)
    figures = customer_bills(customer, date_from, date_to).aggregate(
        bills=Count("id", filter=finalized),
        amount=Sum("grand_total", filter=finalized),
        paid=Sum("grand_total", filter=finalized & Q(payment_status=PaymentStatus.PAID)),
        unpaid=Sum("grand_total", filter=finalized & Q(payment_status=PaymentStatus.CREDIT)),
        cancelled=Count("id", filter=Q(status=InvoiceStatus.CANCELLED)),
        first=Min("invoice_date", filter=finalized),
        last=Max("invoice_date", filter=finalized),
    )
    period = {
        "date_from": date_from,
        "date_to": date_to,
        "first_purchase": figures["first"],
        "last_purchase": figures["last"],
    }
    totals = {
        "bills": figures["bills"],
        "amount": q2(figures["amount"] or 0),
        "paid_amount": q2(figures["paid"] or 0),
        "unpaid_amount": q2(figures["unpaid"] or 0),
        "cancelled_bills": figures["cancelled"],
    }
    return period, totals


# ===========================================================================
# Items bought
# ===========================================================================
def items_purchased(
    customer: Customer, date_from=None, date_to=None, ordering: str = DEFAULT_ITEM_ORDERING
) -> list[dict]:
    """One row per product the customer bought in the period (finalized bills only).

    Each row: product_id, code, name (current), unit {code, symbol}, quantity
    (total, in the product's unit; packs are their own products so they never
    mix with kg), bills (how many bills had it), amount (Σ net amounts),
    average_price (amount ÷ quantity, to the paisa), first_bought, last_bought.
    `ordering`: -amount (default), -quantity, name, -last_bought; anything else
    → 400 VALIDATION_ERROR on `ordering`.
    """
    ordering = ordering or DEFAULT_ITEM_ORDERING
    if ordering not in ITEM_ORDERINGS:
        raise field_errors({"ordering": [f"Use one of: {', '.join(ITEM_ORDERINGS)}."]})
    grouped = (
        _purchase_lines(customer, date_from, date_to)
        .values("product_id")
        .annotate(
            quantity=Sum("quantity"),
            bills=Count("invoice_id", distinct=True),
            amount=Sum("net_amount"),
            first=Min("invoice__invoice_date"),
            last=Max("invoice__invoice_date"),
        )
        .order_by()
    )
    grouped = list(grouped)
    products = _products(g["product_id"] for g in grouped)
    rows = []
    for g in grouped:
        quantity, amount = _qty(g["quantity"]), q2(g["amount"] or 0)
        rows.append(
            {
                **_product_row(products[g["product_id"]]),
                "quantity": quantity,
                "bills": g["bills"],
                "amount": amount,
                "average_price": q2(amount / quantity) if quantity else ZERO,
                "first_bought": g["first"],
                "last_bought": g["last"],
            }
        )
    return sorted(rows, key=ITEM_ORDERINGS[ordering])


# ===========================================================================
# The account (GET customers/{id}/account/)
# ===========================================================================
def customer_account(
    customer: Customer, date_from=None, date_to=None, ordering: str = DEFAULT_ITEM_ORDERING
) -> dict:
    """Everything the account screen shows for one wholesale customer.

    Returns {customer, outstanding (as of today, never date-filtered), period,
    totals (for the period), items (items_purchased)}.
    Errors: 409 WALK_IN_CUSTOMER; 400 INVALID_DATE_RANGE (purchase_period);
    400 VALIDATION_ERROR for an unknown `ordering`.
    """
    _ensure_account(customer)
    date_from, date_to = purchase_period(date_from, date_to)
    period, totals = period_totals(customer, date_from, date_to)
    return {
        "customer": customer,
        "outstanding": account_outstanding(customer),
        "period": period,
        "totals": totals,
        "items": items_purchased(customer, date_from, date_to, ordering),
    }


# ===========================================================================
# Day by day (GET customers/{id}/purchases/)
# ===========================================================================
def purchase_days(customer: Customer, date_from=None, date_to=None):
    """The dates on which the customer has bills in the period, newest first
    (a queryset of dates, so the view can page through it). Days with only a
    cancelled bill are included: the day list shows cancelled bills, marked.
    Errors: 409 WALK_IN_CUSTOMER.
    """
    _ensure_account(customer)
    return (
        customer_bills(customer, date_from, date_to)
        .order_by("-invoice_date")
        .values_list("invoice_date", flat=True)
        .distinct()
    )


def purchase_history(customer: Customer, date_from=None, date_to=None, *, on=None) -> dict:
    """The day-by-day endpoint's frame: {period, totals, days}.

    `days` is `purchase_days` (the view pages through it and calls
    `day_details` for one page); period and totals cover the whole filtered
    period, not just one page. `on` = a single day (?date=).
    Errors: 409 WALK_IN_CUSTOMER; 400 INVALID_DATE_RANGE.
    """
    _ensure_account(customer)
    date_from, date_to = purchase_period(date_from, date_to, on=on)
    period, totals = period_totals(customer, date_from, date_to)
    return {"period": period, "totals": totals, "days": purchase_days(customer, date_from, date_to)}


def _bill_row(bill: Invoice) -> dict:
    """One bill in the day list (cancelled bills carry their credit note number)."""
    note = getattr(bill, "credit_note", None)
    return {
        "id": bill.pk,
        "number": bill.number,
        "time": timezone.localtime(bill.created_at).time().replace(microsecond=0),
        "grand_total": bill.grand_total,
        "payment_status": bill.payment_status,
        "payment_mode": bill.payment_mode,
        "status": bill.status,
        "credit_note": note.number if note is not None else None,
    }


def day_details(customer: Customer, dates) -> list[dict]:
    """For each date in `dates` (kept in the given order): its bills and the
    items bought that day.

    Each day: date; bills_count, amount, paid_amount, unpaid_amount and
    cancelled_bills (totals leave cancelled bills out); bills (all of that day's
    bills, oldest first: id, number, time, grand_total, payment_status,
    payment_mode, status FINALIZED/CANCELLED, credit_note number or null);
    items (per product, by name: product_id, code, name, unit, quantity,
    amount; cancelled bills left out).
    Errors: 409 WALK_IN_CUSTOMER.
    """
    _ensure_account(customer)
    dates = list(dates)
    if not dates:
        return []
    days = {
        d: {
            "date": d,
            "bills_count": 0,
            "amount": ZERO,
            "paid_amount": ZERO,
            "unpaid_amount": ZERO,
            "cancelled_bills": 0,
            "bills": [],
            "items": [],
        }
        for d in dates
    }
    bills = (
        Invoice.objects.filter(customer=customer, invoice_date__in=dates)
        .select_related("credit_note")
        .order_by("invoice_date", "created_at", "sequence")
    )
    for bill in bills:
        day = days[bill.invoice_date]
        day["bills"].append(_bill_row(bill))
        if bill.status == InvoiceStatus.CANCELLED:
            day["cancelled_bills"] += 1
            continue
        day["bills_count"] += 1
        day["amount"] += bill.grand_total
        paid = bill.payment_status == PaymentStatus.PAID
        day["paid_amount" if paid else "unpaid_amount"] += bill.grand_total

    grouped = list(
        InvoiceLine.objects.filter(
            invoice__customer=customer,
            invoice__status=InvoiceStatus.FINALIZED,
            invoice__invoice_date__in=dates,
        )
        .values("invoice__invoice_date", "product_id")
        .annotate(quantity=Sum("quantity"), amount=Sum("net_amount"))
        .order_by()
    )
    products = _products(g["product_id"] for g in grouped)
    for g in grouped:
        days[g["invoice__invoice_date"]]["items"].append(
            {
                **_product_row(products[g["product_id"]]),
                "quantity": _qty(g["quantity"]),
                "amount": q2(g["amount"] or 0),
            }
        )
    for day in days.values():
        day["items"].sort(key=lambda row: (row["name"].lower(), row["code"]))
    return [days[d] for d in dates]
