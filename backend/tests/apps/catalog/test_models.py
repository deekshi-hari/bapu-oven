"""apps/catalog/models.py: seeded units, quantity rules and database safety nets."""

from decimal import Decimal as D

import pytest
from django.db import IntegrityError, transaction

from apps.catalog.models import Category, Product, Unit

pytestmark = pytest.mark.django_db


def test_pcs_and_kg_are_seeded():
    units = {u.code: (u.allow_decimal, u.decimal_places) for u in Unit.objects.all()}
    assert units == {"PCS": (False, 0), "KG": (True, 3)}


@pytest.mark.parametrize(
    "code,qty,ok",
    [
        ("PCS", "2", True),
        ("PCS", "1.5", False),
        ("PCS", "0", False),
        ("KG", "0.350", True),
        ("KG", "1.25", True),
        ("KG", "0.3505", False),
        ("KG", "-1", False),
    ],
)
def test_quantity_rules(code, qty, ok):
    error = Unit.objects.get(code=code).quantity_error(D(qty))
    assert (error is None) is ok


def _product(**overrides):
    fields = dict(
        code="PX",
        name="X",
        category=Category.objects.get_or_create(name="C")[0],
        unit=Unit.objects.get(code="PCS"),
        retail_price=D("1"),
        wholesale_price=D("1"),
    )
    fields.update(overrides)
    return Product(**fields)


@pytest.mark.parametrize(
    "overrides",
    [
        {"sold_retail": False, "sold_wholesale": False},
        {"retail_price": None},
        {"wholesale_price": None},
        {"pack_weight": D("0.5")},  # weight without pack_of
        {"pack_of_id": 1},  # pack_of without a weight
    ],
    ids=[
        "sold nowhere",
        "no retail price",
        "no wholesale price",
        "pack without base",
        "pack without weight",
    ],
)
def test_database_refuses_broken_products_even_bypassing_services(overrides):
    base = _product(code="PBASE", name="Base")
    base.save()
    if "pack_of_id" in overrides:
        overrides["pack_of_id"] = base.pk  # a real product: only the missing weight is wrong
    with pytest.raises(IntegrityError, match="CHECK constraint"), transaction.atomic():
        Product.objects.bulk_create([_product(**overrides)])


def test_names_are_unique_ignoring_case_in_the_database():
    Category.objects.create(name="Cakes")
    with pytest.raises(IntegrityError), transaction.atomic():
        Category.objects.create(name="CAKES")
