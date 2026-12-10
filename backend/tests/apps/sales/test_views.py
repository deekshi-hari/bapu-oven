"""apps/sales/views.py: every billing endpoint over HTTP, end to end."""

from decimal import Decimal as D

import pytest
from django.utils import timezone
from freezegun import freeze_time

from apps.parties.models import Customer
from apps.sales.models import Cart, Invoice
from tests.apps.sales.conftest import make_bill

pytestmark = pytest.mark.django_db
BASE = "/api/v1/sales"


@pytest.fixture
def cashier(client_as, cashier_user):
    return client_as(cashier_user)


@pytest.fixture
def owner(client_as, owner_user):
    return client_as(owner_user)


def err(res):
    return res.data["error"]["code"]


def new_cart(client, **body):
    res = client.post(f"{BASE}/carts/", body, format="json")
    assert res.status_code == 201, res.data
    return res.data["id"]


# ===========================================================================
# Carts (10)
# ===========================================================================
class TestCarts:
    def test_counter_sale_end_to_end(self, cashier, egg_puff, tea_cake):
        cart_id = new_cart(cashier)
        res = cashier.post(
            f"{BASE}/carts/{cart_id}/items/",
            {"product": egg_puff.pk, "quantity": "2"},
            format="json",
        )
        assert res.status_code == 201 and res.data["totals"]["grand_total"] == "30.00"
        res = cashier.post(
            f"{BASE}/carts/{cart_id}/items/",
            {"product": tea_cake.pk, "quantity": "0.347"},
            format="json",
        )
        assert res.data["channel"] == "RETAIL"
        assert [
            (i["product_name"], i["unit"]["symbol"], i["gross_amount"]) for i in res.data["items"]
        ] == [("Egg Puff", "pcs", "30.00"), ("Tea Cake", "kg", "124.92")]
        assert res.data["totals"]["grand_total"] == "154.92"

        res = cashier.post(
            f"{BASE}/carts/{cart_id}/checkout/",
            {"payment_status": "PAID", "payment_mode": "CASH", "amount_tendered": "200.00"},
            format="json",
        )
        assert res.status_code == 201
        assert res.data["number"].startswith("CB") and len(res.data["number"]) == 11
        assert (res.data["grand_total"], res.data["change_returned"]) == ("154.92", "45.08")
        assert len(res.data["lines"]) == 2 and res.data["credit_note"] is None

        again = cashier.post(
            f"{BASE}/carts/{cart_id}/checkout/",
            {"payment_status": "PAID", "payment_mode": "CASH"},
            format="json",
        )
        assert again.status_code == 200 and again.data["number"] == res.data["number"]
        assert (
            cashier.get(f"{BASE}/carts/{cart_id}/").data["invoice"]["number"] == res.data["number"]
        )

    def test_wholesale_credit_with_warning_acknowledgement(self, cashier, tea_stall, egg_puff):
        cart_id = new_cart(cashier, customer=tea_stall.pk)
        cart = cashier.post(
            f"{BASE}/carts/{cart_id}/items/",
            {"product": egg_puff.pk, "quantity": "10"},
            format="json",
        ).data
        assert cart["channel"] == "WHOLESALE" and cart["totals"]["grand_total"] == "120.00"
        assert [w["code"] for w in cart["credit_warnings"]] == ["CREDIT_CASH_CUSTOMER"]
        res = cashier.post(
            f"{BASE}/carts/{cart_id}/checkout/", {"payment_status": "CREDIT"}, format="json"
        )
        assert res.status_code == 409 and err(res) == "CREDIT_WARNINGS_NOT_ACKNOWLEDGED"
        assert res.data["error"]["details"]["missing"] == ["CREDIT_CASH_CUSTOMER"]
        res = cashier.post(
            f"{BASE}/carts/{cart_id}/checkout/",
            {"payment_status": "CREDIT", "acknowledged_warnings": ["CREDIT_CASH_CUSTOMER"]},
            format="json",
        )
        assert res.status_code == 201 and res.data["number"].startswith("WS")
        assert res.data["payment_status"] == "CREDIT" and res.data["due_date"]
        assert Customer.objects.get(pk=tea_stall.pk).outstanding_balance == D("120.00")

    def test_patch_hold_discount_and_customer(self, cashier, hotel, egg_puff):
        cart_id = new_cart(cashier)
        cashier.post(
            f"{BASE}/carts/{cart_id}/items/",
            {"product": egg_puff.pk, "quantity": "10"},
            format="json",
        )
        res = cashier.patch(
            f"{BASE}/carts/{cart_id}/",
            {"bill_discount_type": "PERCENT", "bill_discount_value": "2"},
            format="json",
        )
        assert (
            res.data["totals"]["grand_total"] == "147.00"
            and res.data["totals"]["discount_pct"] == "2.00"
        )
        res = cashier.patch(f"{BASE}/carts/{cart_id}/", {"bill_discount_value": "3"}, format="json")
        assert res.status_code == 403 and err(res) == "DISCOUNT_ABOVE_LIMIT"
        res = cashier.patch(
            f"{BASE}/carts/{cart_id}/", {"status": "HELD", "label": "Blue shirt"}, format="json"
        )
        assert (res.data["status"], res.data["label"]) == ("HELD", "Blue shirt")
        held = cashier.get(f"{BASE}/carts/?status=HELD").data["results"]
        assert [(c["label"], c["grand_total"]) for c in held] == [("Blue shirt", "147.00")]
        res = cashier.patch(
            f"{BASE}/carts/{cart_id}/", {"customer": hotel.pk, "status": "OPEN"}, format="json"
        )
        assert res.data["channel"] == "WHOLESALE" and res.data["totals"]["grand_total"] == "117.60"

    def test_item_change_remove_clear_discard(self, cashier, egg_puff, tea_cake):
        cart_id = new_cart(cashier)
        cart = cashier.post(
            f"{BASE}/carts/{cart_id}/items/",
            {"product": egg_puff.pk, "quantity": "2"},
            format="json",
        ).data
        cashier.post(
            f"{BASE}/carts/{cart_id}/items/",
            {"product": tea_cake.pk, "quantity": "1"},
            format="json",
        )
        item_id = cart["items"][0]["id"]
        res = cashier.patch(
            f"{BASE}/carts/{cart_id}/items/{item_id}/", {"quantity": "3"}, format="json"
        )
        assert res.data["items"][0]["quantity"] == "3.000"
        res = cashier.delete(f"{BASE}/carts/{cart_id}/items/{item_id}/")
        assert [i["product_name"] for i in res.data["items"]] == ["Tea Cake"]
        assert cashier.post(f"{BASE}/carts/{cart_id}/clear/").data["items"] == []
        assert cashier.post(f"{BASE}/carts/{cart_id}/discard/").data["status"] == "DISCARDED"
        res = cashier.post(
            f"{BASE}/carts/{cart_id}/items/",
            {"product": egg_puff.pk, "quantity": "1"},
            format="json",
        )
        assert res.status_code == 409 and err(res) == "CART_CLOSED"

    def test_item_of_another_cart_is_404(self, cashier, egg_puff):
        a, b = new_cart(cashier), new_cart(cashier)
        item = cashier.post(
            f"{BASE}/carts/{a}/items/", {"product": egg_puff.pk, "quantity": "1"}, format="json"
        ).data["items"][0]["id"]
        assert (
            cashier.patch(
                f"{BASE}/carts/{b}/items/{item}/", {"quantity": "2"}, format="json"
            ).status_code
            == 404
        )

    @pytest.mark.parametrize(
        "body,code",
        [
            ({"product": "EGG", "quantity": "1.5"}, "INVALID_QUANTITY"),
            ({"product": "EGG", "quantity": "abc"}, "VALIDATION_ERROR"),
            ({"product": 99999, "quantity": "1"}, "VALIDATION_ERROR"),
            (
                {
                    "product": "EGG",
                    "quantity": "1",
                    "discount_type": "AMOUNT",
                    "discount_value": "20",
                },
                "DISCOUNT_TOO_LARGE",
            ),
        ],
    )
    def test_add_item_errors(self, cashier, egg_puff, body, code):
        cart_id = new_cart(cashier)
        body = {k: (egg_puff.pk if v == "EGG" else v) for k, v in body.items()}
        res = cashier.post(f"{BASE}/carts/{cart_id}/items/", body, format="json")
        assert res.status_code == 400 and err(res) == code

    def test_checkout_errors(self, cashier, egg_puff):
        cart_id = new_cart(cashier)
        res = cashier.post(
            f"{BASE}/carts/{cart_id}/checkout/",
            {"payment_status": "PAID", "payment_mode": "CASH"},
            format="json",
        )
        assert res.status_code == 400 and err(res) == "CART_EMPTY"
        cashier.post(
            f"{BASE}/carts/{cart_id}/items/",
            {"product": egg_puff.pk, "quantity": "1"},
            format="json",
        )
        res = cashier.post(
            f"{BASE}/carts/{cart_id}/checkout/", {"payment_status": "CREDIT"}, format="json"
        )
        assert res.status_code == 409 and err(res) == "WALK_IN_MUST_PAY"
        res = cashier.post(
            f"{BASE}/carts/{cart_id}/checkout/", {"payment_status": "PAID"}, format="json"
        )
        assert res.status_code == 400 and err(res) == "PAYMENT_MODE_REQUIRED"
        assert not Invoice.objects.exists()

    def test_list_defaults_to_open_and_held(self, cashier, egg_puff):
        open_id, discarded = new_cart(cashier), new_cart(cashier)
        cashier.post(f"{BASE}/carts/{discarded}/discard/")
        assert [c["id"] for c in cashier.get(f"{BASE}/carts/").data["results"]] == [open_id]
        assert [
            c["id"] for c in cashier.get(f"{BASE}/carts/?status=DISCARDED").data["results"]
        ] == [discarded]

    def test_no_put_and_no_cart_delete(self, cashier):
        cart_id = new_cart(cashier)
        assert cashier.put(f"{BASE}/carts/{cart_id}/", {}).status_code == 405
        assert cashier.delete(f"{BASE}/carts/{cart_id}/").status_code == 405
        assert Cart.objects.filter(pk=cart_id).exists()


# ===========================================================================
# Bills (6), credit notes (2), outstanding (2), numbering (1)
# ===========================================================================
class TestBills:
    def test_list_filters_and_detail(self, owner, owner_user, hotel, egg_puff):
        walk = make_bill(owner_user, [(egg_puff, 1)])
        wholesale = make_bill(owner_user, [(egg_puff, 10)], customer=hotel, payment_status="CREDIT")
        numbers = lambda q: [b["number"] for b in owner.get(f"{BASE}/invoices/{q}").data["results"]]  # noqa: E731
        assert set(numbers("")) == {walk.number, wholesale.number}
        assert numbers("?payment_status=CREDIT") == [wholesale.number]
        assert numbers(f"?customer={hotel.pk}&channel=WHOLESALE") == [wholesale.number]
        assert numbers(f"?search={walk.number}") == [walk.number]
        assert numbers("?overdue=true") == []
        detail = owner.get(f"{BASE}/invoices/{wholesale.pk}/").data
        assert detail["lines"][0]["unit_price"] == "12.00" and detail["is_overdue"] is False

    def test_mark_paid_undo_and_cancel(self, cashier, owner, cashier_user, hotel, egg_puff):
        bill = make_bill(cashier_user, [(egg_puff, 10)], customer=hotel, payment_status="CREDIT")
        res = cashier.post(
            f"{BASE}/invoices/{bill.pk}/mark-paid/", {"payment_mode": "UPI"}, format="json"
        )
        assert (res.data["payment_status"], res.data["payment_mode"]) == ("PAID", "UPI")
        res = cashier.post(
            f"{BASE}/invoices/{bill.pk}/mark-paid/", {"payment_mode": "UPI"}, format="json"
        )
        assert res.status_code == 409 and err(res) == "ALREADY_PAID"
        res = cashier.post(
            f"{BASE}/invoices/{bill.pk}/undo-paid/", {"reason": "Marked by mistake"}, format="json"
        )
        assert res.data["payment_status"] == "CREDIT"
        res = owner.post(
            f"{BASE}/invoices/{bill.pk}/cancel/", {"reason": "Duplicate"}, format="json"
        )
        assert res.status_code == 201 and res.data["number"].startswith("CN")
        assert (res.data["refund_mode"], res.data["refund_amount"]) == ("NONE", "0.00")
        assert (
            owner.get(f"{BASE}/invoices/{bill.pk}/").data["credit_note"]["number"]
            == res.data["number"]
        )
        assert Customer.objects.get(pk=hotel.pk).outstanding_balance == 0

    def test_bulk_mark_paid(self, cashier, cashier_user, hotel, egg_puff):
        bills = [
            make_bill(cashier_user, [(egg_puff, n)], customer=hotel, payment_status="CREDIT")
            for n in (1, 2)
        ]
        res = cashier.post(
            f"{BASE}/invoices/mark-paid/",
            {"invoice_ids": [b.pk for b in bills], "payment_mode": "CASH"},
            format="json",
        )
        assert res.status_code == 200 and [b["payment_status"] for b in res.data] == [
            "PAID",
            "PAID",
        ]

    def test_cancel_paid_bill_returns_the_full_amount(self, owner, owner_user, egg_puff, tea_cake):
        bill = make_bill(owner_user, [(egg_puff, 2), (tea_cake, "0.347")], payment_mode="UPI")
        res = owner.post(
            f"{BASE}/invoices/{bill.pk}/cancel/", {"reason": "Wrong items"}, format="json"
        )
        assert (res.data["refund_mode"], res.data["refund_amount"], res.data["amount"]) == (
            "UPI",
            "154.92",
            "154.92",
        )
        assert len(res.data["lines"]) == 2

    def test_bills_are_read_only(self, owner, owner_user, egg_puff):
        bill = make_bill(owner_user, [(egg_puff, 1)])
        assert owner.patch(f"{BASE}/invoices/{bill.pk}/", {"grand_total": "1"}).status_code == 405
        assert owner.put(f"{BASE}/invoices/{bill.pk}/", {}).status_code == 405
        assert owner.delete(f"{BASE}/invoices/{bill.pk}/").status_code == 405
        assert owner.post(f"{BASE}/invoices/", {}).status_code == 405

    def test_cashier_does_not_see_old_paid_bills(self, cashier, owner, cashier_user, egg_puff):
        with freeze_time("2026-11-01 10:00:00+05:30"):
            old = make_bill(cashier_user, [(egg_puff, 1)])
        assert cashier.get(f"{BASE}/invoices/{old.pk}/").status_code == 404
        assert owner.get(f"{BASE}/invoices/{old.pk}/").status_code == 200


def test_credit_notes(owner, owner_user, egg_puff):
    bill = make_bill(owner_user, [(egg_puff, 1)])
    note = owner.post(f"{BASE}/invoices/{bill.pk}/cancel/", {"reason": "Wrong"}, format="json").data
    listed = owner.get(f"{BASE}/credit-notes/?refund_mode=CASH").data["results"]
    assert [(n["number"], n["invoice_number"]) for n in listed] == [(note["number"], bill.number)]
    assert (
        owner.get(f"{BASE}/credit-notes/{note['id']}/").data["lines"][0]["product_name"]
        == "Egg Puff"
    )


def test_outstanding_endpoints(cashier, cashier_user, hotel, egg_puff):
    make_bill(cashier_user, [(egg_puff, 10)], customer=hotel, payment_status="CREDIT")
    summary = cashier.get(f"{BASE}/outstanding/").data
    assert summary["total_outstanding"] == "120.00"
    assert [(c["name"], c["unpaid_bills"]) for c in summary["customers"]] == [("Hotel Sagar", 1)]
    one = cashier.get(f"{BASE}/outstanding/{hotel.pk}/").data
    assert one["outstanding"] == "120.00" and one["invoices"][0]["number"].startswith("WS")
    assert cashier.get(f"{BASE}/outstanding/99999/").status_code == 404


def test_sequences(owner, owner_user, egg_puff):
    make_bill(owner_user, [(egg_puff, 1)])
    rows = {r["prefix"]: r for r in owner.get(f"{BASE}/sequences/").data}
    assert rows["CB"]["used"] == 1 and rows["CB"]["next_number"].endswith("0000002")
    assert rows["WS"]["last_number"] is None and rows["CN"]["next_number"].endswith("0000001")


def test_numbers_used(owner, cashier, owner_user, hotel, egg_puff):
    make_bill(owner_user, [(egg_puff, 1)])
    ws = make_bill(owner_user, [(egg_puff, 10)], customer=hotel, payment_status="CREDIT")
    res = owner.get(f"{BASE}/sequences/documents/", {"series": "WHOLESALE_BILL"})
    assert res.status_code == 200
    assert res.data["count"] == 1 and res.data["results"][0]["number"] == ws.number
    row = res.data["results"][0]
    assert (row["series"], row["amount"], row["cancelled"], row["invoice"]) == (
        "WHOLESALE_BILL",
        "120.00",
        False,
        ws.pk,
    )
    assert [s["prefix"] for s in res.data["summary"]] == ["WS"]
    everything = owner.get(f"{BASE}/sequences/documents/", {"page_size": 1})
    assert everything.data["count"] == 2 and everything.data["next"] is not None
    assert [s["documents"] for s in everything.data["summary"]] == [1, 1, 0]
    bad = owner.get(f"{BASE}/sequences/documents/", {"date_from": "2026-13-01"})
    assert bad.status_code == 400 and err(bad) == "INVALID_DATE_RANGE"
    assert cashier.get(f"{BASE}/sequences/documents/").status_code == 403


def test_login_required(api_client):
    assert api_client.get(f"{BASE}/carts/").status_code == 401


# ===========================================================================
# Customer account and day-by-day purchases (CUSTOMER ACCOUNT A.7)
# ===========================================================================
CUSTOMERS = "/api/v1/customers"


@pytest.fixture
def hotel_bills(cashier_user, owner_user, hotel, egg_puff, tea_cake, plum_500):
    """1 Apr: 2 Egg Puff + 0.347 kg Tea Cake on credit; 3 Apr: 2 Plum Cake 500 g
    paid by UPI; 5 Apr: 5 Egg Puff on credit, then cancelled."""
    from apps.sales.services import invoices

    with freeze_time("2026-04-01 10:00:00+05:30"):
        make_bill(cashier_user, [(egg_puff, 2), (tea_cake, "0.347")], hotel, "CREDIT")
    with freeze_time("2026-04-03 09:30:00+05:30"):
        make_bill(cashier_user, [(plum_500, 2)], hotel, payment_mode="UPI")
    with freeze_time("2026-04-05 11:00:00+05:30"):
        bill = make_bill(cashier_user, [(egg_puff, 5)], hotel, "CREDIT")
        return invoices.cancel_invoice(owner_user, bill, reason="Ordered twice")


class TestCustomerHistory:
    def test_account(self, owner, hotel, hotel_bills):
        res = owner.get(f"{CUSTOMERS}/{hotel.pk}/account/")
        assert res.status_code == 200
        data = res.data
        assert data["customer"]["map_url"] == (
            "https://www.google.com/maps/search/?api=1&query=12.975526,77.606934"
        )
        assert (data["customer"]["address"], data["customer"]["latitude"]) == (
            "12 MG Road, Bengaluru",
            "12.975526",
        )
        assert data["outstanding"] == {
            "as_of": timezone.localdate().isoformat(),  # today: the 1 Apr bill is overdue
            "outstanding": "135.04",
            "overdue": "135.04",
            "unpaid_bills": 1,
            "overdue_bills": 1,
            "oldest_due_date": "2026-04-02",
            "credit_status": "OVERDUE",
        }
        assert data["period"] == {
            "date_from": None,
            "date_to": None,
            "first_purchase": "2026-04-01",
            "last_purchase": "2026-04-03",
        }
        assert data["totals"] == {
            "bills": 2,
            "amount": "575.04",
            "paid_amount": "440.00",
            "unpaid_amount": "135.04",
            "cancelled_bills": 1,
        }
        assert [
            (i["name"], i["unit"]["symbol"], i["quantity"], i["amount"], i["average_price"])
            for i in data["items"]
        ] == [
            ("Plum Cake 500 g", "pcs", "2.000", "440.00", "220.00"),
            ("Tea Cake", "kg", "0.347", "111.04", "320.00"),
            ("Egg Puff", "pcs", "2.000", "24.00", "12.00"),
        ]
        assert data["items"][0]["first_bought"] == data["items"][0]["last_bought"] == "2026-04-03"

    def test_account_dates_and_ordering(self, owner, hotel, hotel_bills):
        url = f"{CUSTOMERS}/{hotel.pk}/account/"
        data = owner.get(url, {"date_from": "2026-04-02", "ordering": "name"}).data
        assert [i["name"] for i in data["items"]] == ["Plum Cake 500 g"]
        assert data["period"]["date_from"] == "2026-04-02" and data["totals"]["bills"] == 1
        assert data["outstanding"]["outstanding"] == "135.04"  # not filtered
        names = [i["name"] for i in owner.get(url, {"ordering": "name"}).data["items"]]
        assert names == ["Egg Puff", "Plum Cake 500 g", "Tea Cake"]

    @pytest.mark.parametrize(
        "params,code",
        [
            ({"date_from": "2026-04-30", "date_to": "2026-04-01"}, "INVALID_DATE_RANGE"),
            ({"date_to": "30/04/2026"}, "INVALID_DATE_RANGE"),
            ({"ordering": "-price"}, "VALIDATION_ERROR"),
        ],
    )
    def test_account_errors(self, owner, hotel, params, code):
        res = owner.get(f"{CUSTOMERS}/{hotel.pk}/account/", params)
        assert res.status_code == 400 and err(res) == code

    @pytest.mark.parametrize("page", ["account", "purchases"])
    def test_walk_in_and_unknown_customers(self, owner, walk_in, page):
        res = owner.get(f"{CUSTOMERS}/{walk_in.pk}/{page}/")
        assert res.status_code == 409 and err(res) == "WALK_IN_CUSTOMER"
        assert owner.get(f"{CUSTOMERS}/99999/{page}/").status_code == 404
        assert owner.get(f"{CUSTOMERS}/abc/{page}/").status_code == 404

    def test_purchases_day_by_day(self, owner, hotel, hotel_bills):
        res = owner.get(f"{CUSTOMERS}/{hotel.pk}/purchases/")
        assert res.status_code == 200
        data = res.data
        assert (data["count"], data["next"], data["previous"]) == (3, None, None)
        assert data["totals"]["amount"] == "575.04" and data["totals"]["cancelled_bills"] == 1
        assert [d["date"] for d in data["results"]] == ["2026-04-05", "2026-04-03", "2026-04-01"]
        cancelled_day, _, first_day = data["results"]
        assert (cancelled_day["bills_count"], cancelled_day["amount"], cancelled_day["items"]) == (
            0,
            "0.00",
            [],
        )
        bill = cancelled_day["bills"][0]
        assert (bill["status"], bill["credit_note"], bill["time"]) == (
            "CANCELLED",
            hotel_bills.number,
            "11:00:00",
        )
        assert (first_day["unpaid_amount"], first_day["paid_amount"]) == ("135.04", "0.00")
        assert [(i["name"], i["quantity"], i["amount"]) for i in first_day["items"]] == [
            ("Egg Puff", "2.000", "24.00"),
            ("Tea Cake", "0.347", "111.04"),
        ]

    def test_purchases_one_day_and_range(self, owner, hotel, hotel_bills):
        url = f"{CUSTOMERS}/{hotel.pk}/purchases/"
        data = owner.get(url, {"date": "2026-04-03"}).data
        assert [d["date"] for d in data["results"]] == ["2026-04-03"]
        assert data["period"]["date_from"] == data["period"]["date_to"] == "2026-04-03"
        data = owner.get(url, {"date_from": "2026-04-02", "date_to": "2026-04-04"}).data
        assert data["count"] == 1 and data["totals"]["amount"] == "440.00"
        assert owner.get(url, {"date": "2026-04-06"}).data["results"] == []
        res = owner.get(url, {"date": "2026-04-03", "date_from": "2026-04-01"})
        assert res.status_code == 400 and err(res) == "INVALID_DATE_RANGE"

    def test_purchases_are_paged_by_days(self, owner, cashier_user, hotel, egg_puff):
        for day in range(1, 34):  # 33 days with one bill each: 1 … 33 pcs
            with freeze_time(f"2026-05-{day:02d} 10:00:00+05:30" if day <= 31 else
                             f"2026-06-{day - 31:02d} 10:00:00+05:30"):  # fmt: skip
                make_bill(cashier_user, [(egg_puff, day)], hotel)
        url = f"{CUSTOMERS}/{hotel.pk}/purchases/"
        first = owner.get(url).data
        assert (first["count"], len(first["results"]), first["previous"]) == (33, 31, None)
        assert first["results"][0]["date"] == "2026-06-02" and "page=2" in first["next"]
        second = owner.get(first["next"]).data
        assert [d["date"] for d in second["results"]] == ["2026-05-02", "2026-05-01"]
        # Totals are for the whole period on every page: 1 + 2 + … + 33 = 561 pcs × ₹12.
        assert first["totals"] == second["totals"]
        assert second["totals"]["amount"] == "6732.00" and second["totals"]["bills"] == 33
        week = owner.get(url, {"page_size": 7, "page": 2}).data
        assert [d["date"] for d in week["results"]][0] == "2026-05-26"
        assert len(owner.get(url, {"page_size": 1000}).data["results"]) == 33  # max 366
        assert owner.get(url, {"page": 9}).status_code == 404

    def test_cashier_keeps_the_counter_screens(self, cashier, cashier_user, hotel, egg_puff):
        make_bill(cashier_user, [(egg_puff, 10)], customer=hotel, payment_status="CREDIT")
        assert cashier.get(f"{CUSTOMERS}/").status_code == 200
        assert cashier.get(f"{CUSTOMERS}/{hotel.pk}/").status_code == 200
        assert cashier.get(f"{BASE}/outstanding/{hotel.pk}/").data["unpaid_bills"] == 1
        assert cashier.get(f"{CUSTOMERS}/{hotel.pk}/account/").status_code == 403
        assert cashier.get(f"{CUSTOMERS}/{hotel.pk}/purchases/").status_code == 403

    def test_manager_sees_the_history(self, client_as, manager_user, hotel, hotel_bills):
        manager = client_as(manager_user)
        assert manager.get(f"{CUSTOMERS}/{hotel.pk}/account/").data["totals"]["bills"] == 2
        assert manager.get(f"{CUSTOMERS}/{hotel.pk}/purchases/").data["count"] == 3
