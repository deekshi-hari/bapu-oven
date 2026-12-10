"""
Carts: a bill being made (BACKEND_PLAN.md → BILLING B.7, B.8).

A cart is a draft: it has no number and can be changed freely while OPEN or
HELD. Its customer decides the prices (walk-in → retail, wholesale →
wholesale) and which permission is needed:
  walk-in customer   → sales.counter_bill
  wholesale customer → sales.wholesale_invoice
Carts are not audited (they are drafts); the bill made from one is.
"""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.accounts.services import require_permission
from apps.catalog.services import resolve_price
from apps.core.errors import DomainError, bad_request, field_errors
from apps.core.money import q2
from apps.parties.services import check_credit, get_walk_in_customer

from ..models import Cart, CartItem, CartStatus, DiscountType
from .pricing import CartPricing, price_cart

COUNTER_BILL = "sales.counter_bill"
WHOLESALE_INVOICE = "sales.wholesale_invoice"
DISCOUNT_ABOVE_LIMIT = "sales.discount_above_limit"
CART_EDITABLE_FIELDS = (
    "customer",
    "label",
    "note",
    "status",
    "bill_discount_type",
    "bill_discount_value",
)
ITEM_EDITABLE_FIELDS = ("quantity", "discount_type", "discount_value")


# ===========================================================================
# Errors
# ===========================================================================
class CartClosed(DomainError):
    """The cart was checked out or discarded and can't be changed."""

    code = "CART_CLOSED"
    status_code = 409
    default_message = "This cart is closed (checked out or discarded)."


class DiscountAboveLimit(DomainError):
    """The total discount is above MAX_DISCOUNT_PCT and the actor may not give more."""

    code = "DISCOUNT_ABOVE_LIMIT"
    status_code = 403


def _conflict(code: str, message: str, **details) -> DomainError:
    """A 409 DomainError."""
    return DomainError(message, code=code, details=details)


# ===========================================================================
# Channel and permission
# ===========================================================================
def channel_permission(customer) -> str:
    """The permission needed to bill `customer`."""
    return COUNTER_BILL if customer.is_walk_in else WHOLESALE_INVOICE


def require_channel_permission(actor, customer) -> None:
    """403 PERMISSION_DENIED unless the actor may bill this kind of customer."""
    require_permission(actor, channel_permission(customer))


def visible_carts(actor):
    """Carts of the channels the actor may bill (walk-in carts need
    sales.counter_bill, wholesale carts need sales.wholesale_invoice)."""
    carts = Cart.objects.select_related("customer", "created_by")
    if not actor.has_permission_code(COUNTER_BILL):
        carts = carts.exclude(customer__is_walk_in=True)
    if not actor.has_permission_code(WHOLESALE_INVOICE):
        carts = carts.exclude(customer__is_walk_in=False)
    return carts


def _lock_editable(actor, cart: Cart) -> Cart:
    """Re-read the cart with a row lock, check the actor may bill its customer
    and that it is still OPEN or HELD (409 CART_CLOSED otherwise)."""
    cart = Cart.objects.select_for_update().select_related("customer").get(pk=cart.pk)
    require_channel_permission(actor, cart.customer)
    if not cart.is_editable:
        raise CartClosed(details={"status": cart.status})
    return cart


def _touch(cart: Cart) -> None:
    """Mark the cart as changed now (held-bill lists are sorted by it)."""
    cart.save(update_fields=["updated_at"])


# ===========================================================================
# Input checks
# ===========================================================================
def _clean_quantity(product, quantity) -> Decimal:
    """The quantity as Decimal, checked against the product's unit:
    PCS whole numbers only, KG up to 3 decimals (400 INVALID_QUANTITY)."""
    try:
        quantity = Decimal(str(quantity))
    except (InvalidOperation, ValueError) as exc:
        raise bad_request(
            "INVALID_QUANTITY", "Enter a quantity.", {"quantity": ["Not a number."]}
        ) from exc
    error = product.unit.quantity_error(quantity)
    if error:
        raise bad_request("INVALID_QUANTITY", error, {"quantity": [error]})
    return quantity


def _clean_discount(discount_type, value, *, field_prefix="") -> tuple[str, Decimal]:
    """Check a discount as entered: type NONE / PERCENT / AMOUNT, value ≥ 0
    with at most 2 decimals, % at most 100. "No discount" always has value 0."""
    name = f"{field_prefix}discount_value"
    if discount_type not in DiscountType.values:
        raise field_errors({f"{field_prefix}discount_type": ["Use NONE, PERCENT or AMOUNT."]})
    if discount_type == DiscountType.NONE:
        return DiscountType.NONE, Decimal("0.00")
    try:
        value = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise field_errors({name: ["Enter a number."]}) from exc
    if value < 0:
        raise field_errors({name: ["A discount can't be negative."]})
    if value != q2(value):
        raise field_errors({name: ["Use at most 2 decimals."]})
    if discount_type == DiscountType.PERCENT and value > 100:
        raise field_errors({name: ["A % discount can't be more than 100."]})
    return discount_type, value


def _ensure_discount_fits(pricing: CartPricing, item: CartItem | None = None) -> None:
    """400 DISCOUNT_TOO_LARGE if a ₹ discount is more than what it applies to
    (the line, or for the bill discount the subtotal)."""
    if item is not None:
        line = next((ln for ln in pricing.lines if ln.item.pk == item.pk), None)
        if line is not None and line.discount_capped:
            raise bad_request(
                "DISCOUNT_TOO_LARGE",
                f"The discount is more than the line amount (₹{line.gross}).",
                {"discount_value": [f"At most ₹{line.gross}."]},
            )
    elif pricing.bill_discount_capped:
        raise bad_request(
            "DISCOUNT_TOO_LARGE",
            f"The bill discount is more than the bill (₹{pricing.subtotal}).",
            {"bill_discount_value": [f"At most ₹{pricing.subtotal}."]},
        )


def check_discount_limit(actor, pricing: CartPricing) -> None:
    """403 DISCOUNT_ABOVE_LIMIT if the total discount is above MAX_DISCOUNT_PCT (2 %)
    and the actor lacks `sales.discount_above_limit` (Owner and Manager have it).
    Called when a discount is entered and again at checkout."""
    if pricing.above_discount_limit and not actor.has_permission_code(DISCOUNT_ABOVE_LIMIT):
        raise DiscountAboveLimit(
            f"The discount is {pricing.discount_pct} %. You can give at most "
            f"{pricing.discount_limit_pct} %; ask the Owner or a Manager.",
            details={
                "discount_pct": str(pricing.discount_pct),
                "limit_pct": str(pricing.discount_limit_pct),
                "required": DISCOUNT_ABOVE_LIMIT,
            },
        )


def _ensure_sellable(cart: Cart, product) -> None:
    """409 PRODUCT_INACTIVE / NOT_SOLD_RETAIL / NOT_SOLD_WHOLESALE if the product
    can't be sold to the cart's customer (uses the catalogue's price rules)."""
    resolve_price(cart.customer, product)


# ===========================================================================
# Carts
# ===========================================================================
@transaction.atomic
def create_cart(actor, *, customer=None, label: str = "", note: str = "") -> Cart:
    """Start a cart. Without a customer it is for the walk-in customer.

    Rules: the actor needs the permission for that kind of customer; the
    customer must be active (409 CUSTOMER_INACTIVE).
    """
    customer = customer or get_walk_in_customer()
    require_channel_permission(actor, customer)
    if not customer.is_active:
        raise _conflict("CUSTOMER_INACTIVE", f"{customer.name} is deactivated.")
    cart = Cart(
        customer=customer,
        label=(label or "").strip(),
        note=(note or "").strip(),
        created_by=actor,
    )
    cart.full_clean(exclude=["id"])
    cart.save()
    return cart


@transaction.atomic
def update_cart(actor, cart: Cart, **fields) -> Cart:
    """Change a cart's customer, label, note, hold status or bill discount.

    * customer: re-prices the cart; the actor needs permission for the new
      kind of customer, it must be active, and every item must be sold to it
      (409 CART_HAS_UNAVAILABLE_ITEMS lists the ones that aren't).
    * status: only OPEN ↔ HELD (checking out and discarding have their own functions).
    * bill_discount_type / bill_discount_value: checked (% ≤ 100, ₹ ≤ subtotal)
      and the 2 % limit applies unless the actor has sales.discount_above_limit.
    Everything is saved together or not at all.
    """
    unknown = sorted(set(fields) - set(CART_EDITABLE_FIELDS))
    if unknown:
        raise bad_request(
            "UNKNOWN_FIELD", "These fields can't be changed here.", {"fields": unknown}
        )
    cart = _lock_editable(actor, cart)

    if "customer" in fields:
        customer = fields["customer"] or get_walk_in_customer()  # None → walk-in
        require_channel_permission(actor, customer)
        if not customer.is_active:
            raise _conflict("CUSTOMER_INACTIVE", f"{customer.name} is deactivated.")
        cart.customer = customer
    if "label" in fields:
        cart.label = (fields["label"] or "").strip()
    if "note" in fields:
        cart.note = (fields["note"] or "").strip()
    if "status" in fields:
        if fields["status"] not in (CartStatus.OPEN, CartStatus.HELD):
            raise field_errors(
                {"status": ["Use OPEN or HELD (use checkout or discard for the rest)."]}
            )
        cart.status = fields["status"]
    discount_changed = "bill_discount_type" in fields or "bill_discount_value" in fields
    if discount_changed:
        cart.bill_discount_type, cart.bill_discount_value = _clean_discount(
            fields.get("bill_discount_type", cart.bill_discount_type),
            fields.get("bill_discount_value", cart.bill_discount_value),
            field_prefix="bill_",
        )
    cart.full_clean(exclude=["id"])
    cart.save()

    pricing = price_cart(cart)
    if "customer" in fields and pricing.unavailable:
        raise _conflict(
            "CART_HAS_UNAVAILABLE_ITEMS",
            "Some items can't be sold to this customer.",
            items=[_problem(line) for line in pricing.unavailable],
        )
    if discount_changed:
        _ensure_discount_fits(pricing)
        check_discount_limit(actor, pricing)
    return cart


@transaction.atomic
def add_item(
    actor, cart: Cart, *, product, quantity, discount_type=DiscountType.NONE, discount_value=0
) -> CartItem:
    """Add a product to the cart, or add to its quantity if it is already there.

    Rules: the product must be active and sold to the cart's customer (409);
    the quantity must fit the unit (PCS whole, KG ≤ 3 decimals; checked on the
    new total when merging); a line discount is checked like any discount and
    the 2 % limit applies. Returns the cart line.
    """
    cart = _lock_editable(actor, cart)
    _ensure_sellable(cart, product)
    quantity = _clean_quantity(product, quantity)
    discount_given = discount_type != DiscountType.NONE or Decimal(str(discount_value or 0)) != 0
    dtype, dvalue = _clean_discount(discount_type, discount_value)

    item = CartItem.objects.filter(cart=cart, product=product).first()
    if item is None:
        position = (cart.items.aggregate(top=Max("position"))["top"] or 0) + 1
        item = CartItem(
            cart=cart,
            product=product,
            quantity=quantity,
            position=position,
            discount_type=dtype,
            discount_value=dvalue,
            created_by=actor,
        )
    else:
        item.quantity = _clean_quantity(product, item.quantity + quantity)
        if discount_given:
            item.discount_type, item.discount_value = dtype, dvalue
    item.save()
    _touch(cart)

    pricing = price_cart(cart)
    _ensure_discount_fits(pricing, item)
    if discount_given:
        check_discount_limit(actor, pricing)
    return item


@transaction.atomic
def update_item(actor, cart: Cart, item: CartItem, **fields) -> CartItem:
    """Change a cart line's quantity and/or line discount.

    Rules: only ITEM_EDITABLE_FIELDS; the line must belong to the cart (404
    otherwise, raised by the view); quantity fits the unit; a ₹ discount may
    not exceed the line; the 2 % limit applies when the discount changes.
    """
    unknown = sorted(set(fields) - set(ITEM_EDITABLE_FIELDS))
    if unknown:
        raise bad_request(
            "UNKNOWN_FIELD", "These fields can't be changed here.", {"fields": unknown}
        )
    cart = _lock_editable(actor, cart)
    item = CartItem.objects.select_related("product__unit").get(pk=item.pk, cart=cart)
    if "quantity" in fields:
        item.quantity = _clean_quantity(item.product, fields["quantity"])
    discount_changed = "discount_type" in fields or "discount_value" in fields
    if discount_changed:
        item.discount_type, item.discount_value = _clean_discount(
            fields.get("discount_type", item.discount_type),
            fields.get("discount_value", item.discount_value),
        )
    item.save()
    _touch(cart)

    pricing = price_cart(cart)
    _ensure_discount_fits(pricing, item)
    if discount_changed:
        check_discount_limit(actor, pricing)
    return item


@transaction.atomic
def remove_item(actor, cart: Cart, item: CartItem) -> None:
    """Remove one line from the cart (a draft, so it really is deleted)."""
    cart = _lock_editable(actor, cart)
    CartItem.objects.filter(pk=item.pk, cart=cart).delete()
    _touch(cart)


@transaction.atomic
def clear_cart(actor, cart: Cart) -> Cart:
    """Remove every line (the customer, label and bill discount stay)."""
    cart = _lock_editable(actor, cart)
    cart.items.all().delete()
    _touch(cart)
    return cart


@transaction.atomic
def discard_cart(actor, cart: Cart) -> Cart:
    """Throw a cart away: status DISCARDED, it can't be used again. No bill
    number is used. Refused for checked-out carts (409 CART_CLOSED)."""
    cart = _lock_editable(actor, cart)
    cart.status = CartStatus.DISCARDED
    cart.discarded_at = timezone.now()
    cart.save(update_fields=["status", "discarded_at", "updated_at"])
    return cart


# ===========================================================================
# What a cart screen shows
# ===========================================================================
@dataclass
class CartView:
    """A cart with its live pricing and (for wholesale credit) the credit
    warnings a checkout on credit would show right now."""

    cart: Cart
    pricing: CartPricing
    credit_warnings: list = field(default_factory=list)

    @property
    def channel(self) -> str:
        """RETAIL or WHOLESALE."""
        return self.pricing.channel


def _problem(line) -> dict:
    """A short description of an item that can't be billed."""
    return {
        "item_id": line.item.pk if line.item is not None else None,
        "product_id": line.product.pk,
        "product_name": line.product.name,
        "code": line.problem,
        "message": line.problem_message,
    }


def cart_view(cart: Cart) -> CartView:
    """Price the cart now and, for a wholesale customer with something to pay,
    preview the credit warnings (check_credit never refuses; it only warns)."""
    pricing = price_cart(cart)
    warnings = []
    if not cart.customer.is_walk_in and cart.is_editable and pricing.grand_total > 0:
        warnings = check_credit(cart.customer, pricing.grand_total)
    return CartView(cart=cart, pricing=pricing, credit_warnings=warnings)


def unavailable_items(pricing: CartPricing) -> list[dict]:
    """Descriptions of the lines that can't be billed (for replies and errors)."""
    return [_problem(line) for line in pricing.unavailable]
