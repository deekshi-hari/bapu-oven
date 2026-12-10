"""apps/catalog/filters.py: product, unit and category list filters."""

import pytest

from apps.catalog.filters import CategoryFilter, ProductFilter, UnitFilter
from apps.catalog.models import Category, Product, Unit

pytestmark = pytest.mark.django_db


def names(filterset_class, params, queryset):
    return sorted(str(o) for o in filterset_class(params, queryset=queryset).qs)


@pytest.mark.parametrize(
    "params,expected",
    [
        ({"is_pack": "true"}, ["Plum Cake 500 g"]),
        ({"is_pack": "false"}, ["Egg Puff", "Plum Cake", "Tea Cake"]),
        ({"unit_code": "kg"}, ["Plum Cake", "Tea Cake"]),
        ({"retail_price_min": "300", "retail_price_max": "400"}, ["Tea Cake"]),
        ({"wholesale_price_max": "220"}, ["Egg Puff", "Plum Cake 500 g"]),
        (
            {"sold_wholesale": "true", "is_active": "true"},
            ["Egg Puff", "Plum Cake", "Plum Cake 500 g", "Tea Cake"],
        ),
    ],
)
def test_product_filters(shop, params, expected):
    assert names(ProductFilter, params, Product.objects.all()) == expected


def test_product_filters_by_category_and_pack_of(shop, puffs, plum_cake):
    assert names(ProductFilter, {"category": puffs.pk}, Product.objects.all()) == ["Egg Puff"]
    assert names(ProductFilter, {"pack_of": plum_cake.pk}, Product.objects.all()) == [
        "Plum Cake 500 g"
    ]


def test_unit_and_category_filters(shop, owner_user):
    assert names(UnitFilter, {"allow_decimal": "true"}, Unit.objects.all()) == ["KG"]
    Category.objects.create(name="Old", is_active=False)
    assert names(CategoryFilter, {"is_active": "false"}, Category.objects.all()) == ["Old"]
