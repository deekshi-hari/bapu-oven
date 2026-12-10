"""
Filters for the billing lists (BACKEND_PLAN.md → BILLING B.11).

Carts:        ?status= &customer= &mine=true
Bills:        ?date_from= &date_to= &customer= &channel= &payment_status= &payment_mode=
              &status= &overdue=true &number=
Credit notes: ?date_from= &date_to= &customer= &refund_mode= &invoice_was=
Dates are shop-local (YYYY-MM-DD). Search and ordering are set on the views.
"""

import django_filters
from django.utils import timezone

from .models import (
    Cart,
    CartStatus,
    Channel,
    CreditNote,
    Invoice,
    InvoiceStatus,
    PaymentMode,
    PaymentStatus,
    RefundMode,
)


class CartFilter(django_filters.FilterSet):
    """Filters for GET sales/carts/ (without `status`: open and held carts)."""

    status = django_filters.ChoiceFilter(choices=CartStatus.choices, help_text="Cart status.")
    customer = django_filters.NumberFilter(field_name="customer_id", help_text="Customer id.")
    mine = django_filters.BooleanFilter(method="filter_mine", help_text="true = carts I started.")

    class Meta:
        model = Cart
        fields = ["status", "customer"]

    def filter_mine(self, queryset, name, value):
        """Carts started by the logged-in user (or by others, with false)."""
        user = getattr(self.request, "user", None)
        if value is None or user is None:
            return queryset
        return queryset.filter(created_by=user) if value else queryset.exclude(created_by=user)


class InvoiceFilter(django_filters.FilterSet):
    """Filters for GET sales/invoices/."""

    date_from = django_filters.DateFilter(
        field_name="invoice_date", lookup_expr="gte", help_text="Bill date on/after (YYYY-MM-DD)."
    )
    date_to = django_filters.DateFilter(
        field_name="invoice_date", lookup_expr="lte", help_text="Bill date on/before (YYYY-MM-DD)."
    )
    customer = django_filters.NumberFilter(field_name="customer_id", help_text="Customer id.")
    channel = django_filters.ChoiceFilter(choices=Channel.choices, help_text="RETAIL or WHOLESALE.")
    payment_status = django_filters.ChoiceFilter(
        choices=PaymentStatus.choices, help_text="PAID or CREDIT."
    )
    payment_mode = django_filters.ChoiceFilter(
        choices=PaymentMode.choices, help_text="CASH or UPI."
    )
    status = django_filters.ChoiceFilter(
        choices=InvoiceStatus.choices, help_text="FINALIZED or CANCELLED."
    )
    overdue = django_filters.BooleanFilter(
        method="filter_overdue", help_text="true = unpaid bills past their due date."
    )
    number = django_filters.CharFilter(
        field_name="number",
        lookup_expr="icontains",
        help_text="Part of the bill number, e.g. WS26.",
    )

    class Meta:
        model = Invoice
        fields = ["channel", "payment_status", "payment_mode", "status"]

    def filter_overdue(self, queryset, name, value):
        """Overdue = finalized, still on credit, due date before today."""
        overdue = {
            "status": InvoiceStatus.FINALIZED,
            "payment_status": PaymentStatus.CREDIT,
            "due_date__lt": timezone.localdate(),
        }
        if value is True:
            return queryset.filter(**overdue)
        if value is False:
            return queryset.exclude(**overdue)
        return queryset


class CreditNoteFilter(django_filters.FilterSet):
    """Filters for GET sales/credit-notes/."""

    date_from = django_filters.DateFilter(
        field_name="note_date", lookup_expr="gte", help_text="On/after (YYYY-MM-DD)."
    )
    date_to = django_filters.DateFilter(
        field_name="note_date", lookup_expr="lte", help_text="On/before (YYYY-MM-DD)."
    )
    customer = django_filters.NumberFilter(field_name="customer_id", help_text="Customer id.")
    refund_mode = django_filters.ChoiceFilter(
        choices=RefundMode.choices, help_text="CASH, UPI or NONE."
    )
    invoice_was = django_filters.ChoiceFilter(
        choices=PaymentStatus.choices, help_text="Was the bill PAID or on CREDIT."
    )

    class Meta:
        model = CreditNote
        fields = ["refund_mode", "invoice_was"]
