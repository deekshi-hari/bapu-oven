"""apps/parties/models.py: the seeded walk-in customer and database safety nets."""

from decimal import Decimal as D

import pytest
from django.db import IntegrityError, transaction

from apps.core.models import DeleteNotAllowed
from apps.parties.models import Customer
from tests.apps.parties.conftest import PLACE

pytestmark = pytest.mark.django_db


def test_walk_in_customer_is_seeded():
    walk_in = Customer.objects.get(is_walk_in=True)
    assert (walk_in.code, walk_in.name, walk_in.credit_limit) == ("C0000", "Walk-in Customer", 0)


def test_only_one_walk_in_customer():
    with pytest.raises(IntegrityError), transaction.atomic():
        Customer.objects.create(code="C9999", name="Another walk-in", is_walk_in=True)


def test_walk_in_can_never_have_credit_in_the_database():
    with pytest.raises(IntegrityError), transaction.atomic():
        Customer.objects.filter(is_walk_in=True).update(credit_limit=100)


def test_wholesale_names_unique_ignoring_case():
    Customer.objects.create(code="C0001", name="Hotel Sagar", phone="9845012345", **PLACE)
    with pytest.raises(IntegrityError), transaction.atomic():
        Customer.objects.create(code="C0002", name="HOTEL SAGAR", phone="9845012345", **PLACE)


# --- address and map location (Feature 4): checked by the database too ---
@pytest.mark.parametrize(
    "fields",
    [
        {"address": ""},
        {"latitude": None, "longitude": None},
        {"latitude": None},
        {"longitude": None},
        {"latitude": D("90.5")},
        {"latitude": D("-91")},
        {"longitude": D("180.1")},
        {"longitude": D("-181")},
    ],
)
def test_database_refuses_a_wholesale_customer_without_a_valid_location(fields):
    with pytest.raises(IntegrityError), transaction.atomic():
        Customer.objects.create(code="C0001", name="Hotel Sagar", **{**PLACE, **fields})


def test_database_refuses_clearing_the_location_bypassing_the_services():
    Customer.objects.create(code="C0001", name="Hotel Sagar", **PLACE)
    with pytest.raises(IntegrityError), transaction.atomic():
        Customer.objects.filter(code="C0001").update(latitude=None, longitude=None)
    with pytest.raises(IntegrityError), transaction.atomic():
        Customer.objects.filter(code="C0001").update(address="")


def test_walk_in_can_never_have_a_location_in_the_database():
    with pytest.raises(IntegrityError), transaction.atomic():
        Customer.objects.filter(is_walk_in=True).update(latitude=D("12.9"), longitude=D("77.6"))


def test_location_is_stored_with_6_decimals():
    Customer.objects.create(code="C0001", name="Hotel Sagar", **PLACE)
    stored = Customer.objects.get(code="C0001")
    assert (stored.latitude, stored.longitude) == (D("12.975526"), D("77.606934"))


def test_customers_are_never_deleted():
    with pytest.raises(DeleteNotAllowed):
        Customer.objects.get(is_walk_in=True).delete()
