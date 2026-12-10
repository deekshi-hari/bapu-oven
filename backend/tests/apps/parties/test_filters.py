"""apps/parties/filters.py: customer list filters, incl. the credit status."""

from decimal import Decimal as D

import pytest

from apps.parties import services
from apps.parties.filters import CustomerFilter
from apps.parties.models import Customer
from tests.apps.parties.conftest import PLACE

pytestmark = pytest.mark.django_db


def names(params):
    return sorted(
        c.name
        for c in CustomerFilter(params, queryset=Customer.objects.filter(is_walk_in=False)).qs
    )


def test_credit_status_filter(owner_user, hotel, tea_stall):
    near, _ = services.create_customer(
        owner_user, name="Busy Hotel", phone="9000000009", credit_limit=D("1000"), **PLACE
    )
    Customer.objects.filter(pk=near.pk).update(outstanding_balance=D("900"))
    services.update_credit_settings(
        owner_user, hotel, credit_hold=True, credit_hold_reason="Late", reason="late"
    )
    assert names({"credit_status": "ON_HOLD"}) == ["Hotel Sagar"]
    assert names({"credit_status": "NEAR_LIMIT"}) == ["Busy Hotel"]
    assert names({"credit_status": "CASH_CUSTOMER"}) == ["Tea Stall"]
    assert names({"credit_hold": "false"}) == ["Busy Hotel", "Tea Stall"]


def test_is_active_filter(owner_user, hotel, tea_stall):
    services.set_customer_active(owner_user, tea_stall, False)
    assert names({"is_active": "true"}) == ["Hotel Sagar"]
