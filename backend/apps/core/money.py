"""Money helpers. Money is always Decimal, never float (BACKEND_PLAN.md §4.1)."""

from decimal import ROUND_HALF_UP, Decimal

PAISA = Decimal("0.01")

# Steps a bulk price change may round to (BACKEND_PLAN.md → PRODUCTS P.6).
ROUNDING_STEPS = (Decimal("0.01"), Decimal("0.50"), Decimal("1"), Decimal("5"), Decimal("10"))


def to_decimal(value) -> Decimal:
    """Turn an int, str or Decimal into a Decimal (floats are refused: they lose paise)."""
    if isinstance(value, float):
        raise TypeError("Use Decimal or str for money, never float.")
    return value if isinstance(value, Decimal) else Decimal(str(value))


def q2(value) -> Decimal:
    """Round to the paisa, half up: 12.345 -> 12.35."""
    return to_decimal(value).quantize(PAISA, rounding=ROUND_HALF_UP)


def round_to_step(value, step) -> Decimal:
    """Round to the nearest multiple of `step`, half up, e.g. step 0.50:
    15.24 -> 15.00, 15.25 -> 15.50; step 5: 152.50 -> 155.00."""
    step = to_decimal(step)
    if step <= 0:
        raise ValueError("step must be positive")
    steps = (to_decimal(value) / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return q2(steps * step)
