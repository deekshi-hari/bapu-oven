"""apps/core/money.py: paisa rounding and rounding to a step (half up)."""

from decimal import Decimal as D

import pytest

from apps.core.money import q2, round_to_step


@pytest.mark.parametrize(
    "value,expected",
    [("12.345", "12.35"), ("12.344", "12.34"), ("7", "7.00"), (D("0.005"), "0.01")],
)
def test_q2_rounds_half_up(value, expected):
    assert q2(value) == D(expected)


@pytest.mark.parametrize(
    "value,step,expected",
    [
        ("12.60", "1", "13.00"),
        ("12.49", "1", "12.00"),
        ("12.50", "1", "13.00"),
        ("15.24", "0.50", "15.00"),
        ("15.25", "0.50", "15.50"),
        ("152.50", "5", "155.00"),
        ("441.00", "10", "440.00"),
        ("12.345", "0.01", "12.35"),
    ],
)
def test_round_to_step(value, step, expected):
    assert round_to_step(D(value), D(step)) == D(expected)


def test_floats_are_refused():
    with pytest.raises(TypeError):
        q2(12.5)


def test_step_must_be_positive():
    with pytest.raises(ValueError):
        round_to_step(D("1"), D("0"))
