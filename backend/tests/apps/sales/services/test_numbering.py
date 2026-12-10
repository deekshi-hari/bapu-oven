"""apps/sales/services/numbering.py: CB / WS / CN numbers, gap-free, per financial year."""

from datetime import date
from decimal import Decimal as D

import pytest
from django.db import transaction
from freezegun import freeze_time

from apps.core.errors import DomainError
from apps.sales.models import DocumentSequence, Series
from apps.sales.services import numbering

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "day,fy",
    [
        (date(2026, 4, 1), 2026),
        (date(2026, 11, 22), 2026),
        (date(2027, 1, 15), 2026),
        (date(2027, 3, 31), 2026),
        (date(2027, 4, 1), 2027),
    ],
)
def test_financial_year_starts_in_april(day, fy):
    assert numbering.financial_year(day) == fy


@pytest.mark.parametrize(
    "series,fy,seq,number",
    [
        (Series.COUNTER_BILL, 2026, 1, "CB260000001"),
        (Series.WHOLESALE_BILL, 2026, 1, "WS260000001"),
        (Series.CREDIT_NOTE, 2026, 42, "CN260000042"),
        (Series.COUNTER_BILL, 2027, 9_999_999, "CB279999999"),
    ],
)
def test_format(series, fy, seq, number):
    assert numbering.format_number(series, fy, seq) == number
    assert len(number) == 11


def test_each_series_counts_separately():
    day = date(2026, 11, 22)
    taken = [
        numbering.next_document_number(s, day).number
        for s in (
            Series.COUNTER_BILL,
            Series.COUNTER_BILL,
            Series.WHOLESALE_BILL,
            Series.CREDIT_NOTE,
        )
    ]
    assert taken == ["CB260000001", "CB260000002", "WS260000001", "CN260000001"]


def test_restarts_every_financial_year():
    numbering.next_document_number(Series.COUNTER_BILL, date(2027, 3, 31))
    numbering.next_document_number(Series.COUNTER_BILL, date(2027, 3, 31))
    first_april = numbering.next_document_number(Series.COUNTER_BILL, date(2027, 4, 1))
    assert (first_april.number, first_april.fy_start_year, first_april.sequence) == (
        "CB270000001",
        2027,
        1,
    )


def test_a_rolled_back_number_is_given_back():
    day = date(2026, 11, 22)
    numbering.next_document_number(Series.COUNTER_BILL, day)
    with pytest.raises(RuntimeError), transaction.atomic():
        numbering.next_document_number(Series.COUNTER_BILL, day)
        raise RuntimeError("the bill failed to save")
    assert numbering.next_document_number(Series.COUNTER_BILL, day).number == "CB260000002"


def test_sequence_exhausted():
    DocumentSequence.objects.create(
        series=Series.CREDIT_NOTE, fy_start_year=2026, last_number=numbering.MAX_SEQUENCE
    )
    with pytest.raises(DomainError) as exc:
        numbering.next_document_number(Series.CREDIT_NOTE, date(2026, 5, 1))
    assert exc.value.code == "SEQUENCE_EXHAUSTED"


def test_unknown_series():
    with pytest.raises(ValueError):
        numbering.next_document_number("RECEIPT", date(2026, 5, 1))


def test_overview_takes_no_numbers():
    day = date(2026, 11, 22)
    numbering.next_document_number(Series.WHOLESALE_BILL, day)
    overview = {row["prefix"]: row for row in numbering.sequence_overview(day)}
    assert (
        overview["WS"]["last_number"] == "WS260000001"
        and overview["WS"]["next_number"] == "WS260000002"
    )
    assert overview["CB"]["last_number"] is None and overview["CB"]["next_number"] == "CB260000001"
    assert overview["CN"]["financial_year"] == "2026-27"
    assert numbering.sequence_overview(day) == list(overview.values())  # nothing was taken


# ===========================================================================
# The register of numbers used (bills and credit notes together)
# ===========================================================================
class TestDocumentRegister:
    @pytest.fixture
    def documents(self, owner_user, cashier_user, hotel, egg_puff):
        """1 Nov: CB 1 (cash); 2 Nov: WS 1 (credit) and CB 2, then CB 2 cancelled → CN 1."""
        from apps.sales.services import invoices
        from tests.apps.sales.conftest import make_bill

        with freeze_time("2026-11-01 10:00:00+05:30"):
            cb1 = make_bill(cashier_user, [(egg_puff, 1)])
        with freeze_time("2026-11-02 09:00:00+05:30"):
            ws1 = make_bill(cashier_user, [(egg_puff, 10)], customer=hotel, payment_status="CREDIT")
        with freeze_time("2026-11-02 11:00:00+05:30"):
            cb2 = make_bill(cashier_user, [(egg_puff, 2)])
        with freeze_time("2026-11-02 11:05:00+05:30"):
            note = invoices.cancel_invoice(owner_user, cb2, reason="Billed twice")
        return cb1, ws1, cb2, note

    def test_lists_bills_and_credit_notes_newest_first(self, documents):
        cb1, ws1, cb2, note = documents
        rows = list(numbering.document_register())
        assert [r["doc_number"] for r in rows] == [note.number, cb2.number, ws1.number, cb1.number]
        by_number = {r["doc_number"]: r for r in rows}
        assert by_number[cb2.number]["doc_cancelled"] is True
        assert by_number[cb2.number]["doc_related"] == note.number
        assert by_number[note.number]["doc_series"] == "CREDIT_NOTE"
        assert by_number[note.number]["doc_invoice"] == cb2.pk
        assert by_number[note.number]["doc_related"] == cb2.number
        assert by_number[note.number]["doc_amount"] == D("30.00")

    def test_filters_by_series_and_dates(self, documents):
        cb1, ws1, cb2, note = documents
        counter = numbering.document_register(series="COUNTER_BILL", ordering="number")
        assert [r["doc_number"] for r in counter] == [cb1.number, cb2.number]
        day2 = numbering.document_register(date_from="2026-11-02", date_to="2026-11-02")
        assert {r["doc_number"] for r in day2} == {ws1.number, cb2.number, note.number}
        notes = numbering.document_register(series="CREDIT_NOTE")
        assert [r["doc_number"] for r in notes] == [note.number]
        found = numbering.document_register(search="hotel")
        assert [r["doc_number"] for r in found] == [ws1.number]

    def test_summary_counts_and_first_last(self, documents):
        cb1, ws1, cb2, note = documents
        summary = {s["prefix"]: s for s in numbering.register_summary()}
        assert summary["CB"] == {
            "series": "COUNTER_BILL",
            "prefix": "CB",
            "documents": 2,
            "first_number": cb1.number,
            "last_number": cb2.number,
        }
        assert summary["CN"]["documents"] == 1 and summary["WS"]["last_number"] == ws1.number
        day1 = numbering.register_summary(series="WHOLESALE_BILL", date_to="2026-11-01")
        assert day1 == [
            {
                "series": "WHOLESALE_BILL",
                "prefix": "WS",
                "documents": 0,
                "first_number": None,
                "last_number": None,
            }
        ]

    @pytest.mark.parametrize(
        ("kwargs", "code"),
        [
            ({"series": "XX"}, "VALIDATION_ERROR"),
            ({"date_from": "1 Nov"}, "INVALID_DATE_RANGE"),
            ({"date_from": "2026-11-05", "date_to": "2026-11-01"}, "INVALID_DATE_RANGE"),
            ({"ordering": "customer"}, "VALIDATION_ERROR"),
        ],
    )
    def test_bad_filters(self, kwargs, code):
        with pytest.raises(DomainError) as exc:
            numbering.document_register(**kwargs)
        assert exc.value.code == code
