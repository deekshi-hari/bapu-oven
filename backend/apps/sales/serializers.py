"""
Billing serializers (BACKEND_PLAN.md → BILLING B.11).

Serializers check the *shape* of input and shape the output; every rule is in
services/, which the views call. Each docstring lists:
  * Writable fields  - accepted in the request body;
  * Read-only fields - only in the response (ignored if a client sends them).
All money is a string with exactly 2 decimals ("154.92"); quantities have 3.
"""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.catalog.models import Product
from apps.core.serializers import WarningSerializer
from apps.parties.models import Customer
from apps.parties.services import map_url

from .models import (
    CartStatus,
    Channel,
    CreditNote,
    CreditNoteLine,
    DiscountType,
    HoldStatus,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    PaymentMode,
    PaymentStatus,
    RefundMode,
    Series,
)

MONEY = {"max_digits": 12, "decimal_places": 2}
QUANTITY = {"max_digits": 14, "decimal_places": 3}


def money(**kwargs):
    """A read-only money field (2 decimals)."""
    return serializers.DecimalField(**MONEY, read_only=True, **kwargs)


# ===========================================================================
# Small shared pieces
# ===========================================================================
class CustomerBriefSerializer(serializers.ModelSerializer):
    """The customer inside cart replies. Read-only fields (all): id, code, name,
    phone, is_walk_in."""

    class Meta:
        model = Customer
        fields = ["id", "code", "name", "phone", "is_walk_in"]
        read_only_fields = fields


class UnitInfoSerializer(serializers.Serializer):
    """A line's unit. Read-only fields (all): code, symbol, allow_decimal, decimal_places."""

    code = serializers.CharField(read_only=True)
    symbol = serializers.CharField(read_only=True)
    allow_decimal = serializers.BooleanField(read_only=True)
    decimal_places = serializers.IntegerField(read_only=True)


class CreditWarningSerializer(WarningSerializer):
    """A credit warning (from check_credit). Read-only fields (all): code, message,
    details, requires_acknowledgement (true = the cashier must tick it to bill on credit)."""

    requires_acknowledgement = serializers.BooleanField(read_only=True)


class UnavailableItemSerializer(serializers.Serializer):
    """An item that can't be billed any more. Read-only fields (all): item_id,
    product_id, product_name, code (e.g. PRODUCT_INACTIVE), message."""

    item_id = serializers.IntegerField(read_only=True, allow_null=True)
    product_id = serializers.IntegerField(read_only=True)
    product_name = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True)
    message = serializers.CharField(read_only=True)


# ===========================================================================
# Carts
# ===========================================================================
class CartLineSerializer(serializers.Serializer):
    """One priced cart line (built from services.pricing.LinePricing).

    Writable fields: none (change lines with the item endpoints).
    Read-only fields (all): id (the cart item id), product, product_code,
        product_name, unit, quantity, unit_price (current retail/wholesale price;
        null if unavailable), gross_amount, discount_type, discount_value,
        discount_amount, bill_discount_share, net_amount (after both discounts),
        position, available, problem, problem_message.
    """

    id = serializers.IntegerField(source="item.id", read_only=True)
    product = serializers.IntegerField(source="product.id", read_only=True)
    product_code = serializers.CharField(source="product.code", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit = UnitInfoSerializer(source="product.unit", read_only=True)
    quantity = serializers.DecimalField(**QUANTITY, read_only=True)
    unit_price = serializers.DecimalField(**MONEY, read_only=True, allow_null=True)
    gross_amount = money(source="gross")
    discount_type = serializers.ChoiceField(choices=DiscountType.choices, read_only=True)
    discount_value = money()
    discount_amount = money()
    bill_discount_share = money()
    net_amount = money(source="final_net")
    position = serializers.IntegerField(source="item.position", read_only=True)
    available = serializers.BooleanField(read_only=True)
    problem = serializers.CharField(read_only=True, allow_null=True)
    problem_message = serializers.CharField(read_only=True)


class CartTotalsSerializer(serializers.Serializer):
    """Live totals of a cart (services.pricing.CartPricing). 2 decimals, never rounded.

    Read-only fields (all): subtotal_gross, line_discount_total, subtotal,
        bill_discount_amount, discount_total, grand_total, discount_pct,
        discount_limit_pct, above_discount_limit, bill_discount_capped.
    """

    subtotal_gross = money()
    line_discount_total = money()
    subtotal = money()
    bill_discount_amount = money()
    discount_total = money()
    grand_total = money()
    discount_pct = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    discount_limit_pct = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    above_discount_limit = serializers.BooleanField(read_only=True)
    bill_discount_capped = serializers.BooleanField(read_only=True)


class CartSerializer(serializers.Serializer):
    """A cart with live prices (services.carts.CartView). The reply to every cart endpoint.

    Writable fields: none (use CartCreate / CartUpdate / the item endpoints).
    Read-only fields (all): id, status, channel (RETAIL / WHOLESALE, from the
        customer), customer, label, note, bill_discount_type, bill_discount_value,
        items, totals, unavailable_items, credit_warnings (what a credit checkout
        would show now; wholesale only), invoice (id and number once checked out),
        created_by, created_at, updated_at.
    """

    id = serializers.UUIDField(source="cart.id", read_only=True)
    status = serializers.ChoiceField(
        source="cart.status", choices=CartStatus.choices, read_only=True
    )
    channel = serializers.ChoiceField(choices=Channel.choices, read_only=True)
    customer = CustomerBriefSerializer(source="cart.customer", read_only=True)
    label = serializers.CharField(source="cart.label", read_only=True)
    note = serializers.CharField(source="cart.note", read_only=True)
    bill_discount_type = serializers.ChoiceField(
        source="cart.bill_discount_type", choices=DiscountType.choices, read_only=True
    )
    bill_discount_value = money(source="cart.bill_discount_value")
    items = CartLineSerializer(source="pricing.lines", many=True, read_only=True)
    totals = CartTotalsSerializer(source="pricing", read_only=True)
    unavailable_items = serializers.SerializerMethodField()
    credit_warnings = CreditWarningSerializer(many=True, read_only=True)
    invoice = serializers.SerializerMethodField()
    created_by = serializers.CharField(
        source="cart.created_by.username", read_only=True, default=None
    )
    created_at = serializers.DateTimeField(source="cart.created_at", read_only=True)
    updated_at = serializers.DateTimeField(source="cart.updated_at", read_only=True)

    @extend_schema_field(UnavailableItemSerializer(many=True))
    def get_unavailable_items(self, view):
        """Lines that can't be billed any more (checkout refuses while any remain)."""
        from .services.carts import unavailable_items

        return unavailable_items(view.pricing)

    @extend_schema_field(
        serializers.DictField(allow_null=True, help_text='{"id": 1, "number": "CB260000001"}')
    )
    def get_invoice(self, view):
        """The bill made from this cart, once checked out."""
        invoice = (
            getattr(view.cart, "invoice", None)
            if view.cart.status == CartStatus.CHECKED_OUT
            else None
        )
        return {"id": invoice.pk, "number": invoice.number} if invoice else None


class CartBriefSerializer(serializers.Serializer):
    """One row in the cart list (held bills). Read-only fields (all): id, status,
    channel, customer, label, item_count, grand_total, created_by, updated_at."""

    id = serializers.UUIDField(source="cart.id", read_only=True)
    status = serializers.CharField(source="cart.status", read_only=True)
    channel = serializers.CharField(read_only=True)
    customer = CustomerBriefSerializer(source="cart.customer", read_only=True)
    label = serializers.CharField(source="cart.label", read_only=True)
    item_count = serializers.SerializerMethodField()
    grand_total = money(source="pricing.grand_total")
    created_by = serializers.CharField(
        source="cart.created_by.username", read_only=True, default=None
    )
    updated_at = serializers.DateTimeField(source="cart.updated_at", read_only=True)

    def get_item_count(self, view) -> int:
        """Number of lines in the cart."""
        return len(view.pricing.lines)


class CartCreateSerializer(serializers.Serializer):
    """POST sales/carts/: start a cart.

    Writable fields: customer (id; leave out or null for the walk-in customer),
        label (optional), note (optional, copied to the bill).
    Read-only fields: everything in the reply (CartSerializer).
    """

    customer = serializers.PrimaryKeyRelatedField(
        queryset=Customer.objects.all(), required=False, allow_null=True
    )
    label = serializers.CharField(max_length=60, allow_blank=True, required=False, default="")
    note = serializers.CharField(max_length=200, allow_blank=True, required=False, default="")


class CartUpdateSerializer(serializers.Serializer):
    """PATCH sales/carts/{id}/: change a cart. Send only what changes.

    Writable fields (all optional): customer (id, or null = walk-in; re-prices
        the cart), label, note, status (OPEN or HELD: hold / resume),
        bill_discount_type (NONE / PERCENT / AMOUNT), bill_discount_value.
    Read-only fields: id, channel, items, totals, invoice ... (the reply, CartSerializer).
    """

    customer = serializers.PrimaryKeyRelatedField(
        queryset=Customer.objects.all(), required=False, allow_null=True
    )
    label = serializers.CharField(max_length=60, allow_blank=True, required=False)
    note = serializers.CharField(max_length=200, allow_blank=True, required=False)
    status = serializers.ChoiceField(choices=HoldStatus.choices, required=False)
    bill_discount_type = serializers.ChoiceField(choices=DiscountType.choices, required=False)
    bill_discount_value = serializers.DecimalField(**MONEY, min_value=0, required=False)


class CartItemAddSerializer(serializers.Serializer):
    """POST sales/carts/{id}/items/: add a product (or add to its quantity).

    Writable fields: product (id), quantity (PCS: whole number; KG: up to 3
        decimals, e.g. 0.350), discount_type (default NONE), discount_value (default 0).
    Read-only fields: the reply is the whole cart (CartSerializer).
    """

    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    quantity = serializers.DecimalField(**QUANTITY, min_value=0)
    discount_type = serializers.ChoiceField(choices=DiscountType.choices, default=DiscountType.NONE)
    discount_value = serializers.DecimalField(**MONEY, min_value=0, default=0)


class CartItemUpdateSerializer(serializers.Serializer):
    """PATCH sales/carts/{id}/items/{item_id}/: change a line.

    Writable fields (optional): quantity, discount_type, discount_value.
    Read-only fields: product (remove the line and add another product instead)
        and everything in the reply (CartSerializer).
    """

    quantity = serializers.DecimalField(**QUANTITY, min_value=0, required=False)
    discount_type = serializers.ChoiceField(choices=DiscountType.choices, required=False)
    discount_value = serializers.DecimalField(**MONEY, min_value=0, required=False)


class CheckoutSerializer(serializers.Serializer):
    """POST sales/carts/{id}/checkout/: finalize the cart into a bill.

    Writable fields:
        payment_status        - PAID or CREDIT (walk-in: always PAID).
        payment_mode          - PAID: CASH or UPI (the full amount). CREDIT: leave out.
        amount_tendered       - optional, CASH only: cash given; must cover the total;
                                the change is worked out.
        acknowledged_warnings - CREDIT: codes of the credit warnings the cashier
                                accepted (e.g. ["CREDIT_OVERDUE"]).
    Read-only fields: the reply is the bill (InvoiceDetailSerializer).
    """

    payment_status = serializers.ChoiceField(choices=PaymentStatus.choices)
    payment_mode = serializers.ChoiceField(
        choices=PaymentMode.choices, required=False, allow_null=True
    )
    amount_tendered = serializers.DecimalField(
        **MONEY, min_value=0, required=False, allow_null=True
    )
    acknowledged_warnings = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )


# ===========================================================================
# Bills (invoices)
# ===========================================================================
class InvoiceLineSerializer(serializers.ModelSerializer):
    """One line of a bill (as saved at checkout; never changes).

    Writable fields: none. Read-only fields (all): line_no, product, product_code,
        product_name, unit_code, unit_symbol, pack_of, pack_weight, quantity,
        unit_price, gross_amount, discount_type, discount_value, discount_amount,
        bill_discount_share, net_amount.
    """

    class Meta:
        model = InvoiceLine
        fields = [
            "line_no",
            "product",
            "product_code",
            "product_name",
            "unit_code",
            "unit_symbol",
            "pack_of",
            "pack_weight",
            "quantity",
            "unit_price",
            "gross_amount",
            "discount_type",
            "discount_value",
            "discount_amount",
            "bill_discount_share",
            "net_amount",
        ]
        read_only_fields = fields


class InvoiceListSerializer(serializers.ModelSerializer):
    """One row in the bill list.

    Writable fields: none. Read-only fields (all): id, number, invoice_date,
        channel, customer, customer_code, customer_name, discount_total,
        grand_total, payment_status, payment_mode, paid_on, due_date,
        is_overdue, status, finalized_by, created_at.
    """

    finalized_by = serializers.CharField(source="finalized_by.username", read_only=True)
    is_overdue = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = [
            "id",
            "number",
            "invoice_date",
            "channel",
            "customer",
            "customer_code",
            "customer_name",
            "discount_total",
            "grand_total",
            "payment_status",
            "payment_mode",
            "paid_on",
            "due_date",
            "is_overdue",
            "status",
            "finalized_by",
            "created_at",
        ]
        read_only_fields = fields

    def get_is_overdue(self, obj) -> bool:
        """True for an unpaid, not cancelled bill whose due date has passed."""
        from django.utils import timezone

        return (
            obj.status == "FINALIZED"
            and obj.payment_status == PaymentStatus.CREDIT
            and obj.due_date is not None
            and obj.due_date < timezone.localdate()
        )


class CreditNoteBriefSerializer(serializers.ModelSerializer):
    """A bill's credit note inside the bill reply. Read-only fields (all):
    id, number, note_date, refund_mode, refund_amount, reason."""

    class Meta:
        model = CreditNote
        fields = ["id", "number", "note_date", "refund_mode", "refund_amount", "reason"]
        read_only_fields = fields


class InvoiceDetailSerializer(InvoiceListSerializer):
    """One bill in full (GET invoices/{id}/ and the reply to checkout / mark paid / undo).

    Writable fields: none (a finalized bill never changes; use mark-paid,
        undo-paid or cancel).
    Read-only fields (all): everything in InvoiceListSerializer, plus series,
        customer_phone, customer_address, subtotal_gross, line_discount_total,
        bill_discount_type, bill_discount_value, bill_discount_amount,
        discount_pct, amount_tendered, change_returned, payment_updated_by,
        payment_updated_at, acknowledged_warnings, note, lines, credit_note.
    """

    payment_updated_by = serializers.CharField(
        source="payment_updated_by.username", read_only=True, default=None
    )
    lines = InvoiceLineSerializer(many=True, read_only=True)
    credit_note = serializers.SerializerMethodField()

    class Meta(InvoiceListSerializer.Meta):
        fields = [
            *InvoiceListSerializer.Meta.fields,
            "series",
            "customer_phone",
            "customer_address",
            "subtotal_gross",
            "line_discount_total",
            "bill_discount_type",
            "bill_discount_value",
            "bill_discount_amount",
            "discount_pct",
            "amount_tendered",
            "change_returned",
            "payment_updated_by",
            "payment_updated_at",
            "acknowledged_warnings",
            "note",
            "lines",
            "credit_note",
        ]
        read_only_fields = fields

    @extend_schema_field(CreditNoteBriefSerializer(allow_null=True))
    def get_credit_note(self, obj):
        """The credit note that cancelled the bill, or null."""
        note = getattr(obj, "credit_note", None) if obj.status == "CANCELLED" else None
        return CreditNoteBriefSerializer(note).data if note else None


class MarkPaidSerializer(serializers.Serializer):
    """POST invoices/{id}/mark-paid/: the customer paid the whole bill.

    Writable fields: payment_mode (CASH or UPI), paid_on (optional date; default
        today; not before the bill date, not in the future).
    Read-only fields: the reply is the bill (InvoiceDetailSerializer).
    """

    payment_mode = serializers.ChoiceField(choices=PaymentMode.choices)
    paid_on = serializers.DateField(required=False, allow_null=True)


class BulkMarkPaidSerializer(MarkPaidSerializer):
    """POST invoices/mark-paid/: several bills of one customer paid at once.

    Writable fields: invoice_ids (list of bill ids, same customer), payment_mode,
        paid_on (optional).
    Read-only fields: the reply lists the bills (InvoiceListSerializer).
    """

    invoice_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)


class UndoPaidSerializer(serializers.Serializer):
    """POST invoices/{id}/undo-paid/: set a paid bill back to credit.

    Writable fields: reason (3-200 characters; kept in the audit log).
    Read-only fields: the reply is the bill (InvoiceDetailSerializer).
    """

    reason = serializers.CharField(max_length=200)


class CancelInvoiceSerializer(serializers.Serializer):
    """POST invoices/{id}/cancel/: cancel the whole bill with a credit note.

    Writable fields: reason (3-200 characters), refund_mode (paid bills: CASH or
        UPI, how the full amount was given back; default = how it was paid.
        Credit bills: leave out).
    Read-only fields: the reply is the credit note (CreditNoteDetailSerializer).
    """

    reason = serializers.CharField(max_length=200)
    refund_mode = serializers.ChoiceField(
        choices=RefundMode.choices, required=False, allow_null=True
    )


# ===========================================================================
# Credit notes
# ===========================================================================
class CreditNoteLineSerializer(serializers.ModelSerializer):
    """One credit-note line (a copy of the bill line). Read-only fields (all):
    line_no, product, product_code, product_name, unit_code, unit_symbol,
    quantity, unit_price, gross_amount, discount_amount, bill_discount_share, net_amount."""

    class Meta:
        model = CreditNoteLine
        fields = [
            "line_no",
            "product",
            "product_code",
            "product_name",
            "unit_code",
            "unit_symbol",
            "quantity",
            "unit_price",
            "gross_amount",
            "discount_amount",
            "bill_discount_share",
            "net_amount",
        ]
        read_only_fields = fields


class CreditNoteListSerializer(serializers.ModelSerializer):
    """One row in the credit-note list.

    Writable fields: none. Read-only fields (all): id, number, note_date,
        invoice (id), invoice_number, customer, customer_name, amount,
        invoice_was (PAID / CREDIT), refund_mode, refund_amount, reason,
        created_by, created_at.
    """

    invoice_number = serializers.CharField(source="invoice.number", read_only=True)
    created_by = serializers.CharField(source="created_by.username", read_only=True, default=None)

    class Meta:
        model = CreditNote
        fields = [
            "id",
            "number",
            "note_date",
            "invoice",
            "invoice_number",
            "customer",
            "customer_name",
            "amount",
            "invoice_was",
            "refund_mode",
            "refund_amount",
            "reason",
            "created_by",
            "created_at",
        ]
        read_only_fields = fields


class CreditNoteDetailSerializer(CreditNoteListSerializer):
    """One credit note in full. Read-only fields (all): everything in the list
    row plus customer_code, customer_phone, customer_address, lines."""

    lines = CreditNoteLineSerializer(many=True, read_only=True)

    class Meta(CreditNoteListSerializer.Meta):
        fields = [
            *CreditNoteListSerializer.Meta.fields,
            "customer_code",
            "customer_phone",
            "customer_address",
            "lines",
        ]
        read_only_fields = fields


# ===========================================================================
# Outstanding and numbering
# ===========================================================================
class OutstandingCustomerSerializer(serializers.Serializer):
    """One customer who owes money. Read-only fields (all): customer_id, code,
    name, phone, outstanding, unpaid_bills, overdue, overdue_bills, oldest_due_date."""

    customer_id = serializers.IntegerField(read_only=True)
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)
    outstanding = money()
    unpaid_bills = serializers.IntegerField(read_only=True)
    overdue = money()
    overdue_bills = serializers.IntegerField(read_only=True)
    oldest_due_date = serializers.DateField(read_only=True, allow_null=True)


class OutstandingSummarySerializer(serializers.Serializer):
    """GET sales/outstanding/. Read-only fields (all): as_of, total_outstanding,
    total_overdue, customers (biggest first)."""

    as_of = serializers.DateField(read_only=True)
    total_outstanding = money()
    total_overdue = money()
    customers = OutstandingCustomerSerializer(many=True, read_only=True)


class CustomerOutstandingSerializer(serializers.Serializer):
    """GET sales/outstanding/{customer_id}/. Read-only fields (all): as_of,
    customer, outstanding, overdue, unpaid_bills, overdue_bills, invoices
    (unpaid bills, oldest first)."""

    as_of = serializers.DateField(read_only=True)
    customer = CustomerBriefSerializer(read_only=True)
    outstanding = money()
    overdue = money()
    unpaid_bills = serializers.IntegerField(read_only=True)
    overdue_bills = serializers.IntegerField(read_only=True)
    invoices = InvoiceListSerializer(many=True, read_only=True)


class SequenceSerializer(serializers.Serializer):
    """GET sales/sequences/. Read-only fields (all): series, prefix,
    fy_start_year, financial_year ("2026-27"), used, last_number, next_number."""

    series = serializers.ChoiceField(choices=Series.choices, read_only=True)
    prefix = serializers.CharField(read_only=True)
    fy_start_year = serializers.IntegerField(read_only=True)
    financial_year = serializers.CharField(read_only=True)
    used = serializers.IntegerField(read_only=True)
    last_number = serializers.CharField(read_only=True, allow_null=True)
    next_number = serializers.CharField(read_only=True)


class RegisterRowSerializer(serializers.Serializer):
    """One number used: a bill (CB / WS) or a credit note (CN).

    Read-only fields (all): series, number, date (bill or credit-note date),
        created_at, customer_name, amount (bill total or credit-note amount),
        cancelled (bills: cancelled by a credit note; always false for credit
        notes), invoice (the bill's id; for a credit note, the cancelled bill),
        credit_note (the credit note's id; for a cancelled bill, its credit
        note; else null), related_number (the other document's number, or null).
    """

    series = serializers.ChoiceField(source="doc_series", choices=Series.choices, read_only=True)
    number = serializers.CharField(source="doc_number", read_only=True)
    date = serializers.DateField(source="doc_date", read_only=True)
    created_at = serializers.DateTimeField(source="doc_created", read_only=True)
    customer_name = serializers.CharField(source="doc_customer", read_only=True)
    amount = money(source="doc_amount")
    cancelled = serializers.BooleanField(source="doc_cancelled", read_only=True)
    invoice = serializers.IntegerField(source="doc_invoice", read_only=True)
    credit_note = serializers.IntegerField(
        source="doc_credit_note", read_only=True, allow_null=True
    )
    related_number = serializers.CharField(source="doc_related", read_only=True, allow_null=True)


class RegisterSummarySerializer(serializers.Serializer):
    """Numbers used per series on the chosen dates. Read-only fields (all):
    series, prefix, documents (how many), first_number, last_number (null when none)."""

    series = serializers.ChoiceField(choices=Series.choices, read_only=True)
    prefix = serializers.CharField(read_only=True)
    documents = serializers.IntegerField(read_only=True)
    first_number = serializers.CharField(read_only=True, allow_null=True)
    last_number = serializers.CharField(read_only=True, allow_null=True)


class RegisterPeriodSerializer(serializers.Serializer):
    """The date filter used. Read-only fields (all): date_from, date_to (null = not limited)."""

    date_from = serializers.DateField(read_only=True, allow_null=True)
    date_to = serializers.DateField(read_only=True, allow_null=True)


class DocumentRegisterSerializer(serializers.Serializer):
    """GET sales/sequences/documents/: one page of the numbers used.
    Read-only fields (all): count, next, previous (page links), period, summary
    (per series, for the whole filter, not just this page), results (the rows)."""

    count = serializers.IntegerField(read_only=True)
    next = serializers.URLField(read_only=True, allow_null=True)
    previous = serializers.URLField(read_only=True, allow_null=True)
    period = RegisterPeriodSerializer(read_only=True)
    summary = RegisterSummarySerializer(many=True, read_only=True)
    results = RegisterRowSerializer(many=True, read_only=True)


# ===========================================================================
# Customer account and purchase history (CUSTOMER ACCOUNT A.7)
# ===========================================================================
class AccountCustomerSerializer(serializers.ModelSerializer):
    """The customer at the top of the account. Read-only fields (all): id, code,
    name, contact_person, phone, alt_phone, address, latitude, longitude, map_url
    (opens the location in Google Maps), is_active, credit_limit, credit_hold."""

    map_url = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = [
            "id",
            "code",
            "name",
            "contact_person",
            "phone",
            "alt_phone",
            "address",
            "latitude",
            "longitude",
            "map_url",
            "is_active",
            "credit_limit",
            "credit_hold",
        ]
        read_only_fields = fields

    def get_map_url(self, obj) -> str | None:
        """Google Maps link for the customer's location."""
        return map_url(obj)


class AccountOutstandingSerializer(serializers.Serializer):
    """What the customer owes **now** (never limited by the date filter).
    Read-only fields (all): as_of, outstanding, overdue, unpaid_bills,
    overdue_bills, oldest_due_date (of the unpaid bills), credit_status
    (ON_HOLD / OVERDUE / OVER_LIMIT / NEAR_LIMIT / CASH_CUSTOMER / OK)."""

    as_of = serializers.DateField(read_only=True)
    outstanding = money()
    overdue = money()
    unpaid_bills = serializers.IntegerField(read_only=True)
    overdue_bills = serializers.IntegerField(read_only=True)
    oldest_due_date = serializers.DateField(read_only=True, allow_null=True)
    credit_status = serializers.CharField(read_only=True)


class PurchasePeriodSerializer(serializers.Serializer):
    """The date filter used. Read-only fields (all): date_from, date_to (null =
    not limited), first_purchase, last_purchase (first/last bill in the period)."""

    date_from = serializers.DateField(read_only=True, allow_null=True)
    date_to = serializers.DateField(read_only=True, allow_null=True)
    first_purchase = serializers.DateField(read_only=True, allow_null=True)
    last_purchase = serializers.DateField(read_only=True, allow_null=True)


class PurchaseTotalsSerializer(serializers.Serializer):
    """Totals for the period (cancelled bills left out). Read-only fields (all):
    bills, amount, paid_amount, unpaid_amount (of that amount, still on credit),
    cancelled_bills."""

    bills = serializers.IntegerField(read_only=True)
    amount = money()
    paid_amount = money()
    unpaid_amount = money()
    cancelled_bills = serializers.IntegerField(read_only=True)


class ItemUnitSerializer(serializers.Serializer):
    """A product's unit. Read-only fields (all): code (PCS, KG), symbol."""

    code = serializers.CharField(read_only=True)
    symbol = serializers.CharField(read_only=True)


class DayItemSerializer(serializers.Serializer):
    """One product bought on one day. Read-only fields (all): product_id, code,
    name (current), unit, quantity (3 decimals, in the product's unit), amount (net)."""

    product_id = serializers.IntegerField(read_only=True)
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    unit = ItemUnitSerializer(read_only=True)
    quantity = serializers.DecimalField(**QUANTITY, read_only=True)
    amount = money()


class PurchasedItemSerializer(DayItemSerializer):
    """One product bought in the period. Read-only fields (all): as DayItemSerializer
    plus bills (how many bills had it), average_price (amount ÷ quantity),
    first_bought, last_bought."""

    bills = serializers.IntegerField(read_only=True)
    average_price = money()
    first_bought = serializers.DateField(read_only=True)
    last_bought = serializers.DateField(read_only=True)


class CustomerAccountSerializer(serializers.Serializer):
    """GET customers/{id}/account/. Read-only fields (all): customer,
    outstanding (as of today), period, totals (period), items (period)."""

    customer = AccountCustomerSerializer(read_only=True)
    outstanding = AccountOutstandingSerializer(read_only=True)
    period = PurchasePeriodSerializer(read_only=True)
    totals = PurchaseTotalsSerializer(read_only=True)
    items = PurchasedItemSerializer(many=True, read_only=True)


class DayBillSerializer(serializers.Serializer):
    """One bill in the day list. Read-only fields (all): id, number, time (when it
    was finalized), grand_total, payment_status, payment_mode (null on credit),
    status (FINALIZED / CANCELLED), credit_note (its number, or null)."""

    id = serializers.IntegerField(read_only=True)
    number = serializers.CharField(read_only=True)
    time = serializers.TimeField(read_only=True)
    grand_total = money()
    payment_status = serializers.ChoiceField(choices=PaymentStatus.choices, read_only=True)
    payment_mode = serializers.ChoiceField(
        choices=PaymentMode.choices, read_only=True, allow_null=True
    )
    status = serializers.ChoiceField(choices=InvoiceStatus.choices, read_only=True)
    credit_note = serializers.CharField(read_only=True, allow_null=True)


class PurchaseDaySerializer(serializers.Serializer):
    """One day with bills. Read-only fields (all): date, bills_count, amount,
    paid_amount, unpaid_amount, cancelled_bills (totals leave cancelled bills
    out), bills (all of the day's bills, cancelled ones marked), items (what was
    bought that day, cancelled bills left out)."""

    date = serializers.DateField(read_only=True)
    bills_count = serializers.IntegerField(read_only=True)
    amount = money()
    paid_amount = money()
    unpaid_amount = money()
    cancelled_bills = serializers.IntegerField(read_only=True)
    bills = DayBillSerializer(many=True, read_only=True)
    items = DayItemSerializer(many=True, read_only=True)


class PurchaseHistorySerializer(serializers.Serializer):
    """GET customers/{id}/purchases/: one page of days, newest first.
    Read-only fields (all): count (days with bills in the period), next,
    previous (page links), period and totals (the whole period, not just this
    page), results (the days)."""

    count = serializers.IntegerField(read_only=True)
    next = serializers.URLField(read_only=True, allow_null=True)
    previous = serializers.URLField(read_only=True, allow_null=True)
    period = PurchasePeriodSerializer(read_only=True)
    totals = PurchaseTotalsSerializer(read_only=True)
    results = PurchaseDaySerializer(many=True, read_only=True)
