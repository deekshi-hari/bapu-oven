"""
Billing data models (BACKEND_PLAN.md → BILLING B.5).

* DocumentSequence - gap-free counters, one per series per financial year.
* Cart, CartItem   - a bill being made (a draft: freely changeable, no number).
* Invoice          - a finalized bill (CB260000001 / WS260000001). Locked: only
                     the payment fields and the "cancelled" marker can change.
* InvoiceLine      - one line of a bill. Locked.
* CreditNote(+Line)- cancels a whole bill (CN260000001). Locked.

Locking is enforced three times: here (save/delete/QuerySet), in the services,
and by SQLite triggers (migration 0002), so not even raw SQL can change a bill.
Money is Decimal(12,2); quantities Decimal(14,3); amounts are never rounded
to the rupee.
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.catalog.models import Product
from apps.core.errors import DomainError
from apps.core.models import NoDeleteQuerySet, TimeStampedModel
from apps.parties.models import Customer

MONEY = {"max_digits": 12, "decimal_places": 2}
QUANTITY = {"max_digits": 14, "decimal_places": 3}


# ---------------------------------------------------------------------------
# Choices
# ---------------------------------------------------------------------------
class Series(models.TextChoices):
    COUNTER_BILL = "COUNTER_BILL", "Counter bill (CB)"
    WHOLESALE_BILL = "WHOLESALE_BILL", "Wholesale bill (WS)"
    CREDIT_NOTE = "CREDIT_NOTE", "Credit note (CN)"


class Channel(models.TextChoices):
    RETAIL = "RETAIL", "Retail (walk-in)"
    WHOLESALE = "WHOLESALE", "Wholesale"


class DiscountType(models.TextChoices):
    NONE = "NONE", "No discount"
    PERCENT = "PERCENT", "Percent"
    AMOUNT = "AMOUNT", "Amount (₹)"


class CartStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    HELD = "HELD", "On hold"
    CHECKED_OUT = "CHECKED_OUT", "Checked out"
    DISCARDED = "DISCARDED", "Discarded"


class HoldStatus(models.TextChoices):
    """The two statuses a cart can be moved between by hand (hold / resume)."""

    OPEN = "OPEN", "Open"
    HELD = "HELD", "On hold"


class PaymentStatus(models.TextChoices):
    PAID = "PAID", "Paid"
    CREDIT = "CREDIT", "Credit (unpaid)"


class PaymentMode(models.TextChoices):
    CASH = "CASH", "Cash"
    UPI = "UPI", "UPI"


class RefundMode(models.TextChoices):
    CASH = "CASH", "Cash"
    UPI = "UPI", "UPI"
    NONE = "NONE", "Nothing to refund"


class InvoiceStatus(models.TextChoices):
    FINALIZED = "FINALIZED", "Finalized"
    CANCELLED = "CANCELLED", "Cancelled (credit note)"


def _discount_constraints(prefix: str, type_field: str, value_field: str) -> list:
    """A discount value is ≥ 0, a % is ≤ 100, and "no discount" has value 0."""
    return [
        models.CheckConstraint(
            condition=Q(**{f"{value_field}__gte": 0}), name=f"{prefix}_discount_not_negative"
        ),
        models.CheckConstraint(
            condition=~Q(**{type_field: DiscountType.PERCENT}) | Q(**{f"{value_field}__lte": 100}),
            name=f"{prefix}_discount_percent_max_100",
        ),
        models.CheckConstraint(
            condition=~Q(**{type_field: DiscountType.NONE}) | Q(**{value_field: 0}),
            name=f"{prefix}_no_discount_means_zero",
        ),
    ]


# ---------------------------------------------------------------------------
# Locking helpers
# ---------------------------------------------------------------------------
class DocumentLocked(DomainError):
    """A finalized bill or credit note can't be changed or deleted."""

    code = "INVOICE_LOCKED"
    status_code = 409
    default_message = "A finalized bill or credit note can't be changed or deleted."


class LockedQuerySet(models.QuerySet):
    """Bulk `.update()` and `.delete()` are refused (the rows are locked)."""

    def update(self, **kwargs):
        """Always refused: these rows never change."""
        raise DocumentLocked()

    def delete(self):
        """Always refused: these rows are never deleted."""
        raise DocumentLocked()


class LockedModel(models.Model):
    """Abstract base for rows that can only ever be created: saving an existing
    row or deleting one raises DocumentLocked."""

    objects = LockedQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        """Only inserts are allowed."""
        if not self._state.adding:
            raise DocumentLocked()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        """Never allowed."""
        raise DocumentLocked()


# ---------------------------------------------------------------------------
# Numbering
# ---------------------------------------------------------------------------
class DocumentSequence(models.Model):
    """The last number given in one series for one financial year.

    The row is locked and increased inside the checkout / cancel transaction,
    so numbers have no gaps (a failed transaction gives its number back).
    """

    series = models.CharField(max_length=20, choices=Series.choices)
    fy_start_year = models.PositiveSmallIntegerField(help_text="2026 for FY 2026-27.")
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-fy_start_year", "series"]
        constraints = [
            models.UniqueConstraint(
                fields=["series", "fy_start_year"], name="sales_sequence_one_per_series_year"
            )
        ]

    def __str__(self):
        return f"{self.series} {self.fy_start_year}: {self.last_number}"


# ---------------------------------------------------------------------------
# Cart (draft)
# ---------------------------------------------------------------------------
class Cart(TimeStampedModel):
    """A bill being made. Prices are never stored here: the cart always shows
    the current retail/wholesale price, fixed only when it is checked out."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="carts")
    status = models.CharField(max_length=12, choices=CartStatus.choices, default=CartStatus.OPEN)
    label = models.CharField(max_length=60, blank=True, help_text="Name for a held bill.")
    note = models.CharField(max_length=200, blank=True, help_text="Copied to the bill.")
    bill_discount_type = models.CharField(
        max_length=10, choices=DiscountType.choices, default=DiscountType.NONE
    )
    bill_discount_value = models.DecimalField(**MONEY, default=0)
    checked_out_at = models.DateTimeField(null=True, blank=True)
    discarded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = _discount_constraints(
            "sales_cart_bill", "bill_discount_type", "bill_discount_value"
        )
        indexes = [models.Index(fields=["status", "updated_at"], name="sales_cart_status")]

    def __str__(self):
        return f"Cart {str(self.id)[:8]} ({self.status})"

    @property
    def is_editable(self) -> bool:
        """OPEN and HELD carts can be changed; checked-out and discarded can't."""
        return self.status in (CartStatus.OPEN, CartStatus.HELD)


class CartItem(TimeStampedModel):
    """One product in a cart. Adding the same product again increases the quantity."""

    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="cart_items")
    quantity = models.DecimalField(**QUANTITY)
    discount_type = models.CharField(
        max_length=10, choices=DiscountType.choices, default=DiscountType.NONE
    )
    discount_value = models.DecimalField(**MONEY, default=0)
    position = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "product"], name="sales_cartitem_one_per_product"
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0), name="sales_cartitem_quantity_positive"
            ),
            *_discount_constraints("sales_cartitem", "discount_type", "discount_value"),
        ]

    def __str__(self):
        return f"{self.quantity} × {self.product}"


# ---------------------------------------------------------------------------
# Invoice (finalized bill)
# ---------------------------------------------------------------------------
# The only invoice columns that may change after checkout (through services).
INVOICE_MUTABLE_FIELDS = frozenset(
    {
        "payment_status",
        "payment_mode",
        "paid_on",
        "payment_updated_by",
        "payment_updated_at",
        "status",
        "updated_at",
    }
)


class InvoiceQuerySet(NoDeleteQuerySet):
    """Bulk updates may only touch the payment fields and status; never delete."""

    def update(self, **kwargs):
        """Refused if any locked column is in the update."""
        locked = set(kwargs) - INVOICE_MUTABLE_FIELDS - {"payment_updated_by_id"}
        if locked:
            raise DocumentLocked(details={"fields": sorted(locked)})
        return super().update(**kwargs)

    def delete(self):
        """Never allowed."""
        raise DocumentLocked()


class Invoice(TimeStampedModel):
    """A finalized bill: CB260000001 (walk-in) or WS260000001 (wholesale).

    Everything is copied at checkout (customer and product details, prices,
    discounts), so reprints never change. After checkout only the payment
    fields and `status` (→ CANCELLED) may change, and only via `save(update_fields=...)`.
    """

    number = models.CharField(max_length=11, unique=True)
    series = models.CharField(max_length=20, choices=Series.choices)
    fy_start_year = models.PositiveSmallIntegerField()
    sequence = models.PositiveIntegerField()
    invoice_date = models.DateField()
    channel = models.CharField(max_length=10, choices=Channel.choices)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="invoices")
    customer_code = models.CharField(max_length=10)
    customer_name = models.CharField(max_length=120)
    customer_phone = models.CharField(max_length=15, blank=True)
    customer_address = models.TextField(blank=True)

    subtotal_gross = models.DecimalField(**MONEY)
    line_discount_total = models.DecimalField(**MONEY)
    bill_discount_type = models.CharField(max_length=10, choices=DiscountType.choices)
    bill_discount_value = models.DecimalField(**MONEY)
    bill_discount_amount = models.DecimalField(**MONEY)
    discount_total = models.DecimalField(**MONEY)
    grand_total = models.DecimalField(**MONEY, help_text="2 decimals, never rounded.")
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2)

    payment_status = models.CharField(max_length=10, choices=PaymentStatus.choices)
    # NULL (not "") on purpose: "no payment mode" for credit bills is checked by a
    # database constraint together with payment_status.
    payment_mode = models.CharField(  # noqa: DJ001
        max_length=10, choices=PaymentMode.choices, null=True, blank=True
    )
    paid_on = models.DateField(null=True, blank=True)
    payment_updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    payment_updated_at = models.DateTimeField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True, help_text="Credit bills: the next day.")
    amount_tendered = models.DecimalField(**MONEY, null=True, blank=True)
    change_returned = models.DecimalField(**MONEY, null=True, blank=True)

    status = models.CharField(
        max_length=10, choices=InvoiceStatus.choices, default=InvoiceStatus.FINALIZED
    )
    acknowledged_warnings = models.JSONField(default=list, blank=True)
    note = models.CharField(max_length=200, blank=True)
    finalized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    cart = models.OneToOneField(Cart, on_delete=models.PROTECT, related_name="invoice")

    objects = InvoiceQuerySet.as_manager()

    class Meta:
        ordering = ["-invoice_date", "-sequence"]
        constraints = [
            models.UniqueConstraint(
                fields=["series", "fy_start_year", "sequence"], name="sales_invoice_gap_free_number"
            ),
            models.CheckConstraint(
                condition=Q(grand_total__gte=0), name="sales_invoice_total_not_negative"
            ),
            models.CheckConstraint(
                condition=(
                    Q(payment_status=PaymentStatus.PAID)
                    & Q(payment_mode__isnull=False)
                    & Q(paid_on__isnull=False)
                )
                | (
                    Q(payment_status=PaymentStatus.CREDIT)
                    & Q(payment_mode__isnull=True)
                    & Q(paid_on__isnull=True)
                ),
                name="sales_invoice_payment_consistent",
            ),
            models.CheckConstraint(
                condition=~Q(channel=Channel.RETAIL) | Q(payment_status=PaymentStatus.PAID),
                name="sales_invoice_walk_in_always_paid",
            ),
        ]
        indexes = [
            models.Index(fields=["invoice_date", "status"], name="sales_inv_date_status"),
            models.Index(
                fields=["customer", "payment_status", "status"], name="sales_inv_customer"
            ),
            models.Index(fields=["payment_status", "due_date"], name="sales_inv_due"),
            # Feature 4: a customer's purchase history by date.
            models.Index(fields=["customer", "invoice_date"], name="sales_inv_customer_date"),
        ]

    def __str__(self):
        return self.number

    def save(self, *args, **kwargs):
        """New bills are saved normally. Existing bills may only be saved with
        `update_fields` limited to the payment fields and `status`."""
        if not self._state.adding:
            fields = kwargs.get("update_fields")
            if fields is None:
                raise DocumentLocked(details={"fields": ["(all)"]})
            locked = set(fields) - INVOICE_MUTABLE_FIELDS
            if locked:
                raise DocumentLocked(details={"fields": sorted(locked)})
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        """Bills are never deleted (cancel them with a credit note)."""
        raise DocumentLocked()


class InvoiceLine(LockedModel, TimeStampedModel):
    """One line of a bill, with the product details copied at checkout."""

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="lines")
    line_no = models.PositiveSmallIntegerField()
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="invoice_lines")
    product_code = models.CharField(max_length=10)
    product_name = models.CharField(max_length=120)
    unit_code = models.CharField(max_length=10)
    unit_symbol = models.CharField(max_length=10)
    pack_of = models.ForeignKey(
        Product, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    pack_weight = models.DecimalField(**QUANTITY, null=True, blank=True)
    quantity = models.DecimalField(**QUANTITY)
    unit_price = models.DecimalField(**MONEY)
    gross_amount = models.DecimalField(**MONEY)
    discount_type = models.CharField(max_length=10, choices=DiscountType.choices)
    discount_value = models.DecimalField(**MONEY)
    discount_amount = models.DecimalField(**MONEY)
    bill_discount_share = models.DecimalField(**MONEY)
    net_amount = models.DecimalField(**MONEY, help_text="What this line really earned.")

    class Meta:
        ordering = ["invoice", "line_no"]
        constraints = [
            models.UniqueConstraint(
                fields=["invoice", "line_no"], name="sales_invoiceline_unique_no"
            )
        ]

    def __str__(self):
        return f"{self.invoice} #{self.line_no} {self.product_name}"


# ---------------------------------------------------------------------------
# Credit notes
# ---------------------------------------------------------------------------
class CreditNote(LockedModel, TimeStampedModel):
    """Cancels one whole bill: CN260000001.

    A paid bill's full amount is given back (refund_mode CASH or UPI); a credit
    bill simply stops being owed (refund_mode NONE, refund 0.00).
    """

    number = models.CharField(max_length=11, unique=True)
    fy_start_year = models.PositiveSmallIntegerField()
    sequence = models.PositiveIntegerField()
    note_date = models.DateField()
    invoice = models.OneToOneField(Invoice, on_delete=models.PROTECT, related_name="credit_note")
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="credit_notes")
    customer_code = models.CharField(max_length=10)
    customer_name = models.CharField(max_length=120)
    customer_phone = models.CharField(max_length=15, blank=True)
    customer_address = models.TextField(blank=True)
    amount = models.DecimalField(**MONEY)
    reason = models.CharField(max_length=200)
    invoice_was = models.CharField(max_length=10, choices=PaymentStatus.choices)
    refund_mode = models.CharField(max_length=10, choices=RefundMode.choices)
    refund_amount = models.DecimalField(**MONEY)

    class Meta:
        ordering = ["-note_date", "-sequence"]
        constraints = [
            models.UniqueConstraint(
                fields=["fy_start_year", "sequence"], name="sales_creditnote_gap_free_number"
            ),
            models.CheckConstraint(
                condition=(
                    Q(invoice_was=PaymentStatus.PAID)
                    & Q(refund_mode__in=[RefundMode.CASH, RefundMode.UPI])
                    & Q(refund_amount=F("amount"))
                )
                | (
                    Q(invoice_was=PaymentStatus.CREDIT)
                    & Q(refund_mode=RefundMode.NONE)
                    & Q(refund_amount=0)
                ),
                name="sales_creditnote_full_refund_or_none",
            ),
        ]

    def __str__(self):
        return self.number


class CreditNoteLine(LockedModel, TimeStampedModel):
    """A copy of one bill line on the credit note (kept so partial credit notes
    could be added later without changing tables)."""

    credit_note = models.ForeignKey(CreditNote, on_delete=models.PROTECT, related_name="lines")
    line_no = models.PositiveSmallIntegerField()
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="+")
    product_code = models.CharField(max_length=10)
    product_name = models.CharField(max_length=120)
    unit_code = models.CharField(max_length=10)
    unit_symbol = models.CharField(max_length=10)
    quantity = models.DecimalField(**QUANTITY)
    unit_price = models.DecimalField(**MONEY)
    gross_amount = models.DecimalField(**MONEY)
    discount_amount = models.DecimalField(**MONEY)
    bill_discount_share = models.DecimalField(**MONEY)
    net_amount = models.DecimalField(**MONEY)

    class Meta:
        ordering = ["credit_note", "line_no"]
        constraints = [
            models.UniqueConstraint(
                fields=["credit_note", "line_no"], name="sales_creditnoteline_unique_no"
            )
        ]

    def __str__(self):
        return f"{self.credit_note} #{self.line_no} {self.product_name}"
