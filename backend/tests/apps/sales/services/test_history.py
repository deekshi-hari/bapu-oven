"""apps/sales/services/history.py: a wholesale customer's account, items bought
and day-by-day purchases (BACKEND_PLAN.md → CUSTOMER ACCOUNT A.3, A.5, A.8).

The shared scenario (Hotel Sagar, wholesale prices, April 2026):
  1 Apr 10:00  WS …1  2 Egg Puff + 0.347 kg Tea Cake          ₹135.04  CREDIT (due 2 Apr)
  1 Apr 16:00  WS …2  3 Egg Puff                              ₹36.00   PAID cash
  3 Apr 09:00  WS …3  1.5 kg Tea Cake + 2 Plum Cake 500 g
                      + 0.25 kg Plum Cake                      ₹1025.00 PAID UPI
  5 Apr 11:00  WS …4  5 Egg Puff                              ₹60.00   CREDIT, then cancelled
  1 Apr        WS …  100 Egg Puff for the tea stall (another customer: never counted)
"Today" is 6 Apr.
"""

from datetime import date, time
from decimal import Decimal as D

import pytest
from freezegun import freeze_time

from apps.catalog import services as catalog_services
from apps.core.errors import DomainError
from apps.sales.models import Invoice
from apps.sales.services import checkout, history, invoices, outstanding
from tests.apps.sales.conftest import make_bill, make_cart

pytestmark = pytest.mark.django_db

TODAY = "2026-04-06 12:00:00+05:30"


def code_of(excinfo):
    return excinfo.value.code


@pytest.fixture
def april(owner_user, cashier_user, hotel, tea_stall, egg_puff, tea_cake, plum_cake, plum_500):
    """The scenario above; returns the four Hotel Sagar bills."""
    with freeze_time("2026-04-01 10:00:00+05:30"):
        a = make_bill(
            cashier_user, [(egg_puff, 2), (tea_cake, "0.347")], hotel, payment_status="CREDIT"
        )
    with freeze_time("2026-04-01 16:00:00+05:30"):
        b = make_bill(cashier_user, [(egg_puff, 3)], hotel)
        make_bill(cashier_user, [(egg_puff, 100)], tea_stall)
    with freeze_time("2026-04-03 09:00:00+05:30"):
        c = make_bill(
            cashier_user,
            [(tea_cake, "1.5"), (plum_500, 2), (plum_cake, "0.25")],
            hotel,
            payment_mode="UPI",
        )
    with freeze_time("2026-04-05 11:00:00+05:30"):
        d = make_bill(cashier_user, [(egg_puff, 5)], hotel, payment_status="CREDIT")
        invoices.cancel_invoice(owner_user, d, reason="Ordered twice")
    return [Invoice.objects.get(pk=bill.pk) for bill in (a, b, c, d)]


def rows_by_name(items):
    return {row["name"]: row for row in items}


# ===========================================================================
# purchase_period
# ===========================================================================
class TestPurchasePeriod:
    def test_open_ended_and_text_dates(self):
        assert history.purchase_period() == (None, None)
        assert history.purchase_period("2026-04-01", None) == (date(2026, 4, 1), None)
        assert history.purchase_period("", date(2026, 4, 30)) == (None, date(2026, 4, 30))
        assert history.purchase_period("2026-04-01", "2026-04-01") == (date(2026, 4, 1),) * 2

    def test_one_day(self):
        assert history.purchase_period(on="2026-04-03") == (date(2026, 4, 3),) * 2

    @pytest.mark.parametrize(
        "args,kwargs,field",
        [
            (("2026-04-30", "2026-04-01"), {}, "date_from"),
            (("01-04-2026", None), {}, "date_from"),
            ((None, "2026-02-30"), {}, "date_to"),
            ((), {"on": "yesterday"}, "date"),
            (("2026-04-01", None), {"on": "2026-04-03"}, "date"),
        ],
    )
    def test_bad_dates(self, args, kwargs, field):
        with pytest.raises(DomainError) as exc:
            history.purchase_period(*args, **kwargs)
        assert code_of(exc) == "INVALID_DATE_RANGE" and field in exc.value.details
        assert exc.value.status_code == 400


# ===========================================================================
# Items bought
# ===========================================================================
class TestItemsPurchased:
    def test_quantities_add_up_per_product_and_packs_have_their_own_row(self, april, hotel):
        rows = rows_by_name(history.items_purchased(hotel))
        assert set(rows) == {"Egg Puff", "Tea Cake", "Plum Cake", "Plum Cake 500 g"}
        egg, tea, plum, pack = (rows[n] for n in ("Egg Puff", "Tea Cake", "Plum Cake",
                                                   "Plum Cake 500 g"))  # fmt: skip
        # 2 + 3 pcs (the cancelled 5 are left out); 0.347 + 1.5 kg.
        assert (egg["quantity"], egg["bills"], egg["amount"]) == (D("5.000"), 2, D("60.00"))
        assert (tea["quantity"], tea["bills"], tea["amount"]) == (D("1.847"), 2, D("591.04"))
        assert egg["unit"] == {"code": "PCS", "symbol": "pcs"}
        assert tea["unit"] == {"code": "KG", "symbol": "kg"}
        # Packs are counted as packs, never added into Plum Cake's kg.
        assert (pack["quantity"], pack["unit"]["code"], pack["amount"]) == (
            D("2.000"),
            "PCS",
            D("440.00"),
        )
        assert (plum["quantity"], plum["unit"]["code"], plum["amount"]) == (
            D("0.250"),
            "KG",
            D("105.00"),
        )

    def test_average_price_and_dates(self, april, hotel, tea_cake):
        tea = rows_by_name(history.items_purchased(hotel))["Tea Cake"]
        assert tea["average_price"] == D("320.00")  # 591.04 / 1.847
        assert (tea["first_bought"], tea["last_bought"]) == (date(2026, 4, 1), date(2026, 4, 3))
        assert (tea["product_id"], tea["code"]) == (tea_cake.pk, tea_cake.code)

    def test_items_add_up_exactly_to_the_bill_totals(self, april, hotel):
        items = history.items_purchased(hotel)
        _, totals = history.period_totals(hotel)
        assert sum(row["amount"] for row in items) == totals["amount"] == D("1196.04")

    def test_amounts_are_net_of_line_and_bill_discounts(
        self, manager_user, hotel, egg_puff, tea_cake
    ):
        cart = make_cart(
            manager_user,
            [(egg_puff, 7, "PERCENT", D("10")), (tea_cake, "0.333")],
            hotel,
            bill_discount_type="AMOUNT",
            bill_discount_value=D("10.00"),
        )
        bill, _ = checkout.checkout(manager_user, cart, payment_status="PAID", payment_mode="CASH")
        lines = {line.product_id: line.net_amount for line in bill.lines.all()}
        rows = history.items_purchased(hotel)
        assert {row["product_id"]: row["amount"] for row in rows} == lines
        # 84.00 − 8.40 line discount, 106.56, then ₹10 off the bill: what was really paid.
        assert sum(row["amount"] for row in rows) == bill.grand_total == D("172.16")
        assert sum(lines.values()) < bill.subtotal_gross

    def test_ordering(self, april, hotel):
        def names(ordering):
            return [row["name"] for row in history.items_purchased(hotel, ordering=ordering)]

        assert names("-amount") == ["Tea Cake", "Plum Cake 500 g", "Plum Cake", "Egg Puff"]
        assert names("-quantity") == ["Egg Puff", "Plum Cake 500 g", "Tea Cake", "Plum Cake"]
        assert names("name") == ["Egg Puff", "Plum Cake", "Plum Cake 500 g", "Tea Cake"]
        assert names("-last_bought")[-1] == "Egg Puff"  # last bought 1 Apr; others 3 Apr
        with pytest.raises(DomainError) as exc:
            history.items_purchased(hotel, ordering="price")
        assert code_of(exc) == "VALIDATION_ERROR" and "ordering" in exc.value.details

    def test_a_renamed_product_stays_one_row_with_its_new_name(
        self, april, owner_user, hotel, egg_puff, cashier_user
    ):
        catalog_services.update_product(owner_user, egg_puff, name="Egg Puff (large)")
        with freeze_time("2026-04-05 12:00:00+05:30"):
            make_bill(cashier_user, [(egg_puff, 1)], hotel)
        rows = [r for r in history.items_purchased(hotel) if r["product_id"] == egg_puff.pk]
        assert len(rows) == 1 and (rows[0]["name"], rows[0]["quantity"]) == (
            "Egg Puff (large)",
            D("6.000"),
        )

    def test_date_filter(self, april, hotel):
        rows = rows_by_name(history.items_purchased(hotel, date(2026, 4, 3), date(2026, 4, 30)))
        assert set(rows) == {"Tea Cake", "Plum Cake", "Plum Cake 500 g"}
        assert rows["Tea Cake"]["quantity"] == D("1.500")
        one_day = history.items_purchased(hotel, date(2026, 4, 1), date(2026, 4, 1))
        assert {r["name"]: r["quantity"] for r in one_day} == {
            "Egg Puff": D("5.000"),
            "Tea Cake": D("0.347"),
        }
        assert history.items_purchased(hotel, None, date(2026, 3, 31)) == []

    def test_nothing_bought(self, hotel):
        assert history.items_purchased(hotel) == []


# ===========================================================================
# The account
# ===========================================================================
class TestCustomerAccount:
    @freeze_time(TODAY)
    def test_everything_till_now(self, april, hotel):
        account = history.customer_account(hotel)
        assert account["customer"] == hotel
        assert account["outstanding"] == {
            "as_of": date(2026, 4, 6),
            "outstanding": D("135.04"),
            "overdue": D("135.04"),
            "unpaid_bills": 1,
            "overdue_bills": 1,
            "oldest_due_date": date(2026, 4, 2),
            "credit_status": "OVERDUE",
        }
        assert account["period"] == {
            "date_from": None,
            "date_to": None,
            "first_purchase": date(2026, 4, 1),
            "last_purchase": date(2026, 4, 3),
        }
        assert account["totals"] == {
            "bills": 3,
            "amount": D("1196.04"),
            "paid_amount": D("1061.00"),
            "unpaid_amount": D("135.04"),
            "cancelled_bills": 1,
        }
        assert [row["name"] for row in account["items"]][0] == "Tea Cake"

    @freeze_time(TODAY)
    def test_outstanding_is_never_filtered_by_the_dates(self, april, hotel):
        account = history.customer_account(hotel, "2026-04-03", "2026-04-06")
        # The 1 Apr credit bill is outside the period but still owed.
        assert account["outstanding"]["outstanding"] == D("135.04")
        assert account["totals"] == {
            "bills": 1,
            "amount": D("1025.00"),
            "paid_amount": D("1025.00"),
            "unpaid_amount": D("0.00"),
            "cancelled_bills": 1,
        }
        assert account["period"]["date_from"] == date(2026, 4, 3)

    def test_a_period_without_bills(self, april, hotel):
        account = history.customer_account(hotel, "2025-01-01", "2025-12-31")
        assert account["items"] == [] and account["totals"]["bills"] == 0
        assert account["totals"]["amount"] == D("0.00")
        assert account["period"]["first_purchase"] is None

    def test_walk_in_has_no_account(self, walk_in):
        with pytest.raises(DomainError) as exc:
            history.customer_account(walk_in)
        assert code_of(exc) == "WALK_IN_CUSTOMER" and exc.value.status_code == 409

    def test_bad_dates(self, hotel):
        with pytest.raises(DomainError) as exc:
            history.customer_account(hotel, "2026-04-30", "2026-04-01")
        assert code_of(exc) == "INVALID_DATE_RANGE"

    def test_outstanding_matches_billing_after_every_step(
        self, owner_user, cashier_user, hotel, egg_puff
    ):
        def same_as_billing():
            figures = history.account_outstanding(hotel)
            billing = outstanding.customer_outstanding(hotel)
            assert (figures["outstanding"], figures["overdue"]) == (
                billing["outstanding"],
                billing["overdue"],
            )
            assert (figures["unpaid_bills"], figures["overdue_bills"]) == (
                billing["unpaid_bills"],
                billing["overdue_bills"],
            )
            return figures["outstanding"]

        with freeze_time("2026-04-01 10:00:00+05:30"):
            first = make_bill(cashier_user, [(egg_puff, 10)], hotel, payment_status="CREDIT")
            assert same_as_billing() == D("120.00")
        with freeze_time(TODAY):
            second = make_bill(cashier_user, [(egg_puff, 1)], hotel, payment_status="CREDIT")
            assert same_as_billing() == D("132.00")
            assert history.account_outstanding(hotel)["overdue"] == D("120.00")
            invoices.mark_paid(cashier_user, first, payment_mode="CASH")
            assert same_as_billing() == D("12.00")
            invoices.undo_paid(cashier_user, Invoice.objects.get(pk=first.pk), reason="Mistake")
            assert same_as_billing() == D("132.00")
            invoices.cancel_invoice(owner_user, second, reason="Wrong customer")
            assert same_as_billing() == D("120.00")
            assert history.account_outstanding(hotel)["credit_status"] == "OVERDUE"


# ===========================================================================
# Day by day
# ===========================================================================
class TestPurchaseDays:
    def test_newest_first_only_days_with_bills(self, april, hotel):
        assert list(history.purchase_days(hotel)) == [
            date(2026, 4, 5),  # only a cancelled bill: still shown
            date(2026, 4, 3),
            date(2026, 4, 1),
        ]
        assert list(history.purchase_days(hotel, date(2026, 4, 2), date(2026, 4, 4))) == [
            date(2026, 4, 3)
        ]

    def test_two_bills_on_one_day_are_grouped(self, april, hotel):
        a, b, _, _ = april
        (day,) = history.day_details(hotel, [date(2026, 4, 1)])
        assert (day["bills_count"], day["amount"], day["paid_amount"], day["unpaid_amount"]) == (
            2,
            D("171.04"),
            D("36.00"),
            D("135.04"),
        )
        assert [bill["number"] for bill in day["bills"]] == [a.number, b.number]
        assert day["bills"][0] == {
            "id": a.pk,
            "number": a.number,
            "time": time(10, 0),
            "grand_total": D("135.04"),
            "payment_status": "CREDIT",
            "payment_mode": None,
            "status": "FINALIZED",
            "credit_note": None,
        }
        assert day["bills"][1]["payment_mode"] == "CASH"
        assert [(i["name"], i["quantity"], i["amount"]) for i in day["items"]] == [
            ("Egg Puff", D("5.000"), D("60.00")),
            ("Tea Cake", D("0.347"), D("111.04")),
        ]

    def test_cancelled_bills_are_shown_marked_but_not_counted(self, april, hotel):
        cancelled = april[3]
        (day,) = history.day_details(hotel, [date(2026, 4, 5)])
        assert (day["bills_count"], day["amount"], day["cancelled_bills"], day["items"]) == (
            0,
            D("0.00"),
            1,
            [],
        )
        (bill,) = day["bills"]
        assert (bill["status"], bill["credit_note"]) == ("CANCELLED", cancelled.credit_note.number)

    def test_days_keep_the_order_asked_for(self, april, hotel):
        days = history.day_details(hotel, [date(2026, 4, 3), date(2026, 4, 1)])
        assert [d["date"] for d in days] == [date(2026, 4, 3), date(2026, 4, 1)]
        assert [i["name"] for i in days[0]["items"]] == ["Plum Cake", "Plum Cake 500 g", "Tea Cake"]
        assert history.day_details(hotel, []) == []

    def test_another_customers_bills_never_show(self, april, tea_stall, hotel):
        (day,) = history.day_details(hotel, [date(2026, 4, 1)])
        assert all(bill["grand_total"] != D("1200.00") for bill in day["bills"])
        (stall_day,) = history.day_details(tea_stall, [date(2026, 4, 1)])
        assert stall_day["items"][0]["quantity"] == D("100.000")

    def test_purchase_history_frame(self, april, hotel):
        frame = history.purchase_history(hotel, on="2026-04-01")
        assert list(frame["days"]) == [date(2026, 4, 1)]
        assert frame["period"]["date_from"] == frame["period"]["date_to"] == date(2026, 4, 1)
        assert frame["totals"]["amount"] == D("171.04")

    @pytest.mark.parametrize(
        "call",
        [
            lambda c: history.purchase_days(c),
            lambda c: history.day_details(c, [date(2026, 4, 1)]),
            lambda c: history.purchase_history(c),
        ],
    )
    def test_walk_in_has_no_history(self, walk_in, call):
        with pytest.raises(DomainError) as exc:
            call(walk_in)
        assert code_of(exc) == "WALK_IN_CUSTOMER"
