"""
Gap-free document numbers (BACKEND_PLAN.md → BILLING B.5).

Format: prefix + 2-digit financial year + 7-digit number, e.g.
  CB260000001  counter bill (walk-in),   FY 2026-27, number 1
  WS260000001  wholesale bill,           FY 2026-27, number 1
  CN260000001  credit note,              FY 2026-27, number 1
The 2 digits are the year the financial year *starts* in (FY runs
FY_START_MONTH … the month before, i.e. 1 April 2026 – 31 March 2027 = "26").
Every series restarts at 0000001 at the start of each financial year.
"""

from dataclasses import dataclass
from datetime import date

from django.conf import settings
from django.db import transaction
from django.db.models import BooleanField, Case, CharField, F, Q, Value, When
from django.utils.dateparse import parse_date

from apps.core.errors import DomainError, bad_request, field_errors

from ..models import CreditNote, DocumentSequence, Invoice, InvoiceStatus, Series

MAX_SEQUENCE = 9_999_999  # 7 digits


@dataclass(frozen=True)
class DocumentNumber:
    """A number taken from a sequence: its financial year, position and text."""

    series: str
    fy_start_year: int
    sequence: int
    number: str


def financial_year(on_date: date) -> int:
    """The year the financial year containing `on_date` starts in.

    With FY_START_MONTH = 4: 2026-04-01 → 2026, 2027-03-31 → 2026, 2027-04-01 → 2027.
    """
    return on_date.year if on_date.month >= settings.FY_START_MONTH else on_date.year - 1


def format_number(series: str, fy_start_year: int, sequence: int) -> str:
    """CB + 26 + 0000001 → "CB260000001" (prefixes from DOCUMENT_PREFIXES)."""
    prefix = settings.DOCUMENT_PREFIXES[series]
    return f"{prefix}{fy_start_year % 100:02d}{sequence:07d}"


def next_document_number(series: str, on_date: date) -> DocumentNumber:
    """Take the next number in `series` for the financial year of `on_date`.

    Must be called inside the transaction that saves the document: the
    sequence row is locked (select_for_update; SQLite serialises writers with
    IMMEDIATE transactions), so two bills can never get the same number, and
    if the transaction fails the number is given back (no gaps).
    Raises 409 SEQUENCE_EXHAUSTED after 9,999,999 documents in one year.
    """
    if series not in Series.values:
        raise ValueError(f"Unknown series {series!r}")
    fy = financial_year(on_date)
    with transaction.atomic():
        row, _ = DocumentSequence.objects.select_for_update().get_or_create(
            series=series, fy_start_year=fy
        )
        if row.last_number >= MAX_SEQUENCE:
            raise DomainError(
                f"No numbers left in {series} for this financial year.",
                code="SEQUENCE_EXHAUSTED",
                details={"series": series, "fy_start_year": fy},
            )
        row.last_number = F("last_number") + 1
        row.save(update_fields=["last_number"])
        row.refresh_from_db(fields=["last_number"])
    return DocumentNumber(series, fy, row.last_number, format_number(series, fy, row.last_number))


def sequence_overview(on_date: date) -> list[dict]:
    """For each series: the current financial year, last number used and the
    next number (read only; nothing is taken)."""
    fy = financial_year(on_date)
    used = dict(
        DocumentSequence.objects.filter(fy_start_year=fy).values_list("series", "last_number")
    )
    overview = []
    for series in Series.values:
        last = used.get(series, 0)
        overview.append(
            {
                "series": series,
                "prefix": settings.DOCUMENT_PREFIXES[series],
                "fy_start_year": fy,
                "financial_year": f"{fy}-{(fy + 1) % 100:02d}",
                "last_number": format_number(series, fy, last) if last else None,
                "next_number": format_number(series, fy, last + 1),
                "used": last,
            }
        )
    return overview


# ===========================================================================
# The register of numbers used (bills and credit notes together)
# ===========================================================================
# ?ordering= for the register → the columns of the combined list to sort by.
REGISTER_ORDERINGS = {
    "-created_at": ["-doc_created", "-doc_seq"],
    "created_at": ["doc_created", "doc_seq"],
    "number": ["doc_series", "doc_fy", "doc_seq"],
    "-number": ["-doc_series", "-doc_fy", "-doc_seq"],
}
DEFAULT_REGISTER_ORDERING = "-created_at"


def _register_date(value, name: str) -> date | None:
    """A "YYYY-MM-DD" filter value; empty → None; unreadable → 400 INVALID_DATE_RANGE."""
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


def register_filters(series=None, date_from=None, date_to=None) -> dict:
    """Check the register's filters: series (COUNTER_BILL / WHOLESALE_BILL /
    CREDIT_NOTE, or empty for all) and the dates (400 if unreadable or reversed)."""
    if series not in (None, "") and series not in Series.values:
        raise field_errors({"series": ["Use COUNTER_BILL, WHOLESALE_BILL or CREDIT_NOTE."]})
    start = _register_date(date_from, "date_from")
    end = _register_date(date_to, "date_to")
    if start and end and start > end:
        raise bad_request(
            "INVALID_DATE_RANGE",
            "date_from must be on or before date_to.",
            {"date_from": ["On or before date_to."]},
        )
    return {"series": series or None, "date_from": start, "date_to": end}


def _bills(series, date_from, date_to):
    """Finalized and cancelled bills (CB, WS) in the filter."""
    bills = Invoice.objects.all()
    if series:
        bills = bills.filter(series=series)
    if date_from:
        bills = bills.filter(invoice_date__gte=date_from)
    if date_to:
        bills = bills.filter(invoice_date__lte=date_to)
    return bills


def _credit_notes(date_from, date_to):
    """Credit notes (CN) in the date filter."""
    notes = CreditNote.objects.all()
    if date_from:
        notes = notes.filter(note_date__gte=date_from)
    if date_to:
        notes = notes.filter(note_date__lte=date_to)
    return notes


# The columns of the combined list, in the same order on both sides of the UNION.
REGISTER_COLUMNS = [
    "doc_series",
    "doc_number",
    "doc_fy",
    "doc_seq",
    "doc_date",
    "doc_created",
    "doc_customer",
    "doc_amount",
    "doc_cancelled",
    "doc_invoice",
    "doc_credit_note",
    "doc_related",
]


def document_register(
    *, series=None, date_from=None, date_to=None, search: str = "", ordering: str = ""
):
    """Every number used, bills and credit notes in one list (read only):
    one row per document with its series, number, date and time, customer,
    amount, whether the bill was cancelled, and the linked document (a bill's
    credit note, or a credit note's bill). `search` matches part of the number
    or the customer's name. Returns a queryset of dicts (REGISTER_COLUMNS).
    """
    f = register_filters(series, date_from, date_to)
    text = (search or "").strip()
    parts = []
    if f["series"] != Series.CREDIT_NOTE:
        bills = _bills(f["series"], f["date_from"], f["date_to"])
        if text:
            bills = bills.filter(Q(number__icontains=text) | Q(customer_name__icontains=text))
        parts.append(
            bills.annotate(
                doc_series=F("series"),
                doc_number=F("number"),
                doc_fy=F("fy_start_year"),
                doc_seq=F("sequence"),
                doc_date=F("invoice_date"),
                doc_created=F("created_at"),
                doc_customer=F("customer_name"),
                doc_amount=F("grand_total"),
                doc_cancelled=Case(
                    When(status=InvoiceStatus.CANCELLED, then=Value(True)),
                    default=Value(False),
                    output_field=BooleanField(),
                ),
                doc_invoice=F("id"),
                doc_credit_note=F("credit_note__id"),
                doc_related=F("credit_note__number"),
            )
            .order_by()  # no ORDER BY inside a UNION (the model's default ordering)
            .values(*REGISTER_COLUMNS)
        )
    if f["series"] in (None, Series.CREDIT_NOTE):
        notes = _credit_notes(f["date_from"], f["date_to"])
        if text:
            notes = notes.filter(Q(number__icontains=text) | Q(customer_name__icontains=text))
        parts.append(
            notes.annotate(
                doc_series=Value(Series.CREDIT_NOTE, output_field=CharField()),
                doc_number=F("number"),
                doc_fy=F("fy_start_year"),
                doc_seq=F("sequence"),
                doc_date=F("note_date"),
                doc_created=F("created_at"),
                doc_customer=F("customer_name"),
                doc_amount=F("amount"),
                doc_cancelled=Value(False, output_field=BooleanField()),
                doc_invoice=F("invoice_id"),
                doc_credit_note=F("id"),
                doc_related=F("invoice__number"),
            )
            .order_by()
            .values(*REGISTER_COLUMNS)
        )
    rows = parts[0].union(*parts[1:], all=True) if len(parts) > 1 else parts[0]
    order = REGISTER_ORDERINGS.get(ordering or DEFAULT_REGISTER_ORDERING)
    if order is None:
        raise field_errors({"ordering": [f"Use one of: {', '.join(REGISTER_ORDERINGS)}."]})
    return rows.order_by(*order)


def register_summary(*, series=None, date_from=None, date_to=None) -> list[dict]:
    """Per series in the filter (all three when no series is given): how many
    numbers were used on those dates, and the first and last of them
    (by financial year, then number). Search is not applied: this checks the numbering."""
    f = register_filters(series, date_from, date_to)
    chosen = [f["series"]] if f["series"] else list(Series.values)
    summary = []
    for code in chosen:
        docs = (
            _credit_notes(f["date_from"], f["date_to"])
            if code == Series.CREDIT_NOTE
            else _bills(code, f["date_from"], f["date_to"])
        )
        first = docs.order_by("fy_start_year", "sequence").values_list("number", flat=True).first()
        last = docs.order_by("-fy_start_year", "-sequence").values_list("number", flat=True).first()
        summary.append(
            {
                "series": code,
                "prefix": settings.DOCUMENT_PREFIXES[code],
                "documents": docs.count(),
                "first_number": first,
                "last_number": last,
            }
        )
    return summary
