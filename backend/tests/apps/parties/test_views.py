"""apps/parties/views.py: every customer endpoint over HTTP."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.parties.models import Customer
from tests.apps.parties.conftest import PLACE

pytestmark = pytest.mark.django_db
BASE = "/api/v1/customers"


@pytest.fixture
def api(client_as, owner_user):
    return client_as(owner_user)


def err(res):
    return res.data["error"]["code"]


def test_create_and_duplicate_phone_warning(api, hotel):
    res = api.post(
        f"{BASE}/",
        {"name": "Sagar Bakery", "phone": "+91 98450 12345", "credit_limit": "2000", **PLACE},
    )
    assert res.status_code == 201
    assert (res.data["code"], res.data["phone"], res.data["credit_status"]) == (
        "C0002",
        "9845012345",
        "OK",
    )
    assert [w["code"] for w in res.data["warnings"]] == ["POSSIBLE_DUPLICATE"]


def test_create_errors(api, hotel):
    res = api.post(f"{BASE}/", {"name": "hotel sagar", "phone": "9000000000", **PLACE})
    assert res.status_code == 400 and err(res) == "DUPLICATE_NAME"
    res = api.post(f"{BASE}/", {"name": "X", "phone": "12", **PLACE})
    assert res.status_code == 400 and err(res) == "INVALID_PHONE"


def test_create_with_gps_numbers(api):
    res = api.post(
        f"{BASE}/",
        {"name": "Hotel Sagar", "phone": "9845012345", "address": "12 MG Road",
         "latitude": 12.9755264, "longitude": 77.6069344},
        format="json",
    )  # fmt: skip
    assert res.status_code == 201 and res.data["warnings"] == []
    assert (res.data["latitude"], res.data["longitude"], res.data["map_url"]) == (
        "12.975526",
        "77.606934",
        "https://www.google.com/maps/search/?api=1&query=12.975526,77.606934",
    )


def test_create_with_a_map_link_outside_india_warns(api):
    res = api.post(
        f"{BASE}/",
        {"name": "Swapped", "phone": "9845012345", "address": "12 MG Road",
         "map_link": "https://www.google.com/maps/@77.606934,12.975526,17z"},
        format="json",
    )  # fmt: skip
    assert res.status_code == 201 and res.data["latitude"] == "77.606934"
    assert [w["code"] for w in res.data["warnings"]] == ["LOCATION_OUTSIDE_INDIA"]


@pytest.mark.parametrize(
    "data,code,field",
    [
        ({"address": "x"}, "VALIDATION_ERROR", "location"),
        (
            {"address": "", **{k: v for k, v in PLACE.items() if k != "address"}},
            "VALIDATION_ERROR",
            "address",
        ),  # fmt: skip
        ({"latitude": "12.9", "longitude": "77.6"}, "VALIDATION_ERROR", "address"),
        (
            {"address": "x", "map_link": "https://maps.app.goo.gl/AbC"},
            "MAP_LINK_NO_COORDINATES",
            "map_link",
        ),  # fmt: skip
        ({"address": "x", "latitude": "91", "longitude": "77"}, "INVALID_LOCATION", "location"),
        ({"address": "x", "latitude": "abc", "longitude": "77"}, "VALIDATION_ERROR", "latitude"),
    ],
)
def test_create_location_and_address_errors(api, data, code, field):
    res = api.post(f"{BASE}/", {"name": "New Hotel", "phone": "9000000000", **data}, format="json")
    assert res.status_code == 400 and err(res) == code
    assert field in res.data["error"]["details"]
    assert not Customer.objects.filter(name="New Hotel").exists()


def test_patch_location_and_it_cannot_be_cleared(api, hotel):
    res = api.patch(f"{BASE}/{hotel.pk}/", {"map_link": "12.976, 77.607"}, format="json")
    assert res.status_code == 200 and res.data["map_url"].endswith("query=12.976000,77.607000")
    res = api.patch(f"{BASE}/{hotel.pk}/", {"latitude": None, "longitude": None}, format="json")
    assert res.status_code == 400 and "location" in res.data["error"]["details"]
    res = api.patch(f"{BASE}/{hotel.pk}/", {"address": ""}, format="json")
    assert res.status_code == 400 and "address" in res.data["error"]["details"]


def test_list_hides_walk_in_unless_asked(api, hotel, walk_in):
    rows = api.get(f"{BASE}/").data["results"]
    assert [c["code"] for c in rows] == ["C0001"]
    assert rows[0]["map_url"].endswith("query=12.975526,77.606934") and rows[0]["address"]
    res = api.get(f"{BASE}/?include_walk_in=true&ordering=code")
    assert [c["code"] for c in res.data["results"]] == ["C0000", "C0001"]


def test_list_search_and_credit_status(api, hotel, tea_stall):
    assert [c["name"] for c in api.get(f"{BASE}/?search=98450").data["results"]] == ["Hotel Sagar"]
    res = api.get(f"{BASE}/?credit_status=CASH_CUSTOMER")
    assert [c["name"] for c in res.data["results"]] == ["Tea Stall"]


def test_retrieve_and_patch(api, hotel):
    assert api.get(f"{BASE}/{hotel.pk}/").data["credit"]["credit_limit"] == "5000.00"
    res = api.patch(f"{BASE}/{hotel.pk}/", {"address": "MG Road", "credit_limit": "1"})  # ignored
    assert res.status_code == 200 and (res.data["address"], res.data["credit_limit"]) == (
        "MG Road",
        "5000.00",
    )


def test_deactivate_activate_and_walk_in_protection(api, hotel, walk_in):
    assert api.post(f"{BASE}/{hotel.pk}/deactivate/").data["is_active"] is False
    assert api.post(f"{BASE}/{hotel.pk}/activate/").data["is_active"] is True
    res = api.post(f"{BASE}/{walk_in.pk}/deactivate/")
    assert res.status_code == 409 and err(res) == "WALK_IN_CUSTOMER"


def test_deactivate_refused_with_dues(api, hotel):
    Customer.objects.filter(pk=hotel.pk).update(outstanding_balance=500)
    res = api.post(f"{BASE}/{hotel.pk}/deactivate/")
    assert res.status_code == 409 and err(res) == "CUSTOMER_HAS_DUES"


def test_credit_status_and_change(api, hotel, walk_in):
    res = api.get(f"{BASE}/{hotel.pk}/credit/")
    assert (res.data["status"], res.data["available"], res.data["due_days"]) == ("OK", "5000.00", 1)
    res = api.patch(
        f"{BASE}/{hotel.pk}/credit/",
        {"credit_hold": True, "credit_hold_reason": "Paid late twice", "reason": "Late payments"},
    )
    assert res.status_code == 200 and res.data["status"] == "ON_HOLD" and res.data["warnings"] == []
    res = api.patch(f"{BASE}/{hotel.pk}/credit/", {"credit_limit": "8000"})
    assert res.status_code == 400 and "reason" in res.data["error"]["details"]
    assert err(api.get(f"{BASE}/{walk_in.pk}/credit/")) == "WALK_IN_CUSTOMER"


def test_walk_in_endpoint(api):
    res = api.get(f"{BASE}/walk-in/")
    assert (res.data["code"], res.data["is_walk_in"], res.data["credit"]) == ("C0000", True, None)


def test_export_template_and_import(api, hotel):
    res = api.get(f"{BASE}/export/?search=sagar")
    assert res["Content-Type"].startswith("text/csv") and b"Hotel Sagar" in res.content
    assert "customers-template" in api.get(f"{BASE}/import-template/")["Content-Disposition"]
    csv = SimpleUploadedFile(
        "c.csv",
        b"name,phone,address,latitude,longitude,credit_limit\n"
        b"Tea Stall,9900011122,Bus stand,12.308603,76.653155,1000\n",
    )
    res = api.post(f"{BASE}/import/", {"file": csv, "dry_run": "false"}, format="multipart")
    assert res.status_code == 200 and res.data["summary"]["create"] == 1
    assert Customer.objects.get(name="Tea Stall").code == "C0002"


def test_no_delete_no_put(api, hotel):
    assert api.delete(f"{BASE}/{hotel.pk}/").status_code == 405
    assert api.put(f"{BASE}/{hotel.pk}/", {}).status_code == 405
