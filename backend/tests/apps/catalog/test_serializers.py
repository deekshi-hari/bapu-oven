"""apps/catalog/serializers.py: writable vs read-only fields, and saving through services."""

from decimal import Decimal as D

import pytest

from apps.catalog import serializers as s
from apps.catalog.models import Product

pytestmark = pytest.mark.django_db


class Request:
    def __init__(self, user):
        self.user = user


def writable(serializer):
    return {name for name, f in serializer.fields.items() if not f.read_only}


@pytest.mark.parametrize(
    "serializer,fields",
    [
        (s.UnitSerializer(), set()),
        (s.UnitCreateSerializer(), {"code", "name", "symbol", "allow_decimal", "decimal_places"}),
        (s.UnitUpdateSerializer(), {"name", "symbol", "allow_decimal", "decimal_places"}),
        (s.CategorySerializer(), set()),
        (s.CategoryCreateSerializer(), {"name", "sort_order"}),
        (s.CategoryUpdateSerializer(), {"name", "sort_order"}),
        (s.CategoryReorderSerializer(), {"ids"}),
        (s.ProductListSerializer(), set()),
        (s.ProductDetailSerializer(), set()),
        (
            s.ProductCreateSerializer(),
            {
                "name",
                "category",
                "unit",
                "retail_price",
                "wholesale_price",
                "sold_retail",
                "sold_wholesale",
                "pack_of",
                "pack_weight",
                "is_manufactured",
                "track_stock",
                "description",
            },
        ),
        (s.ScreenProductSerializer(), set()),
        (s.BulkPriceResultSerializer(), set()),
    ],
    ids=lambda v: type(v).__name__ if not isinstance(v, set) else "",
)
def test_writable_fields(serializer, fields):
    assert writable(serializer) == fields


def test_product_update_has_the_same_fields_as_create_but_all_optional():
    create, update = s.ProductCreateSerializer(), s.ProductUpdateSerializer()
    assert writable(update) == writable(create)
    assert not any(f.required for f in update.fields.values())


def test_code_and_is_active_are_read_only_on_products(owner_user, egg_puff):
    serializer = s.ProductUpdateSerializer(
        egg_puff,
        data={"code": "HACK", "is_active": False, "retail_price": "16.00"},
        partial=True,
        context={"request": Request(owner_user)},
    )
    assert serializer.is_valid(), serializer.errors
    serializer.save()
    egg_puff.refresh_from_db()
    assert (egg_puff.code, egg_puff.is_active, egg_puff.retail_price) == ("P0001", True, D("16.00"))
    assert serializer.data["warnings"] == []


def test_prices_have_at_most_two_decimals(owner_user, puffs, pcs):
    data = {"name": "X", "category": puffs.pk, "unit": pcs.pk, "retail_price": "1.005"}
    serializer = s.ProductCreateSerializer(data=data, context={"request": Request(owner_user)})
    assert not serializer.is_valid() and "retail_price" in serializer.errors


def test_create_reply_is_the_full_product_plus_warnings(owner_user, puffs, pcs):
    data = {
        "name": "X",
        "category": puffs.pk,
        "unit": pcs.pk,
        "retail_price": "10.00",
        "wholesale_price": "11.00",
    }
    serializer = s.ProductCreateSerializer(data=data, context={"request": Request(owner_user)})
    assert serializer.is_valid()
    serializer.save()
    reply = serializer.data
    assert set(reply) == set(s.ProductDetailSerializer().fields) | {"warnings"}
    assert reply["code"] == "P0001"
    assert [w["code"] for w in reply["warnings"]] == ["WHOLESALE_ABOVE_RETAIL"]


def test_detail_lists_packs_of_a_weighed_product(plum_cake, plum_500):
    data = s.ProductDetailSerializer(plum_cake).data
    assert [p["name"] for p in data["packs"]] == ["Plum Cake 500 g"]
    pack = s.ProductDetailSerializer(plum_500).data
    assert (pack["is_pack"], pack["pack_of_name"], pack["pack_weight"]) == (
        True,
        "Plum Cake",
        "0.500",
    )


def test_screen_product_price_follows_the_channel(tea_cake):
    retail = s.ScreenProductSerializer(tea_cake, context={"channel": "retail"}).data
    wholesale = s.ScreenProductSerializer(tea_cake, context={"channel": "wholesale"}).data
    assert (retail["price"], wholesale["price"]) == ("360.00", "320.00")
    assert retail["unit"]["allow_decimal"] is True


def test_bulk_result_serializer(owner_user, egg_puff):
    serializer = s.BulkPriceUpdateSerializer(
        data={"target": "retail", "mode": "percent", "value": "10", "rounding": "0.50"},
        context={"request": Request(owner_user)},
    )
    assert serializer.is_valid()
    serializer.save()
    assert serializer.data["changes"] == [
        {
            "product_id": egg_puff.pk,
            "code": "P0001",
            "name": "Egg Puff",
            "field": "retail_price",
            "old": "15.00",
            "new": "16.50",
        }
    ]
    assert Product.objects.get(pk=egg_puff.pk).retail_price == D("15.00")  # dry run by default
