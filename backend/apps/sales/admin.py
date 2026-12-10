"""
Read-only Django admin for billing (Owners only; visibility follows
`sales.view_history`). Bills and credit notes can never be changed anyway;
carts are drafts that belong to the billing screens, so they are read-only here too.
"""

from django.contrib import admin

from apps.accounts.admin import PermissionCodeReadOnlyAdmin

from .models import (
    Cart,
    CartItem,
    CreditNote,
    CreditNoteLine,
    DocumentSequence,
    Invoice,
    InvoiceLine,
)

VIEW = "sales.view_history"


class _ReadOnlyInline(admin.TabularInline):
    """Lines shown under their document; nothing can be added or changed."""

    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        """Never."""
        return False

    def has_change_permission(self, request, obj=None):
        """Never."""
        return False


class InvoiceLineInline(_ReadOnlyInline):
    model = InvoiceLine
    fields = [
        "line_no",
        "product_name",
        "quantity",
        "unit_symbol",
        "unit_price",
        "discount_amount",
        "bill_discount_share",
        "net_amount",
    ]
    readonly_fields = fields


class CreditNoteLineInline(_ReadOnlyInline):
    model = CreditNoteLine
    fields = ["line_no", "product_name", "quantity", "unit_symbol", "unit_price", "net_amount"]
    readonly_fields = fields


class CartItemInline(_ReadOnlyInline):
    model = CartItem
    fields = ["position", "product", "quantity", "discount_type", "discount_value"]
    readonly_fields = fields


@admin.register(Invoice)
class InvoiceAdmin(PermissionCodeReadOnlyAdmin, admin.ModelAdmin):
    """Finalized bills (read-only)."""

    permission_code = VIEW
    list_display = [
        "number",
        "invoice_date",
        "customer_name",
        "grand_total",
        "payment_status",
        "payment_mode",
        "status",
    ]
    list_filter = ["status", "payment_status", "payment_mode", "channel", "invoice_date"]
    search_fields = ["number", "customer_name", "customer_code"]
    date_hierarchy = "invoice_date"
    inlines = [InvoiceLineInline]


@admin.register(CreditNote)
class CreditNoteAdmin(PermissionCodeReadOnlyAdmin, admin.ModelAdmin):
    """Credit notes (read-only)."""

    permission_code = VIEW
    list_display = ["number", "note_date", "invoice", "customer_name", "amount", "refund_mode"]
    list_filter = ["refund_mode", "invoice_was"]
    search_fields = ["number", "invoice__number", "customer_name"]
    inlines = [CreditNoteLineInline]


@admin.register(Cart)
class CartAdmin(PermissionCodeReadOnlyAdmin, admin.ModelAdmin):
    """Carts (read-only)."""

    permission_code = VIEW
    list_display = ["id", "status", "customer", "label", "created_by", "updated_at"]
    list_filter = ["status"]
    inlines = [CartItemInline]


@admin.register(DocumentSequence)
class DocumentSequenceAdmin(PermissionCodeReadOnlyAdmin, admin.ModelAdmin):
    """Bill number counters (read-only)."""

    permission_code = VIEW
    list_display = ["series", "fy_start_year", "last_number"]
