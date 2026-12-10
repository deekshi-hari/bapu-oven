"""Sample customers used by the parties tests.

Every wholesale customer needs a text address and a map location (Feature 4):
pass `**PLACE` (or your own address/latitude/longitude) when creating one.
"""

from decimal import Decimal

import pytest

from apps.parties import services

# Hotel Sagar, MG Road, Bengaluru.
PLACE = {"address": "12 MG Road, Bengaluru", "latitude": "12.975526", "longitude": "77.606934"}
# Sri Krishna Tea Stall, bus stand, Mysuru.
STALL_PLACE = {"address": "Bus stand, Mysuru", "latitude": "12.308603", "longitude": "76.653155"}


@pytest.fixture
def walk_in(db):
    return services.get_walk_in_customer()


@pytest.fixture
def hotel(owner_user):
    """Hotel Sagar: wholesale customer with a ₹5,000 credit limit."""
    customer, _ = services.create_customer(
        owner_user,
        name="Hotel Sagar",
        phone="9845012345",
        contact_person="Ramesh",
        credit_limit=Decimal("5000.00"),
        **PLACE,
    )
    return customer


@pytest.fixture
def tea_stall(owner_user):
    """A cash customer (credit limit 0)."""
    customer, _ = services.create_customer(
        owner_user, name="Tea Stall", phone="9900011122", **STALL_PLACE
    )
    return customer
