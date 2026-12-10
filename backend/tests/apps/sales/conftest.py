"""Shared billing test data: the catalogue and customers from Feature 2's tests,
plus helpers that build carts and bills through the real services.

Products (tests/apps/catalog/conftest.py):
  Egg Puff  PCS  ₹15.00 retail / ₹12.00 wholesale
  Tea Cake  KG   ₹360.00 / ₹320.00
  Plum Cake KG   ₹480.00 / ₹420.00,  Plum Cake 500 g  PCS pack  ₹250.00 / ₹220.00
Customers (tests/apps/parties/conftest.py):
  walk_in (C0000), hotel (Hotel Sagar, limit ₹5,000), tea_stall (cash customer, limit 0)
"""

import pytest

from apps.sales.services import carts, checkout
from tests.apps.catalog.conftest import (  # noqa: F401  (fixtures)
    cakes,
    egg_puff,
    kg,
    pcs,
    plum_500,
    plum_cake,
    puffs,
    shop,
    tea_cake,
)
from tests.apps.parties.conftest import hotel, tea_stall, walk_in  # noqa: F401  (fixtures)

ALL_CREDIT_WARNINGS = [
    "CREDIT_ON_HOLD",
    "CREDIT_OVERDUE",
    "CREDIT_CASH_CUSTOMER",
    "CREDIT_LIMIT_EXCEEDED",
]


def make_cart(actor, items, customer=None, **cart_fields):
    """A cart with `items` = [(product, quantity) or (product, quantity, discount_type, value)]."""
    cart = carts.create_cart(actor, customer=customer)
    for item in items:
        product, quantity, *discount = item
        kwargs = {"discount_type": discount[0], "discount_value": discount[1]} if discount else {}
        carts.add_item(actor, cart, product=product, quantity=quantity, **kwargs)
    if cart_fields:
        carts.update_cart(actor, cart, **cart_fields)
    cart.refresh_from_db()
    return cart


def make_bill(actor, items, customer=None, payment_status="PAID", payment_mode="CASH", **kwargs):
    """Cart + checkout in one go. Credit warnings are acknowledged automatically."""
    cart = make_cart(actor, items, customer=customer)
    if payment_status == "CREDIT":
        kwargs.setdefault("acknowledged_warnings", ALL_CREDIT_WARNINGS)
        payment_mode = None
    invoice, _ = checkout.checkout(
        actor, cart, payment_status=payment_status, payment_mode=payment_mode, **kwargs
    )
    return invoice


@pytest.fixture
def bill_factory(cashier_user):
    """bill_factory(items, customer=None, payment_status=..., actor=...) → Invoice."""

    def _make(items, customer=None, actor=None, **kwargs):
        return make_bill(actor or cashier_user, items, customer=customer, **kwargs)

    return _make
