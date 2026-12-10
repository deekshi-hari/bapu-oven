"""apps/reports/services.py: the dashboard's figures (BACKEND_PLAN.md → REPORTS)."""

from datetime import date
from decimal import Decimal as D

import pytest
from freezegun import freeze_time

from apps.core.errors import DomainError
from apps.reports import services
from apps.sales.models import Invoice
from apps.sales.services import invoices
from tests.apps.sales.conftest import make_bill

pytestmark = pytest.mark.django_db


@pytest.fixture
def busy_day(owner_user, cashier_user, hotel, egg_puff, tea_cake):
    """21 Nov: Hotel Sagar ₹120.00 on credit.
    22 Nov: counter cash ₹154.92 (09:15), counter UPI ₹60.00 (09:40), Hotel Sagar
    ₹60.00 on credit (10:05), yesterday's ₹120.00 paid in cash (11:30), a ₹15.00
    cash bill (11:45) cancelled with a cash refund (12:10)."""
    with freeze_time("2026-11-21 10:00:00+05:30"):
        yesterday = make_bill(cashier_user, [(egg_puff, 10)], hotel, payment_status="CREDIT")
    with freeze_time("2026-11-22 09:15:00+05:30"):
        make_bill(cashier_user, [(egg_puff, 2), (tea_cake, "0.347")])
    with freeze_time("2026-11-22 09:40:00+05:30"):
        make_bill(cashier_user, [(egg_puff, 4)], payment_mode="UPI")
    with freeze_time("2026-11-22 10:05:00+05:30"):
        make_bill(cashier_user, [(egg_puff, 5)], hotel, payment_status="CREDIT")
    with freeze_time("2026-11-22 11:30:00+05:30"):
        invoices.mark_paid(cashier_user, yesterday, payment_mode="CASH")
    with freeze_time("2026-11-22 11:45:00+05:30"):
        wrong = make_bill(cashier_user, [(egg_puff, 1)])
    with freeze_time("2026-11-22 12:10:00+05:30"):
        invoices.cancel_invoice(owner_user, Invoice.objects.get(pk=wrong.pk), reason="Wrong item")


class TestTodaySummary:
    @freeze_time("2026-11-22 12:30:00+05:30")
    def test_a_busy_day(self, busy_day):
        t = services.today_summary()
        assert t["date"] == date(2026, 11, 22)
        # Sales: the cancelled ₹15.00 bill is left out.
        assert (t["sales_total"], t["bills"]) == (D("274.92"), 3)
        assert t["counter"] == {"total": D("214.92"), "bills": 2}
        assert t["wholesale"] == {"total": D("60.00"), "bills": 1}
        assert t["paid"] == {"cash": D("154.92"), "upi": D("60.00")}
        assert t["credit_given"] == {"total": D("60.00"), "bills": 1}
        # Money: everything taken today, including yesterday's bill and the cancelled one…
        assert t["received"] == {"cash": D("289.92"), "upi": D("60.00"), "total": D("349.92")}
        assert t["collected"] == {
            "cash": D("120.00"),
            "upi": D("0.00"),
            "total": D("120.00"),
            "bills": 1,
        }
        # …minus what was given back.
        assert t["refunds"] == {
            "cash": D("15.00"),
            "upi": D("0.00"),
            "total": D("15.00"),
            "cancelled_bills": 1,
        }
        assert t["drawer"] == {"cash": D("274.92"), "upi": D("60.00")}

    @freeze_time("2026-11-22 12:30:00+05:30")
    def test_sales_by_hour_has_no_gaps_and_runs_to_now(self, busy_day):
        hours = services.today_summary()["by_hour"]
        assert [(h["hour"], h["total"], h["bills"]) for h in hours] == [
            (9, D("214.92"), 2),
            (10, D("60.00"), 1),
            (11, D("0.00"), 0),  # only the cancelled bill
            (12, D("0.00"), 0),  # the current hour
        ]

    def test_another_day(self, busy_day):
        t = services.today_summary(date(2026, 11, 21))
        # The bill was paid off on the 22nd, so it now counts as paid, not on credit.
        assert (t["sales_total"], t["credit_given"]["total"]) == (D("120.00"), D("0.00"))
        assert t["paid"]["cash"] == D("120.00")
        assert t["received"]["total"] == D("0.00")
        assert [h["hour"] for h in t["by_hour"]] == [10]  # not today: no run to "now"

    @freeze_time("2026-11-23 08:00:00+05:30")
    def test_a_day_without_bills(self, busy_day):
        t = services.today_summary()
        assert (t["sales_total"], t["bills"], t["by_hour"]) == (D("0.00"), 0, [])
        assert t["drawer"] == {"cash": D("0.00"), "upi": D("0.00")}

    @freeze_time("2026-11-22 12:30:00+05:30")
    def test_undo_paid_takes_the_money_back_out(self, busy_day, cashier_user):
        collected = Invoice.objects.get(invoice_date=date(2026, 11, 21))
        invoices.undo_paid(cashier_user, collected, reason="Marked by mistake")
        t = services.today_summary()
        assert t["collected"]["total"] == D("0.00")
        assert t["drawer"]["cash"] == D("154.92")


class TestSalesByDay:
    @freeze_time("2026-11-22 18:00:00+05:30")
    def test_default_is_the_last_7_days_with_empty_days(self, busy_day):
        r = services.sales_by_day()
        assert (r["date_from"], r["date_to"]) == (date(2026, 11, 16), date(2026, 11, 22))
        assert [(d["date"].day, d["total"], d["bills"]) for d in r["days"]] == [
            (16, D("0.00"), 0),
            (17, D("0.00"), 0),
            (18, D("0.00"), 0),
            (19, D("0.00"), 0),
            (20, D("0.00"), 0),
            (21, D("120.00"), 1),
            (22, D("274.92"), 3),
        ]
        assert (r["total"], r["bills"]) == (D("394.92"), 4)

    def test_a_chosen_range(self, busy_day):
        r = services.sales_by_day("2026-11-21", "2026-11-21")
        assert [d["total"] for d in r["days"]] == [D("120.00")]
        r = services.sales_by_day(None, "2026-11-21")
        assert (r["date_from"], len(r["days"])) == (date(2026, 11, 15), 7)

    @pytest.mark.parametrize(
        "args",
        [
            ("2026-11-22", "2026-11-01"),
            ("2025-01-01", "2026-11-22"),  # more than 366 days
            ("22/11/2026", None),
            ("2099-01-01", None),  # after today
        ],
    )
    def test_bad_ranges(self, args):
        with pytest.raises(DomainError) as exc:
            services.sales_by_day(*args)
        assert exc.value.code == "INVALID_DATE_RANGE"
