"""apps/sales/services/outstanding.py: outstanding and overdue amounts, the
Feature 2 credit hook, and the cache check."""

from datetime import date
from decimal import Decimal as D

import pytest
from freezegun import freeze_time

from apps.audit import actions
from apps.audit.models import AuditLog
from apps.parties.models import Customer
from apps.parties.services import check_credit, credit_status, get_credit_figures
from apps.sales.services import invoices, outstanding

pytestmark = pytest.mark.django_db


@pytest.fixture
def history(owner_user, cashier_user, bill_factory, hotel, tea_stall, egg_puff, tea_cake):
    """Hotel: ₹120 (20 Nov, overdue on the 22nd), ₹960 (22 Nov, due 23rd).
    Tea stall: ₹24 (21 Nov, due the 22nd, so not yet overdue on the 22nd).
    Plus bills that don't count (paid, cancelled, walk-in)."""
    with freeze_time("2026-11-20 10:00:00+05:30"):
        bill_factory([(egg_puff, 10)], customer=hotel, payment_status="CREDIT")
        paid = bill_factory([(egg_puff, 5)], customer=hotel, payment_status="CREDIT")
        invoices.mark_paid(cashier_user, paid, payment_mode="CASH")
        cancelled = bill_factory([(egg_puff, 7)], customer=hotel, payment_status="CREDIT")
        invoices.cancel_invoice(owner_user, cancelled, reason="Duplicate")
        bill_factory([(egg_puff, 3)])  # walk-in, paid
    with freeze_time("2026-11-21 10:00:00+05:30"):
        bill_factory([(egg_puff, 2)], customer=tea_stall, payment_status="CREDIT")  # ₹24
    with freeze_time("2026-11-22 10:00:00+05:30"):
        bill_factory([(tea_cake, 3)], customer=hotel, payment_status="CREDIT")  # ₹960
    return hotel, tea_stall


@freeze_time("2026-11-22 18:00:00+05:30")
def test_summary(history):
    summary = outstanding.outstanding_summary()
    assert summary["as_of"] == date(2026, 11, 22)
    assert (summary["total_outstanding"], summary["total_overdue"]) == (D("1104.00"), D("120.00"))
    rows = [
        (
            c["name"],
            c["outstanding"],
            c["unpaid_bills"],
            c["overdue"],
            c["overdue_bills"],
            c["oldest_due_date"],
        )
        for c in summary["customers"]
    ]
    assert rows == [
        ("Hotel Sagar", D("1080.00"), 2, D("120.00"), 1, date(2026, 11, 21)),
        ("Tea Stall", D("24.00"), 1, D("0.00"), 0, date(2026, 11, 22)),
    ]


@freeze_time("2026-11-22 18:00:00+05:30")
def test_one_customer(history):
    hotel, _ = history
    result = outstanding.customer_outstanding(hotel)
    assert (result["outstanding"], result["overdue"], result["unpaid_bills"]) == (
        D("1080.00"),
        D("120.00"),
        2,
    )
    assert [b.grand_total for b in result["invoices"]] == [D("120.00"), D("960.00")]  # oldest first


def test_not_overdue_on_the_due_date_itself(bill_factory, hotel, egg_puff):
    with freeze_time("2026-11-20 10:00:00+05:30"):
        bill_factory([(egg_puff, 1)], customer=hotel, payment_status="CREDIT")
    with freeze_time("2026-11-21 23:00:00+05:30"):  # due today: not yet overdue
        assert get_credit_figures(hotel).overdue == 0
    with freeze_time("2026-11-22 00:30:00+05:30"):
        assert get_credit_figures(hotel).overdue == D("12.00")


@freeze_time("2026-11-22 18:00:00+05:30")
def test_feature_2_credit_status_uses_real_figures(history):
    hotel, _ = history
    hotel = Customer.objects.get(pk=hotel.pk)
    status = credit_status(hotel)
    assert (
        status["status"],
        status["outstanding"],
        status["overdue"],
        status["overdue_bills"],
    ) == ("OVERDUE", D("1080.00"), D("120.00"), 1)
    assert status["oldest_overdue_date"] == date(2026, 11, 21)
    assert [w["code"] for w in check_credit(hotel, D("100"))] == ["CREDIT_OVERDUE"]


def test_feature_2_deactivation_refused_while_owing(owner_user, bill_factory, hotel, egg_puff):
    from apps.core.errors import DomainError
    from apps.parties.services import set_customer_active

    bill_factory([(egg_puff, 1)], customer=hotel, payment_status="CREDIT")
    with pytest.raises(DomainError) as exc:
        set_customer_active(owner_user, Customer.objects.get(pk=hotel.pk), False)
    assert exc.value.code == "CUSTOMER_HAS_DUES"


def test_recompute_finds_and_fixes_a_wrong_cache(owner_user, history):
    hotel, _ = history
    assert outstanding.recompute_outstanding() == []
    Customer.objects.filter(pk=hotel.pk).update(outstanding_balance=D("1.00"))
    found = outstanding.recompute_outstanding()
    assert [(d["code"], d["cached"], d["actual"]) for d in found] == [
        ("C0001", D("1.00"), D("1080.00"))
    ]
    assert Customer.objects.get(pk=hotel.pk).outstanding_balance == D("1.00")  # report only
    outstanding.recompute_outstanding(fix=True, actor=owner_user)
    assert Customer.objects.get(pk=hotel.pk).outstanding_balance == D("1080.00")
    entry = AuditLog.objects.get(action=actions.CUSTOMER_OUTSTANDING_RECOMPUTED)
    assert entry.changes == {"outstanding_balance": ["1.00", "1080.00"]}
    assert outstanding.recompute_outstanding() == []


def test_nothing_owed_nothing_listed(db):
    summary = outstanding.outstanding_summary()
    assert summary["customers"] == [] and summary["total_outstanding"] == 0


def test_recompute_one_customer_only(history):
    hotel, tea_stall = history
    Customer.objects.filter(pk__in=[hotel.pk, tea_stall.pk]).update(outstanding_balance=D("1.00"))
    found = outstanding.recompute_outstanding(customer=tea_stall, fix=True)
    assert [d["code"] for d in found] == [tea_stall.code]
    assert Customer.objects.get(pk=hotel.pk).outstanding_balance == D("1.00")  # untouched
