"""apps/sales/services/checkout.py: cart → bill, every checkout rule, gap-free
numbers (also under parallel checkouts), snapshots and credit warnings."""

import json
import os
import subprocess
import sys
import textwrap
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest
from django.conf import settings
from freezegun import freeze_time

from apps.accounts.services import PermissionDeniedError
from apps.audit import actions
from apps.audit.models import AuditLog
from apps.core.errors import DomainError
from apps.parties.models import Customer
from apps.sales.models import Cart, DocumentSequence, Invoice
from apps.sales.services import carts, checkout
from tests.apps.sales.conftest import ALL_CREDIT_WARNINGS, make_bill, make_cart

pytestmark = pytest.mark.django_db


def code_of(excinfo):
    return excinfo.value.code


def pay(actor, cart, **kwargs):
    kwargs.setdefault("payment_status", "PAID")
    kwargs.setdefault("payment_mode", "CASH")
    return checkout.checkout(actor, cart, **kwargs)


# ===========================================================================
# The happy paths
# ===========================================================================
@freeze_time("2026-11-22 10:15:00+05:30")
def test_walk_in_cash_bill(cashier_user, egg_puff, tea_cake, walk_in):
    cart = make_cart(cashier_user, [(egg_puff, 2), (tea_cake, "0.347")])
    invoice, created = pay(cashier_user, cart, amount_tendered="200.00")
    assert created
    assert (invoice.number, invoice.series, invoice.channel) == (
        "CB260000001",
        "COUNTER_BILL",
        "RETAIL",
    )
    assert (invoice.grand_total, invoice.amount_tendered, invoice.change_returned) == (
        D("154.92"),
        D("200.00"),
        D("45.08"),
    )
    assert (invoice.payment_status, invoice.payment_mode, invoice.paid_on) == (
        "PAID",
        "CASH",
        date(2026, 11, 22),
    )
    assert invoice.due_date is None and invoice.invoice_date == date(2026, 11, 22)
    assert (invoice.customer_code, invoice.customer_name) == ("C0000", "Walk-in Customer")
    lines = list(
        invoice.lines.values_list(
            "line_no",
            "product_name",
            "unit_symbol",
            "quantity",
            "unit_price",
            "gross_amount",
            "net_amount",
        )
    )
    assert lines == [
        (1, "Egg Puff", "pcs", D("2.000"), D("15.00"), D("30.00"), D("30.00")),
        (2, "Tea Cake", "kg", D("0.347"), D("360.00"), D("124.92"), D("124.92")),
    ]
    cart.refresh_from_db()
    assert cart.status == "CHECKED_OUT" and cart.invoice == invoice
    entry = AuditLog.objects.get(action=actions.INVOICE_FINALIZED)
    assert entry.actor == cashier_user and entry.metadata["number"] == "CB260000001"


def test_walk_in_upi_bill(cashier_user, egg_puff):
    invoice, _ = pay(cashier_user, make_cart(cashier_user, [(egg_puff, 1)]), payment_mode="UPI")
    assert (invoice.payment_mode, invoice.amount_tendered, invoice.change_returned) == (
        "UPI",
        None,
        None,
    )


@freeze_time("2026-11-22 10:00:00+05:30")
def test_cashier_bills_a_wholesale_customer_on_credit(cashier_user, hotel, egg_puff):
    invoice, _ = checkout.checkout(
        cashier_user,
        make_cart(cashier_user, [(egg_puff, 100)], customer=hotel),
        payment_status="CREDIT",
    )
    assert (invoice.number, invoice.channel, invoice.grand_total) == (
        "WS260000001",
        "WHOLESALE",
        D("1200.00"),
    )
    assert (invoice.payment_status, invoice.payment_mode, invoice.paid_on) == ("CREDIT", None, None)
    assert invoice.due_date == date(2026, 11, 23)  # the next day
    assert Customer.objects.get(pk=hotel.pk).outstanding_balance == D("1200.00")


def test_wholesale_paid_bill_does_not_change_outstanding(cashier_user, hotel, egg_puff):
    invoice = make_bill(cashier_user, [(egg_puff, 10)], customer=hotel, payment_mode="UPI")
    assert invoice.payment_status == "PAID" and invoice.number.startswith("WS")
    assert Customer.objects.get(pk=hotel.pk).outstanding_balance == 0


def test_discounts_are_saved_on_the_bill(owner_user, egg_puff, tea_cake):
    cart = make_cart(
        owner_user,
        [(egg_puff, 2, "AMOUNT", "1.00"), (tea_cake, "0.347", "PERCENT", "1")],
        bill_discount_type="PERCENT",
        bill_discount_value="1",
    )
    invoice, _ = pay(owner_user, cart)
    assert (
        invoice.subtotal_gross,
        invoice.line_discount_total,
        invoice.bill_discount_amount,
        invoice.discount_total,
        invoice.grand_total,
        invoice.discount_pct,
    ) == (D("154.92"), D("2.25"), D("1.53"), D("3.78"), D("151.14"), D("2.44"))
    assert sum(line.net_amount for line in invoice.lines.all()) == invoice.grand_total
    assert (
        AuditLog.objects.get(action=actions.INVOICE_FINALIZED).metadata["discount_above_limit"]
        is True
    )


def test_pack_details_are_kept_on_the_line(cashier_user, plum_500, plum_cake):
    invoice = make_bill(cashier_user, [(plum_500, 2)])
    line = invoice.lines.get()
    assert (line.pack_of, line.pack_weight, line.gross_amount) == (
        plum_cake,
        D("0.500"),
        D("500.00"),
    )


# ===========================================================================
# Numbers
# ===========================================================================
def test_numbers_run_on_without_gaps_per_series(cashier_user, hotel, egg_puff):
    numbers = [make_bill(cashier_user, [(egg_puff, 1)]).number for _ in range(3)]
    numbers += [
        make_bill(cashier_user, [(egg_puff, 1)], customer=hotel, payment_status="CREDIT").number
    ]
    yy = numbers[0][2:4]
    assert numbers == [f"CB{yy}0000001", f"CB{yy}0000002", f"CB{yy}0000003", f"WS{yy}0000001"]


def test_failed_or_discarded_checkouts_use_no_number(cashier_user, egg_puff):
    make_bill(cashier_user, [(egg_puff, 1)])
    bad = make_cart(cashier_user, [(egg_puff, 1)])
    with pytest.raises(DomainError):
        pay(cashier_user, bad, payment_mode=None)  # fails: no payment mode
    carts.discard_cart(cashier_user, make_cart(cashier_user, [(egg_puff, 1)]))
    assert make_bill(cashier_user, [(egg_puff, 1)]).number.endswith("0000002")


def test_numbers_restart_on_first_april(cashier_user, egg_puff):
    with freeze_time("2027-03-31 21:00:00+05:30"):
        last = make_bill(cashier_user, [(egg_puff, 1)])
    with freeze_time("2027-04-01 09:00:00+05:30"):
        first = make_bill(cashier_user, [(egg_puff, 1)])
    assert (last.number, first.number) == ("CB260000001", "CB270000001")
    assert (last.fy_start_year, first.fy_start_year) == (2026, 2027)


# ===========================================================================
# Rules (BILLING B.9)
# ===========================================================================
def test_retry_returns_the_same_bill(cashier_user, egg_puff):
    cart = make_cart(cashier_user, [(egg_puff, 1)])
    first, created = pay(cashier_user, cart)
    again, created_again = pay(cashier_user, cart, payment_mode="UPI")
    assert (created, created_again, again) == (True, False, first)
    assert Invoice.objects.count() == 1 and again.payment_mode == "CASH"


def test_discarded_cart(cashier_user, egg_puff):
    cart = make_cart(cashier_user, [(egg_puff, 1)])
    carts.discard_cart(cashier_user, cart)
    with pytest.raises(carts.CartClosed):
        pay(cashier_user, cart)


def test_empty_cart(cashier_user):
    with pytest.raises(DomainError) as exc:
        pay(cashier_user, carts.create_cart(cashier_user))
    assert code_of(exc) == "CART_EMPTY"


def test_unavailable_items_block_checkout(owner_user, cashier_user, egg_puff, tea_cake):
    from apps.catalog.services import set_product_active

    cart = make_cart(cashier_user, [(egg_puff, 1), (tea_cake, 1)])
    set_product_active(owner_user, tea_cake, False)
    with pytest.raises(DomainError) as exc:
        pay(cashier_user, cart)
    assert code_of(exc) == "CART_HAS_UNAVAILABLE_ITEMS"
    assert exc.value.details["items"][0]["product_name"] == "Tea Cake"
    assert not Invoice.objects.exists()


def test_discount_grown_too_large_blocks_checkout(owner_user, egg_puff):
    cart = make_cart(
        owner_user, [(egg_puff, 2)], bill_discount_type="AMOUNT", bill_discount_value="25"
    )
    item = cart.items.get()
    carts.update_item(owner_user, cart, item, quantity=1)  # bill is now ₹15, discount ₹25
    with pytest.raises(DomainError) as exc:
        pay(owner_user, cart)
    assert code_of(exc) == "DISCOUNT_TOO_LARGE"


def test_inactive_customer(owner_user, cashier_user, hotel, egg_puff):
    from apps.parties.services import set_customer_active

    cart = make_cart(cashier_user, [(egg_puff, 1)], customer=hotel)
    set_customer_active(owner_user, hotel, False)
    with pytest.raises(DomainError) as exc:
        pay(cashier_user, cart)
    assert code_of(exc) == "CUSTOMER_INACTIVE"


def test_discount_limit_is_checked_again_at_checkout(owner_user, cashier_user, egg_puff):
    cart = make_cart(
        owner_user, [(egg_puff, 10)], bill_discount_type="PERCENT", bill_discount_value="10"
    )
    with pytest.raises(carts.DiscountAboveLimit):
        pay(cashier_user, cart)  # the owner gave it, but a cashier checks out
    assert pay(owner_user, cart)[0].grand_total == D("135.00")


def test_permission_follows_the_customer(owner_user, employee_user, hotel, egg_puff):
    cart = make_cart(owner_user, [(egg_puff, 1)], customer=hotel)
    with pytest.raises(PermissionDeniedError):
        checkout.checkout(employee_user, cart, payment_status="CREDIT")


@pytest.mark.parametrize(
    "kwargs,code",
    [
        ({"payment_status": "CREDIT", "payment_mode": None}, "WALK_IN_MUST_PAY"),
        ({"payment_status": "PAID", "payment_mode": None}, "PAYMENT_MODE_REQUIRED"),
        ({"payment_status": "PAID", "payment_mode": "CARD"}, "PAYMENT_MODE_REQUIRED"),
        (
            {"payment_status": "PAID", "payment_mode": "CASH", "amount_tendered": "154.91"},
            "NOT_ENOUGH_TENDERED",
        ),
        (
            {"payment_status": "PAID", "payment_mode": "UPI", "amount_tendered": "200"},
            "VALIDATION_ERROR",
        ),
        (
            {"payment_status": "PAID", "payment_mode": "CASH", "amount_tendered": "200.001"},
            "VALIDATION_ERROR",
        ),
        ({"payment_status": "LATER", "payment_mode": None}, "VALIDATION_ERROR"),
    ],
)
def test_payment_rules(cashier_user, egg_puff, tea_cake, kwargs, code):
    cart = make_cart(cashier_user, [(egg_puff, 2), (tea_cake, "0.347")])  # ₹154.92
    with pytest.raises(DomainError) as exc:
        checkout.checkout(cashier_user, cart, **kwargs)
    assert code_of(exc) == code
    assert (
        not Invoice.objects.exists()
        and not DocumentSequence.objects.filter(last_number__gt=0).exists()
    )


def test_exact_cash_gives_no_change(cashier_user, egg_puff):
    invoice, _ = pay(
        cashier_user, make_cart(cashier_user, [(egg_puff, 2)]), amount_tendered="30.00"
    )
    assert invoice.change_returned == D("0.00")


def test_credit_bill_takes_no_payment_mode(cashier_user, hotel, egg_puff):
    with pytest.raises(DomainError) as exc:
        checkout.checkout(
            cashier_user,
            make_cart(cashier_user, [(egg_puff, 1)], customer=hotel),
            payment_status="CREDIT",
            payment_mode="CASH",
        )
    assert "payment_mode" in exc.value.details


# ===========================================================================
# Credit warnings: never a refusal, the cashier decides
# ===========================================================================
def test_warnings_must_be_acknowledged_then_the_bill_goes_through(
    cashier_user, tea_stall, egg_puff
):
    cart = make_cart(cashier_user, [(egg_puff, 10)], customer=tea_stall)  # cash customer
    with pytest.raises(checkout.CreditWarningsNotAcknowledged) as exc:
        checkout.checkout(cashier_user, cart, payment_status="CREDIT")
    assert exc.value.details["missing"] == ["CREDIT_CASH_CUSTOMER"]
    assert exc.value.details["warnings"][0]["requires_acknowledgement"] is True
    invoice, _ = checkout.checkout(
        cashier_user, cart, payment_status="CREDIT", acknowledged_warnings=["CREDIT_CASH_CUSTOMER"]
    )
    assert invoice.acknowledged_warnings == ["CREDIT_CASH_CUSTOMER"]
    entry = AuditLog.objects.get(action=actions.CREDIT_WARNINGS_ACKNOWLEDGED)
    assert (
        entry.actor == cashier_user
        and entry.metadata["warnings"][0]["code"] == "CREDIT_CASH_CUSTOMER"
    )


def test_overdue_and_over_limit_warnings(cashier_user, hotel, egg_puff, tea_cake):
    with freeze_time("2026-11-20 10:00:00+05:30"):
        make_bill(cashier_user, [(tea_cake, 10)], customer=hotel, payment_status="CREDIT")  # ₹3,200
    with freeze_time("2026-11-22 10:00:00+05:30"):  # due 21 Nov → overdue
        cart = make_cart(cashier_user, [(tea_cake, 6)], customer=hotel)  # ₹1,920 → ₹5,120 > ₹5,000
        with pytest.raises(checkout.CreditWarningsNotAcknowledged) as exc:
            checkout.checkout(
                cashier_user,
                cart,
                payment_status="CREDIT",
                acknowledged_warnings=["CREDIT_OVERDUE"],
            )
        assert exc.value.details["missing"] == ["CREDIT_LIMIT_EXCEEDED"]
        invoice, _ = checkout.checkout(
            cashier_user,
            cart,
            payment_status="CREDIT",
            acknowledged_warnings=["CREDIT_OVERDUE", "CREDIT_LIMIT_EXCEEDED"],
        )
    assert invoice.acknowledged_warnings == ["CREDIT_OVERDUE", "CREDIT_LIMIT_EXCEEDED"]
    assert Customer.objects.get(pk=hotel.pk).outstanding_balance == D("5120.00")


def test_near_limit_is_information_only(cashier_user, hotel, tea_cake):
    invoice, _ = checkout.checkout(
        cashier_user,
        make_cart(cashier_user, [(tea_cake, 15)], customer=hotel),
        payment_status="CREDIT",
    )  # ₹4,800 of ₹5,000
    assert invoice.acknowledged_warnings == []


def test_hold_warning(owner_user, cashier_user, hotel, egg_puff):
    from apps.parties.services import update_credit_settings

    update_credit_settings(
        owner_user, hotel, credit_hold=True, credit_hold_reason="Paid late", reason="late"
    )
    cart = make_cart(cashier_user, [(egg_puff, 1)], customer=hotel)
    with pytest.raises(checkout.CreditWarningsNotAcknowledged) as exc:
        checkout.checkout(cashier_user, cart, payment_status="CREDIT")
    assert exc.value.details["missing"] == ["CREDIT_ON_HOLD"]
    assert (
        checkout.checkout(
            cashier_user, cart, payment_status="CREDIT", acknowledged_warnings=ALL_CREDIT_WARNINGS
        )[1]
        is True
    )


def test_paid_wholesale_bill_needs_no_acknowledgement(cashier_user, tea_stall, egg_puff):
    invoice = make_bill(cashier_user, [(egg_puff, 1)], customer=tea_stall, payment_mode="UPI")
    assert invoice.payment_status == "PAID"


# ===========================================================================
# Snapshots: a bill never changes when products or customers do
# ===========================================================================
def test_bill_keeps_its_copies(owner_user, cashier_user, hotel, egg_puff):
    from apps.catalog.services import update_product
    from apps.parties.services import update_customer

    invoice = make_bill(cashier_user, [(egg_puff, 10)], customer=hotel, payment_status="CREDIT")
    update_product(owner_user, egg_puff, name="Egg Puff Large", wholesale_price=D("14.00"))
    update_customer(owner_user, hotel, name="Hotel Sagar Grand", phone="9000000000")
    invoice.refresh_from_db()
    line = invoice.lines.get()
    assert (invoice.customer_name, invoice.customer_phone) == ("Hotel Sagar", "9845012345")
    assert (line.product_name, line.unit_price, invoice.grand_total) == (
        "Egg Puff",
        D("12.00"),
        D("120.00"),
    )


# ===========================================================================
# Parallel checkouts (like several counters at once): real threads, real file DB
# ===========================================================================
CONCURRENCY_SCRIPT = textwrap.dedent(
    """
    import json, sys, threading
    from concurrent.futures import ThreadPoolExecutor
    from decimal import Decimal as D
    import django
    django.setup()
    from django.core.management import call_command
    from django.db import connection
    call_command("migrate", verbosity=0)
    from apps.accounts.models import User, Role
    from apps.catalog import services as cs
    from apps.catalog.models import Unit
    from apps.parties import services as ps
    from apps.sales.services import carts, checkout

    owner = User.objects.create_superuser("o", "o@example.com", "Pass-Word-2025")
    cashier = User.objects.create_user("c", password="Pass-Word-2025", role=Role.CASHIER)
    cat = cs.create_category(owner, name="Puffs")
    pcs = Unit.objects.get(code="PCS")
    egg, _ = cs.create_product(owner, name="Egg Puff", category=cat, unit=pcs,
                               retail_price=D("15"), wholesale_price=D("12"))
    hotel, _ = ps.create_customer(owner, name="Hotel", phone="9845012345",
                                  credit_limit=D("1000000"), address="MG Road",
                                  map_link="12.975526, 77.606934")
    jobs = []
    for i in range(40):
        customer = hotel if i % 2 else None
        cart = carts.create_cart(cashier, customer=customer)
        carts.add_item(cashier, cart, product=egg, quantity=i + 1)
        jobs.append((cart, "CREDIT" if customer else "PAID"))
    connection.close()

    def run(job):
        cart, status = job
        try:
            invoice, _ = checkout.checkout(cashier, cart, payment_status=status,
                                           payment_mode=None if status == "CREDIT" else "CASH")
            return invoice.number
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        numbers = list(pool.map(run, jobs))
    hotel.refresh_from_db()
    print(json.dumps({"numbers": numbers, "outstanding": str(hotel.outstanding_balance)}))
    """
)


def test_parallel_checkouts_get_unique_gap_free_numbers(tmp_path):
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings.dev",
        "SQLITE_PATH": str(tmp_path / "parallel.sqlite3"),
        "DJANGO_SECRET_KEY": "parallel-test-secret-key-0000000000000000000000",
        "LOG_LEVEL": "WARNING",
    }
    backend = Path(settings.BASE_DIR)
    result = subprocess.run(
        [sys.executable, "-c", CONCURRENCY_SCRIPT],
        cwd=backend,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stderr[-3000:]
    data = json.loads(result.stdout.strip().splitlines()[-1])
    counter = sorted(n for n in data["numbers"] if n.startswith("CB"))
    wholesale = sorted(n for n in data["numbers"] if n.startswith("WS"))
    yy = counter[0][2:4]
    assert counter == [f"CB{yy}{i:07d}" for i in range(1, 21)]
    assert wholesale == [f"WS{yy}{i:07d}" for i in range(1, 21)]
    # every credit bill (odd i: quantity 2, 4, ... 40 at ₹12) added exactly once
    assert D(data["outstanding"]) == sum(D(12) * q for q in range(2, 41, 2))


def test_cart_uuid_and_created_by(cashier_user):
    cart = carts.create_cart(cashier_user)
    assert len(str(cart.pk)) == 36 and Cart.objects.get(pk=cart.pk).created_by == cashier_user
    assert (
        timedelta(0)
        <= Cart.objects.get(pk=cart.pk).updated_at - cart.created_at
        < timedelta(seconds=5)
    )


def test_cash_given_must_be_a_number(cashier_user, egg_puff):
    with pytest.raises(DomainError) as exc:
        pay(cashier_user, make_cart(cashier_user, [(egg_puff, 1)]), amount_tendered="lots")
    assert "amount_tendered" in exc.value.details
