"""apps/core/models.py: automatic-code counters and the "never delete" base."""

import pytest
from django.db import transaction

from apps.catalog.models import Unit
from apps.core.models import Counter, DeleteNotAllowed

pytestmark = pytest.mark.django_db


def test_counter_counts_up_per_name():
    assert [Counter.next_number("a") for _ in range(3)] == [1, 2, 3]
    assert Counter.next_number("b") == 1


def test_counter_number_is_given_back_when_the_transaction_fails():
    Counter.next_number("product")
    with pytest.raises(RuntimeError), transaction.atomic():
        Counter.next_number("product")
        raise RuntimeError("save failed")
    assert Counter.next_number("product") == 2  # no gap


def test_records_can_never_be_deleted():
    unit = Unit.objects.get(code="PCS")
    with pytest.raises(DeleteNotAllowed):
        unit.delete()
    with pytest.raises(DeleteNotAllowed):
        Unit.objects.all().delete()
    assert Unit.objects.filter(code="PCS").exists()
