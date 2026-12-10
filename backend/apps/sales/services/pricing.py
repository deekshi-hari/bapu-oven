"""
The bill arithmetic (BACKEND_PLAN.md → BILLING B.4). Every amount has exactly
2 decimals (rounded half up to the paisa only where a multiplication or a %
creates more); the total is **never** rounded to the rupee.

  1. line gross     = quantity × unit price
  2. line discount  = % of line gross, or ₹ (never more than the line gross)
  3. line net       = gross − line discount
  4. subtotal       = Σ line net
  5. bill discount  = % of subtotal, or ₹ (never more than the subtotal)
  6. grand total    = subtotal − bill discount
  7. bill-discount share per line ∝ line net (paise left over → largest line)
  8. discount %     = (line discounts + bill discount) ÷ Σ line gross × 100

Read only: nothing here saves anything.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from django.conf import settings

from apps.catalog.services import resolve_price
from apps.core.errors import DomainError
from apps.core.money import q2

from ..models import Channel, DiscountType

ZERO = Decimal("0.00")


@dataclass
class LinePricing:
    """One priced line. `problem` is set (and amounts are 0) when the product
    can't be sold on this bill any more (deactivated, wrong channel, bad quantity)."""

    item: object  # the CartItem (or None when pricing raw data)
    product: object
    quantity: Decimal
    discount_type: str
    discount_value: Decimal
    unit_price: Decimal | None = None
    gross: Decimal = ZERO
    discount_amount: Decimal = ZERO
    net: Decimal = ZERO
    bill_discount_share: Decimal = ZERO
    final_net: Decimal = ZERO
    discount_capped: bool = False
    problem: str | None = None
    problem_message: str = ""

    @property
    def available(self) -> bool:
        """True if the line can be billed as it is."""
        return self.problem is None


@dataclass
class CartPricing:
    """A fully priced cart (or bill)."""

    channel: str
    lines: list[LinePricing] = field(default_factory=list)
    subtotal_gross: Decimal = ZERO
    line_discount_total: Decimal = ZERO
    subtotal: Decimal = ZERO
    bill_discount_type: str = DiscountType.NONE
    bill_discount_value: Decimal = ZERO
    bill_discount_amount: Decimal = ZERO
    bill_discount_capped: bool = False
    discount_total: Decimal = ZERO
    grand_total: Decimal = ZERO
    discount_pct: Decimal = ZERO
    above_discount_limit: bool = False
    discount_limit_pct: Decimal = ZERO

    @property
    def unavailable(self) -> list[LinePricing]:
        """Lines that can't be billed (checkout refuses while there are any)."""
        return [line for line in self.lines if not line.available]

    @property
    def any_discount_capped(self) -> bool:
        """True if a ₹ discount is now larger than what it applies to."""
        return self.bill_discount_capped or any(line.discount_capped for line in self.lines)


def discount_amount(base: Decimal, discount_type: str, value: Decimal) -> tuple[Decimal, bool]:
    """The ₹ discount on `base`, and whether it had to be capped at `base`.

    PERCENT: base × value ÷ 100 (to the paisa). AMOUNT: value. NONE: 0.
    """
    if discount_type == DiscountType.PERCENT:
        amount = q2(base * Decimal(value) / 100)
    elif discount_type == DiscountType.AMOUNT:
        amount = q2(value)
    else:
        amount = ZERO
    if amount > base:
        return q2(base), True
    return amount, False


def split_bill_discount(nets: list[Decimal], discount: Decimal) -> list[Decimal]:
    """Share a bill discount across lines in proportion to their nets.

    Each share is rounded to the paisa; whatever is left over (a few paise,
    positive or negative) goes to the largest line, so the shares always add
    up exactly to `discount`.
    """
    total = sum(nets, ZERO)
    if not nets or discount == 0 or total == 0:
        return [ZERO for _ in nets]
    shares = [q2(discount * net / total) for net in nets]
    largest = max(range(len(nets)), key=lambda i: nets[i])
    shares[largest] += discount - sum(shares, ZERO)
    return shares


def discount_pct(discount_total: Decimal, subtotal_gross: Decimal) -> Decimal:
    """Total discount as % of the bill before discounts (2 decimals), for display."""
    if subtotal_gross <= 0:
        return ZERO
    return q2(discount_total * 100 / subtotal_gross)


def is_above_limit(discount_total: Decimal, subtotal_gross: Decimal) -> bool:
    """True if the discount is above MAX_DISCOUNT_PCT (exact comparison, not the
    rounded %): 2.00 % is allowed, 2.01 % is not."""
    if subtotal_gross <= 0:
        return False
    return discount_total * 100 > subtotal_gross * Decimal(settings.MAX_DISCOUNT_PCT)


def _price_line(customer, line: LinePricing) -> LinePricing:
    """Price one line with the product's current price for `customer`, or mark
    why it can't be billed."""
    try:
        quote = resolve_price(customer, line.product)
    except DomainError as exc:
        line.problem, line.problem_message = exc.code, exc.message
        return line
    quantity_error = line.product.unit.quantity_error(line.quantity)
    if quantity_error:
        line.problem, line.problem_message = "INVALID_QUANTITY", quantity_error
        return line
    line.unit_price = quote.price
    line.gross = q2(line.quantity * quote.price)
    line.discount_amount, line.discount_capped = discount_amount(
        line.gross, line.discount_type, line.discount_value
    )
    line.net = line.gross - line.discount_amount
    return line


def price(
    customer, lines: list[LinePricing], bill_discount_type, bill_discount_value
) -> CartPricing:
    """Apply B.4 to `lines` for `customer` (walk-in → retail prices, wholesale →
    wholesale prices) and return the totals. Unavailable lines are listed but
    left out of every total."""
    channel = Channel.RETAIL if customer.is_walk_in else Channel.WHOLESALE
    priced = [_price_line(customer, line) for line in lines]
    billable = [line for line in priced if line.available]

    result = CartPricing(channel=channel, lines=priced)
    result.subtotal_gross = sum((line.gross for line in billable), ZERO)
    result.line_discount_total = sum((line.discount_amount for line in billable), ZERO)
    result.subtotal = result.subtotal_gross - result.line_discount_total
    result.bill_discount_type = bill_discount_type
    result.bill_discount_value = Decimal(bill_discount_value)
    result.bill_discount_amount, result.bill_discount_capped = discount_amount(
        result.subtotal, bill_discount_type, bill_discount_value
    )
    for line, share in zip(
        billable,
        split_bill_discount([line.net for line in billable], result.bill_discount_amount),
        strict=True,
    ):
        line.bill_discount_share = share
        line.final_net = line.net - share
    result.discount_total = result.line_discount_total + result.bill_discount_amount
    result.grand_total = result.subtotal - result.bill_discount_amount
    result.discount_pct = discount_pct(result.discount_total, result.subtotal_gross)
    result.above_discount_limit = is_above_limit(result.discount_total, result.subtotal_gross)
    result.discount_limit_pct = Decimal(settings.MAX_DISCOUNT_PCT)
    return result


def price_cart(cart) -> CartPricing:
    """Price a cart with the current prices of its customer's channel."""
    items = list(cart.items.select_related("product__unit", "product__pack_of"))
    lines = [
        LinePricing(
            item=item,
            product=item.product,
            quantity=item.quantity,
            discount_type=item.discount_type,
            discount_value=item.discount_value,
        )
        for item in items
    ]
    return price(cart.customer, lines, cart.bill_discount_type, cart.bill_discount_value)
