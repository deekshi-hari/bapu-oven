"""
Read-only Django admin for the catalogue (BACKEND_PLAN.md → PRODUCTS P.11).

Like Feature 1: only Owners can open /admin/, visibility follows the
permission code `catalog.view`, and nothing can be added, changed or deleted
here. Changes go through the API, where the rules and audit log apply.
"""

from django.contrib import admin

from apps.accounts.admin import PermissionCodeReadOnlyAdmin

from .models import Category, Product, Unit


@admin.register(Unit)
class UnitAdmin(PermissionCodeReadOnlyAdmin, admin.ModelAdmin):
    """Units of sale (read-only)."""

    permission_code = "catalog.view"
    list_display = ["code", "name", "symbol", "allow_decimal", "decimal_places", "is_active"]
    list_filter = ["is_active", "allow_decimal"]
    search_fields = ["code", "name"]


@admin.register(Category)
class CategoryAdmin(PermissionCodeReadOnlyAdmin, admin.ModelAdmin):
    """Categories (read-only)."""

    permission_code = "catalog.view"
    list_display = ["name", "sort_order", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["name"]


@admin.register(Product)
class ProductAdmin(PermissionCodeReadOnlyAdmin, admin.ModelAdmin):
    """Products and their prices (read-only)."""

    permission_code = "catalog.view"
    list_display = [
        "code",
        "name",
        "category",
        "unit",
        "retail_price",
        "wholesale_price",
        "pack_of",
        "pack_weight",
        "is_active",
    ]
    list_filter = ["is_active", "category", "unit", "sold_retail", "sold_wholesale"]
    search_fields = ["code", "name"]
    list_select_related = ["category", "unit", "pack_of"]
