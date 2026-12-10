"""
Read-only report figures (BACKEND_PLAN.md → REPORTS, first part: the dashboard).

No models: everything is worked out from Feature 3's bills and credit notes.
Nothing here changes data or writes to the audit log. The view checks who may
ask (reports.today / reports.sales).

Definitions (shop-local dates):
  * sales       - FINALIZED bills with that bill date (cancelled bills left out);
  * received    - money actually taken: bills marked PAID with paid_on = that day,
                  whatever their bill date and even if cancelled later (the money
                  came in; the refund goes out separately);
  * collected   - the part of `received` for bills from earlier days (credit paid off);
  * refunds     - credit notes of that day, by refund mode;
  * drawer      - received − refunds, per mode: what should be in the cash drawer
                  and the UPI account from that day.
All amounts are Decimal with 2 decimals, never rounded to the rupee.
"""

from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.db.models.functions import ExtractHour
from django.utils import timezone

from apps.core.errors import bad_request
from apps.core.money import q2
from apps.sales.models import (
    Channel,
    CreditNote,
    Invoice,
    InvoiceStatus,
    PaymentMode,
    PaymentStatus,
    RefundMode,
)
from apps.sales.services.history import purchase_period

ZERO = q2(0)
MAX_DAYS = 366
DEFAULT_DAYS = 7


def _money(value) -> Decimal:
    """An aggregate's result as money (None → 0.00)."""
    return q2(value or 0)


def today_summary(day: date | None = None) -> dict:
    """The dashboard's figures for one day (default: today, shop time).

    Returns date; sales_total, bills; counter and wholesale {total, bills};
    paid {cash, upi} (that day's sales now paid, by mode); credit_given {total,
    bills} (that day's sales still on credit); received, collected, refunds and
    drawer (see the module notes; collected and refunds also give counts);
    by_hour: sales per hour, every hour from the first sale to the last sale
    (or to the current hour, for today).
    """
    day = day or timezone.localdate()
    sold = Invoice.objects.filter(invoice_date=day, status=InvoiceStatus.FINALIZED)
    paid = Q(payment_status=PaymentStatus.PAID)
    sales = sold.aggregate(
        total=Sum("grand_total"),
        bills=Count("id"),
        counter=Sum("grand_total", filter=Q(channel=Channel.RETAIL)),
        counter_bills=Count("id", filter=Q(channel=Channel.RETAIL)),
        wholesale=Sum("grand_total", filter=Q(channel=Channel.WHOLESALE)),
        wholesale_bills=Count("id", filter=Q(channel=Channel.WHOLESALE)),
        cash=Sum("grand_total", filter=paid & Q(payment_mode=PaymentMode.CASH)),
        upi=Sum("grand_total", filter=paid & Q(payment_mode=PaymentMode.UPI)),
        credit=Sum("grand_total", filter=Q(payment_status=PaymentStatus.CREDIT)),
        credit_bills=Count("id", filter=Q(payment_status=PaymentStatus.CREDIT)),
    )

    earlier = Q(invoice_date__lt=day)
    money_in = Invoice.objects.filter(payment_status=PaymentStatus.PAID, paid_on=day).aggregate(
        cash=Sum("grand_total", filter=Q(payment_mode=PaymentMode.CASH)),
        upi=Sum("grand_total", filter=Q(payment_mode=PaymentMode.UPI)),
        collected_cash=Sum("grand_total", filter=earlier & Q(payment_mode=PaymentMode.CASH)),
        collected_upi=Sum("grand_total", filter=earlier & Q(payment_mode=PaymentMode.UPI)),
        collected_bills=Count("id", filter=earlier),
    )
    money_out = CreditNote.objects.filter(note_date=day).aggregate(
        cash=Sum("refund_amount", filter=Q(refund_mode=RefundMode.CASH)),
        upi=Sum("refund_amount", filter=Q(refund_mode=RefundMode.UPI)),
        notes=Count("id"),
    )

    received = {"cash": _money(money_in["cash"]), "upi": _money(money_in["upi"])}
    collected = {
        "cash": _money(money_in["collected_cash"]),
        "upi": _money(money_in["collected_upi"]),
    }
    refunds = {"cash": _money(money_out["cash"]), "upi": _money(money_out["upi"])}
    return {
        "date": day,
        "sales_total": _money(sales["total"]),
        "bills": sales["bills"],
        "counter": {"total": _money(sales["counter"]), "bills": sales["counter_bills"]},
        "wholesale": {"total": _money(sales["wholesale"]), "bills": sales["wholesale_bills"]},
        "paid": {"cash": _money(sales["cash"]), "upi": _money(sales["upi"])},
        "credit_given": {"total": _money(sales["credit"]), "bills": sales["credit_bills"]},
        "received": {**received, "total": received["cash"] + received["upi"]},
        "collected": {
            **collected,
            "total": collected["cash"] + collected["upi"],
            "bills": money_in["collected_bills"],
        },
        "refunds": {
            **refunds,
            "total": refunds["cash"] + refunds["upi"],
            "cancelled_bills": money_out["notes"],
        },
        "drawer": {
            "cash": received["cash"] - refunds["cash"],
            "upi": received["upi"] - refunds["upi"],
        },
        "by_hour": _sales_by_hour(sold, day),
    }


def _sales_by_hour(sold, day: date) -> list[dict]:
    """Sales per shop-local hour (by when the bill was made), with no gaps."""
    rows = {
        r["hour"]: r
        for r in sold.annotate(
            hour=ExtractHour("created_at", tzinfo=timezone.get_current_timezone())
        )
        .values("hour")
        .annotate(total=Sum("grand_total"), bills=Count("id"))
        .order_by()
    }
    if not rows:
        return []
    first, last = min(rows), max(rows)
    now = timezone.localtime()
    if day == now.date():
        last = max(last, now.hour)
    return [
        {
            "hour": hour,
            "total": _money(rows[hour]["total"]) if hour in rows else ZERO,
            "bills": rows[hour]["bills"] if hour in rows else 0,
        }
        for hour in range(first, last + 1)
    ]


def sales_by_day(date_from=None, date_to=None) -> dict:
    """Sales per day (finalized bills), every day in the range, empty days as 0.

    Both dates optional: the default is the last 7 days up to today; only
    `date_to` → the 7 days ending then; only `date_from` → up to today.
    At most 366 days. Errors: 400 INVALID_DATE_RANGE (unreadable, from after
    to, more than 366 days).
    Returns {date_from, date_to, total, bills, days: [{date, total, bills}]}.
    """
    date_from, date_to = purchase_period(date_from, date_to)
    date_to = date_to or timezone.localdate()
    date_from = date_from or date_to - timedelta(days=DEFAULT_DAYS - 1)
    if date_from > date_to:
        raise bad_request(
            "INVALID_DATE_RANGE",
            "date_from is after date_to.",
            {"date_from": [f"Must be on or before {date_to.isoformat()}."]},
        )
    span = (date_to - date_from).days + 1
    if span > MAX_DAYS:
        raise bad_request(
            "INVALID_DATE_RANGE",
            f"Choose at most {MAX_DAYS} days.",
            {"date_from": [f"The range is {span} days."]},
        )
    rows = {
        r["invoice_date"]: r
        for r in Invoice.objects.filter(
            status=InvoiceStatus.FINALIZED, invoice_date__range=(date_from, date_to)
        )
        .values("invoice_date")
        .annotate(total=Sum("grand_total"), bills=Count("id"))
        .order_by()
    }
    days = []
    for offset in range(span):
        day = date_from + timedelta(days=offset)
        row = rows.get(day)
        days.append(
            {
                "date": day,
                "total": _money(row["total"]) if row else ZERO,
                "bills": row["bills"] if row else 0,
            }
        )
    return {
        "date_from": date_from,
        "date_to": date_to,
        "total": sum((d["total"] for d in days), ZERO),
        "bills": sum(d["bills"] for d in days),
        "days": days,
    }
