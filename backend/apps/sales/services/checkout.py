"""
Checkout: turn a cart into a finalized, numbered bill (BACKEND_PLAN.md → BILLING B.9).

Everything happens in one transaction: checks, the gap-free number, the bill
and its lines (with customer and product details copied), the customer's
outstanding balance, closing the cart and the audit entries. If anything
fails, nothing is saved and the number is given back.
"""

from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.audit import actions
from apps.audit.services import log_event
from apps.core.errors import DomainError, bad_request, field_errors
from apps.parties.models import Customer
from apps.parties.services import check_credit, due_date_for

from ..models import (
    Cart,
    CartStatus,
    Channel,
    Invoice,
    InvoiceLine,
    PaymentMode,
    PaymentStatus,
    Series,
)
from .carts import CartClosed, check_discount_limit, require_channel_permission, unavailable_items
from .numbering import next_document_number
from .pricing import CartPricing, price_cart


class CreditWarningsNotAcknowledged(DomainError):
    """A credit bill has warnings the cashier hasn't acknowledged yet. Not a
    refusal: show `details.warnings`, and if the cashier goes ahead, send the
    checkout again with their codes in `acknowledged_warnings`."""

    code = "CREDIT_WARNINGS_NOT_ACKNOWLEDGED"
    status_code = 409
    default_message = "Show the credit warnings to the cashier and let them decide."


def _conflict(code: str, message: str, **details) -> DomainError:
    """A 409 DomainError."""
    return DomainError(message, code=code, details=details)


def _check_payment(cart: Cart, pricing: CartPricing, payment_status, payment_mode, amount_tendered):
    """Validate the payment part of a checkout; returns (mode, tendered, change).

    * walk-in → must be PAID (409 WALK_IN_MUST_PAY);
    * PAID → exactly one mode, CASH or UPI, for the full amount (400 PAYMENT_MODE_REQUIRED);
    * CREDIT → no payment mode, no amount tendered;
    * amount_tendered only for CASH, and it must cover the total (400 NOT_ENOUGH_TENDERED).
    """
    if payment_status not in PaymentStatus.values:
        raise field_errors({"payment_status": ["Use PAID or CREDIT."]})
    if cart.customer.is_walk_in and payment_status != PaymentStatus.PAID:
        raise _conflict("WALK_IN_MUST_PAY", "Walk-in bills are paid in full by cash or UPI.")
    if payment_status == PaymentStatus.CREDIT:
        if payment_mode or amount_tendered not in (None, ""):
            raise field_errors(
                {"payment_mode": ["A credit bill has no payment mode or cash given."]}
            )
        return None, None, None
    if payment_mode not in PaymentMode.values:
        raise bad_request(
            "PAYMENT_MODE_REQUIRED",
            "Choose how the bill is paid: CASH or UPI (the full amount).",
            {"payment_mode": ["Use CASH or UPI."]},
        )
    if amount_tendered in (None, ""):
        return payment_mode, None, None
    if payment_mode != PaymentMode.CASH:
        raise field_errors({"amount_tendered": ["Only for cash payments."]})
    try:
        tendered = Decimal(str(amount_tendered))
    except (InvalidOperation, ValueError) as exc:
        raise field_errors({"amount_tendered": ["Enter an amount."]}) from exc
    if tendered != tendered.quantize(Decimal("0.01")):
        raise field_errors({"amount_tendered": ["Use at most 2 decimals."]})
    if tendered < pricing.grand_total:
        raise bad_request(
            "NOT_ENOUGH_TENDERED",
            f"₹{tendered} doesn't cover the bill of ₹{pricing.grand_total} (no part payments).",
            {"amount_tendered": [f"At least ₹{pricing.grand_total}."]},
        )
    return payment_mode, tendered, tendered - pricing.grand_total


@transaction.atomic
def checkout(
    actor,
    cart: Cart,
    *,
    payment_status: str,
    payment_mode: str | None = None,
    amount_tendered=None,
    acknowledged_warnings=(),
) -> tuple[Invoice, bool]:
    """Finalize a cart into a bill; returns (invoice, created).

    Checks, in order (the first failure answers; nothing is saved):
      1. cart already checked out → return its bill (created=False; safe to retry);
         discarded → 409 CART_CLOSED;
      2. the actor may bill this customer (counter_bill / wholesale_invoice);
      3. at least one item (400 CART_EMPTY);
      4. every item still sellable with a valid quantity (409 CART_HAS_UNAVAILABLE_ITEMS);
      5. no ₹ discount larger than what it applies to (400 DISCOUNT_TOO_LARGE);
      6. customer active (409 CUSTOMER_INACTIVE);
      7. discount ≤ 2 % unless the actor has sales.discount_above_limit (403);
      8. payment rules (`_check_payment`);
      9. CREDIT: every credit warning that needs acknowledging is in
         `acknowledged_warnings` (409 CREDIT_WARNINGS_NOT_ACKNOWLEDGED, listing
         them; never a refusal: the cashier decides).
    Then: take the next CB / WS number for today's financial year, save the bill
    and its lines with customer and product details copied, add a credit bill
    to the customer's outstanding, close the cart.
    Audit: invoice.finalized; credit.warnings_acknowledged when warnings were accepted.
    """
    cart = Cart.objects.select_for_update().select_related("customer").get(pk=cart.pk)
    require_channel_permission(actor, cart.customer)
    if cart.status == CartStatus.CHECKED_OUT:
        return cart.invoice, False
    if cart.status == CartStatus.DISCARDED:
        raise CartClosed(details={"status": cart.status})
    if not cart.items.exists():
        raise bad_request("CART_EMPTY", "Add at least one item before checking out.")

    pricing = price_cart(cart)
    if pricing.unavailable:
        raise _conflict(
            "CART_HAS_UNAVAILABLE_ITEMS",
            "Some items can't be billed any more. Remove or change them.",
            items=unavailable_items(pricing),
        )
    if pricing.any_discount_capped:
        raise bad_request(
            "DISCOUNT_TOO_LARGE",
            "A ₹ discount is now larger than what it applies to. Lower it and try again.",
        )
    customer = cart.customer
    if not customer.is_active:
        raise _conflict("CUSTOMER_INACTIVE", f"{customer.name} is deactivated.")
    check_discount_limit(actor, pricing)
    mode, tendered, change = _check_payment(
        cart, pricing, payment_status, payment_mode, amount_tendered
    )

    warnings, acknowledged = [], []
    if payment_status == PaymentStatus.CREDIT:
        warnings = check_credit(customer, pricing.grand_total)
        needed = [w for w in warnings if w["requires_acknowledgement"]]
        given = set(acknowledged_warnings or [])
        missing = [w["code"] for w in needed if w["code"] not in given]
        if missing:
            raise CreditWarningsNotAcknowledged(details={"warnings": warnings, "missing": missing})
        acknowledged = [w["code"] for w in needed]

    today = timezone.localdate()
    series = Series.COUNTER_BILL if customer.is_walk_in else Series.WHOLESALE_BILL
    number = next_document_number(series, today)
    invoice = Invoice.objects.create(
        number=number.number,
        series=series,
        fy_start_year=number.fy_start_year,
        sequence=number.sequence,
        invoice_date=today,
        channel=Channel.RETAIL if customer.is_walk_in else Channel.WHOLESALE,
        customer=customer,
        customer_code=customer.code,
        customer_name=customer.name,
        customer_phone=customer.phone,
        customer_address=customer.address,
        subtotal_gross=pricing.subtotal_gross,
        line_discount_total=pricing.line_discount_total,
        bill_discount_type=pricing.bill_discount_type,
        bill_discount_value=pricing.bill_discount_value,
        bill_discount_amount=pricing.bill_discount_amount,
        discount_total=pricing.discount_total,
        grand_total=pricing.grand_total,
        discount_pct=pricing.discount_pct,
        payment_status=payment_status,
        payment_mode=mode,
        paid_on=today if payment_status == PaymentStatus.PAID else None,
        payment_updated_by=actor,
        payment_updated_at=timezone.now(),
        due_date=due_date_for(today) if payment_status == PaymentStatus.CREDIT else None,
        amount_tendered=tendered,
        change_returned=change,
        acknowledged_warnings=acknowledged,
        note=cart.note,
        finalized_by=actor,
        cart=cart,
        created_by=actor,
    )
    for line_no, line in enumerate(pricing.lines, start=1):
        product = line.product
        InvoiceLine.objects.create(
            invoice=invoice,
            line_no=line_no,
            product=product,
            product_code=product.code,
            product_name=product.name,
            unit_code=product.unit.code,
            unit_symbol=product.unit.symbol,
            pack_of=product.pack_of,
            pack_weight=product.pack_weight,
            quantity=line.quantity,
            unit_price=line.unit_price,
            gross_amount=line.gross,
            discount_type=line.discount_type,
            discount_value=line.discount_value,
            discount_amount=line.discount_amount,
            bill_discount_share=line.bill_discount_share,
            net_amount=line.final_net,
            created_by=actor,
        )

    if payment_status == PaymentStatus.CREDIT:
        Customer.objects.filter(pk=customer.pk).update(
            outstanding_balance=F("outstanding_balance") + pricing.grand_total
        )
    cart.status = CartStatus.CHECKED_OUT
    cart.checked_out_at = timezone.now()
    cart.save(update_fields=["status", "checked_out_at", "updated_at"])

    log_event(
        actions.INVOICE_FINALIZED,
        actor=actor,
        target=invoice,
        metadata={
            "number": invoice.number,
            "grand_total": str(invoice.grand_total),
            "payment_status": payment_status,
            "payment_mode": mode,
            "discount_pct": str(pricing.discount_pct),
            "discount_above_limit": pricing.above_discount_limit,
            "cart": str(cart.pk),
            "lines": len(pricing.lines),
        },
    )
    if acknowledged:
        log_event(
            actions.CREDIT_WARNINGS_ACKNOWLEDGED,
            actor=actor,
            target=invoice,
            metadata={"customer": customer.code, "warnings": warnings},
        )
    return invoice, True
