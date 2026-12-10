"""
Read-only Django admin for customers (BACKEND_PLAN.md → PRODUCTS P.11).

Only Owners can open /admin/; visibility follows `customers.view`; nothing can
be added, changed or deleted here (use the API: rules + audit log).
"""

from django.contrib import admin

from apps.accounts.admin import PermissionCodeReadOnlyAdmin

from .models import Customer


@admin.register(Customer)
class CustomerAdmin(PermissionCodeReadOnlyAdmin, admin.ModelAdmin):
    """The walk-in customer and wholesale customers (read-only)."""

    permission_code = "customers.view"
    list_display = [
        "code",
        "name",
        "phone",
        "credit_limit",
        "credit_hold",
        "outstanding_balance",
        "is_walk_in",
        "is_active",
    ]
    list_filter = ["is_active", "credit_hold", "is_walk_in"]
    search_fields = ["code", "name", "phone", "alt_phone", "contact_person"]
