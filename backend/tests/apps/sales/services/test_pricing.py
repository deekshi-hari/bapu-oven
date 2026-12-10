"""apps/sales/services/pricing.py: the bill arithmetic. 2 decimals, never rounded to the rupee."""

from decimal import Decimal as D

import pytest

from apps.sales.services import pricing
from apps.sales.services.pricing import LinePricing
from tests.apps.sales.conftest import make_cart

pytestmark = pytest.mark.django_db


def line(product, qty, dtype="NONE", value="0"):
    return LinePricing(
        item=None, product=product, quantity=D(qty), discount_type=dtype, discount_value=D(value)
    )


# --- pure helpers ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "base,dtype,value,amount,capped",
    [
        ("30.00", "NONE", "0", "0.00", False),
        ("30.00", "PERCENT", "10", "3.00", False),
        ("124.92", "PERCENT", "2", "2.50", False),  # 2.4984 → 2.50
        ("30.00", "AMOUNT", "5.50", "5.50", False),
        ("30.00", "AMOUNT", "31", "30.00", True),  # never more than the base
        ("30.00", "PERCENT", "100", "30.00", False),
    ],
)
def test_discount_amount(base, dtype, value, amount, capped):
    assert pricing.discount_amount(D(base), dtype, D(value)) == (D(amount), capped)


@pytest.mark.parametrize(
    "nets,discount,shares",
    [
        (["30.00", "124.92"], "3.10", ["0.60", "2.50"]),
        (
            ["10.00", "10.00", "10.00"],
            "1.00",
            ["0.34", "0.33", "0.33"],  # the paisa left over goes to the first largest line
        ),  # remainder → a largest line
        (["0.01", "99.99"], "10.00", ["0.00", "10.00"]),
        (["50.00"], "0.00", ["0.00"]),
        ([], "1.00", []),
    ],
)
def test_bill_discount_shares_add_up_exactly(nets, discount, shares):
    result = pricing.split_bill_discount([D(n) for n in nets], D(discount))
    assert result == [D(s) for s in shares]
    assert sum(result, D("0")) == (D(discount) if nets else 0)


@pytest.mark.parametrize(
    "discount,gross,above",
    [
        ("2.00", "100.00", False),
        ("2.01", "100.00", True),
        ("3.10", "154.92", True),
        ("3.09", "154.92", False),
        ("0", "0", False),
    ],
)
def test_two_percent_limit_is_exact(discount, gross, above, settings):
    settings.MAX_DISCOUNT_PCT = 2
    assert pricing.is_above_limit(D(discount), D(gross)) is above


# --- priced carts -----------------------------------------------------------------------
def test_walk_in_bill_is_never_rounded(cashier_user, egg_puff, tea_cake, walk_in):
    result = pricing.price(walk_in, [line(egg_puff, "2"), line(tea_cake, "0.347")], "NONE", 0)
    assert [(ln.unit_price, ln.gross) for ln in result.lines] == [
        (D("15.00"), D("30.00")),
        (D("360.00"), D("124.92")),
    ]
    assert result.grand_total == D("154.92") and result.channel == "RETAIL"


def test_plum_cake_by_weight_keeps_its_paise(walk_in, plum_cake):
    result = pricing.price(walk_in, [line(plum_cake, "0.347")], "NONE", 0)
    assert result.grand_total == D("166.56")


def test_wholesale_customer_pays_wholesale_prices(hotel, egg_puff, tea_cake):
    result = pricing.price(hotel, [line(egg_puff, "10"), line(tea_cake, "1.5")], "NONE", 0)
    assert result.channel == "WHOLESALE" and result.grand_total == D("600.00")  # 120 + 480


def test_line_and_bill_discounts(walk_in, egg_puff, tea_cake):
    result = pricing.price(
        walk_in,
        [line(egg_puff, "2", "AMOUNT", "1.00"), line(tea_cake, "0.347", "PERCENT", "1")],
        "PERCENT",
        "1",
    )
    assert [ln.discount_amount for ln in result.lines] == [D("1.00"), D("1.25")]
    assert result.subtotal_gross == D("154.92")
    assert result.line_discount_total == D("2.25") and result.subtotal == D("152.67")
    assert result.bill_discount_amount == D("1.53")
    assert result.grand_total == D("151.14")
    assert sum(ln.bill_discount_share for ln in result.lines) == D("1.53")
    assert sum(ln.final_net for ln in result.lines) == result.grand_total
    assert result.discount_total == D("3.78") and result.discount_pct == D("2.44")
    assert result.above_discount_limit is True


def test_bill_discount_capped_at_subtotal(walk_in, egg_puff):
    result = pricing.price(walk_in, [line(egg_puff, "1")], "AMOUNT", "20")
    assert result.bill_discount_amount == D("15.00") and result.bill_discount_capped
    assert result.grand_total == D("0.00")


def test_unavailable_lines_are_listed_but_not_counted(owner_user, walk_in, egg_puff, tea_cake):
    from apps.catalog.services import set_product_active

    set_product_active(owner_user, tea_cake, False)
    tea_cake.refresh_from_db()
    result = pricing.price(
        walk_in, [line(egg_puff, "2"), line(tea_cake, "1"), line(egg_puff, "1.5")], "NONE", 0
    )
    problems = [(ln.product.name, ln.problem) for ln in result.unavailable]
    assert problems == [("Tea Cake", "PRODUCT_INACTIVE"), ("Egg Puff", "INVALID_QUANTITY")]
    assert result.grand_total == D("30.00")


def test_price_cart_uses_current_prices(owner_user, cashier_user, egg_puff):
    from apps.catalog.services import update_product

    cart = make_cart(cashier_user, [(egg_puff, 2)])
    assert pricing.price_cart(cart).grand_total == D("30.00")
    update_product(owner_user, egg_puff, retail_price=D("16.00"))
    assert pricing.price_cart(cart).grand_total == D("32.00")
