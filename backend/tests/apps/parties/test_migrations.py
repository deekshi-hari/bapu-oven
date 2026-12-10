"""apps/parties/migrations/0003: the check that stops the migration when a
wholesale customer has no address or map location (CUSTOMER ACCOUNT A.4)."""

import importlib

import pytest
from django.apps import apps
from django.db import connection

from apps.parties.models import Customer
from tests.apps.parties.conftest import PLACE

pytestmark = pytest.mark.django_db

migration = importlib.import_module("apps.parties.migrations.0003_customer_map_location")


def _old_style_customer(**fields):
    """A customer as the old code allowed (no address/location): the database
    checks are switched off just for this insert."""
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA ignore_check_constraints = ON")
    try:
        Customer.objects.create(**fields)
    finally:
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA ignore_check_constraints = OFF")


def test_passes_when_every_wholesale_customer_has_both():
    Customer.objects.create(code="C0001", name="Hotel Sagar", **PLACE)
    migration.check_existing_customers(apps, None)  # the walk-in customer is exempt


def test_stops_and_names_the_customers_to_fix():
    Customer.objects.create(code="C0001", name="Hotel Sagar", **PLACE)
    _old_style_customer(code="C0002", name="Tea Stall", address="Bus stand")
    _old_style_customer(code="C0003", name="Bakery Mart", latitude=12.9, longitude=77.6)
    with pytest.raises(RuntimeError) as exc:
        migration.check_existing_customers(apps, None)
    assert "C0002 Tea Stall" in str(exc.value) and "C0003 Bakery Mart" in str(exc.value)
    assert "Hotel Sagar" not in str(exc.value)
