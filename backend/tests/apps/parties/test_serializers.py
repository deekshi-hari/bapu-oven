"""apps/parties/serializers.py: writable vs read-only fields, and saving through services."""

from decimal import Decimal as D

import pytest

from apps.parties import serializers as s

pytestmark = pytest.mark.django_db


class Request:
    def __init__(self, user):
        self.user = user


def writable(serializer):
    return {name for name, f in serializer.fields.items() if not f.read_only}


@pytest.mark.parametrize(
    "serializer,fields",
    [
        (s.CustomerListSerializer(), set()),
        (s.CustomerDetailSerializer(), set()),
        (s.CreditStatusSerializer(), set()),
        (
            s.CustomerCreateSerializer(),
            {
                "name",
                "phone",
                "contact_person",
                "alt_phone",
                "address",
                "notes",
                "credit_limit",
                "latitude",
                "longitude",
                "map_link",
            },  # fmt: skip
        ),
        (
            s.CustomerUpdateSerializer(),
            {
                "name",
                "contact_person",
                "phone",
                "alt_phone",
                "address",
                "notes",
                "latitude",
                "longitude",
                "map_link",
            },  # fmt: skip
        ),
        (
            s.CreditSettingsSerializer(),
            {"reason", "credit_limit", "credit_hold", "credit_hold_reason"},
        ),
    ],
    ids=lambda v: type(v).__name__ if not isinstance(v, set) else "",
)
def test_writable_fields(serializer, fields):
    assert writable(serializer) == fields


def test_credit_fields_are_read_only_on_a_normal_edit(owner_user, hotel):
    serializer = s.CustomerUpdateSerializer(
        hotel,
        data={"credit_limit": "99999", "credit_hold": True, "code": "X", "address": "MG Road"},
        partial=True,
        context={"request": Request(owner_user)},
    )
    assert serializer.is_valid()
    serializer.save()
    hotel.refresh_from_db()
    assert (hotel.credit_limit, hotel.credit_hold, hotel.code, hotel.address) == (
        D("5000"),
        False,
        "C0001",
        "MG Road",
    )


def test_create_accepts_gps_precision_and_the_service_rounds(owner_user):
    serializer = s.CustomerCreateSerializer(
        data={
            "name": "Hotel Sagar",
            "phone": "9845012345",
            "address": "MG Road",
            "latitude": 12.975526412345678,  # a phone's GPS reading
            "longitude": "77.60693449999999",
        },
        context={"request": Request(owner_user)},
    )
    assert serializer.is_valid(), serializer.errors
    customer = serializer.save()
    assert (customer.latitude, customer.longitude) == (D("12.975526"), D("77.606934"))
    assert serializer.data["map_url"].endswith("query=12.975526,77.606934")


@pytest.mark.parametrize(
    "data,field",
    [({"address": "x"}, "phone"), ({"phone": "9845012345"}, "address"), ({}, "name")],
)
def test_create_needs_name_phone_and_address(data, field):
    serializer = s.CustomerCreateSerializer(
        data={"name": "Hotel", **data} if field != "name" else data
    )
    assert not serializer.is_valid() and field in serializer.errors


def test_list_and_detail_show_the_location(hotel, walk_in):
    row = s.CustomerListSerializer(hotel).data
    assert (row["address"], row["latitude"], row["longitude"]) == (
        "12 MG Road, Bengaluru",
        "12.975526",
        "77.606934",
    )
    assert row["map_url"] == "https://www.google.com/maps/search/?api=1&query=12.975526,77.606934"
    walk = s.CustomerDetailSerializer(walk_in).data
    assert (walk["address"], walk["latitude"], walk["longitude"], walk["map_url"]) == (
        "",
        None,
        None,
        None,
    )


def test_detail_includes_credit_for_wholesale_and_null_for_walk_in(hotel, walk_in):
    assert s.CustomerDetailSerializer(hotel).data["credit"]["status"] == "OK"
    walk = s.CustomerDetailSerializer(walk_in).data
    assert walk["credit"] is None and walk["credit_status"] is None


def test_credit_settings_reply_is_the_status_plus_warnings(owner_user, hotel):
    serializer = s.CreditSettingsSerializer(
        hotel,
        data={"credit_limit": "0", "reason": "Cash only from now"},
        context={"request": Request(owner_user)},
    )
    assert serializer.is_valid()
    serializer.save()
    assert serializer.data["status"] == "CASH_CUSTOMER" and serializer.data["warnings"] == []
