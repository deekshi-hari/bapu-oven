"""apps/sales/management/commands/check_outstanding.py."""

import io
from decimal import Decimal as D

import pytest
from django.core.management import call_command

from apps.parties.models import Customer
from tests.apps.sales.conftest import make_bill

pytestmark = pytest.mark.django_db


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    call_command("check_outstanding", *args, stdout=out, stderr=err)
    return out.getvalue()


def test_all_good(owner_user, hotel, egg_puff):
    make_bill(owner_user, [(egg_puff, 10)], customer=hotel, payment_status="CREDIT")
    assert "match" in run()


def test_reports_then_fixes(owner_user, hotel, egg_puff):
    make_bill(owner_user, [(egg_puff, 10)], customer=hotel, payment_status="CREDIT")
    Customer.objects.filter(pk=hotel.pk).update(outstanding_balance=D("5"))
    with pytest.raises(SystemExit) as exc:
        run()
    assert exc.value.code == 1
    assert "C0001: cached ₹5.00 but bills say ₹120.00 → fixed" in run("--fix")
    assert Customer.objects.get(pk=hotel.pk).outstanding_balance == D("120.00")
