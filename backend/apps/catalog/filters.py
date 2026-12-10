"""
Filters for the catalogue lists (BACKEND_PLAN.md → PRODUCTS P.10).

Units:      ?is_active= &allow_decimal=
Categories: ?is_active=
Products:   ?category= &unit= &unit_code= &is_active= &sold_retail= &sold_wholesale=
            &is_manufactured= &is_pack= &pack_of= &retail_price_min= &retail_price_max=
            &wholesale_price_min= &wholesale_price_max=
Free-text search (?search=) and sorting (?ordering=) are set on the views.
"""

import django_filters

from .models import Category, Product, Unit


class UnitFilter(django_filters.FilterSet):
    """Filters for GET catalog/units/."""

    is_active = django_filters.BooleanFilter(help_text="false = deactivated units.")
    allow_decimal = django_filters.BooleanFilter(
        help_text="true = weight units (KG), false = whole units (PCS)."
    )

    class Meta:
        model = Unit
        fields = ["is_active", "allow_decimal"]


class CategoryFilter(django_filters.FilterSet):
    """Filters for GET catalog/categories/."""

    is_active = django_filters.BooleanFilter(help_text="false = deactivated categories.")

    class Meta:
        model = Category
        fields = ["is_active"]


class ProductFilter(django_filters.FilterSet):
    """Filters for GET catalog/products/ (and its CSV export)."""

    category = django_filters.NumberFilter(field_name="category_id", help_text="Category id.")
    unit = django_filters.NumberFilter(field_name="unit_id", help_text="Unit id.")
    unit_code = django_filters.CharFilter(
        field_name="unit__code", lookup_expr="iexact", help_text="Unit code, e.g. KG."
    )
    is_active = django_filters.BooleanFilter(help_text="false = deactivated products.")
    sold_retail = django_filters.BooleanFilter(help_text="Sold to walk-in customers.")
    sold_wholesale = django_filters.BooleanFilter(
        help_text="Sold to wholesale customers (true = the wholesale rate card)."
    )
    is_manufactured = django_filters.BooleanFilter(help_text="Made in the bakery.")
    is_pack = django_filters.BooleanFilter(
        field_name="pack_of", lookup_expr="isnull", exclude=True,
        help_text="true = fixed-weight packs only, false = no packs.",
    )  # fmt: skip
    pack_of = django_filters.NumberFilter(
        field_name="pack_of_id", help_text="Packs of this weighed product (id)."
    )
    retail_price_min = django_filters.NumberFilter(
        field_name="retail_price", lookup_expr="gte", help_text="Retail price ≥ this."
    )
    retail_price_max = django_filters.NumberFilter(
        field_name="retail_price", lookup_expr="lte", help_text="Retail price ≤ this."
    )
    wholesale_price_min = django_filters.NumberFilter(
        field_name="wholesale_price", lookup_expr="gte", help_text="Wholesale price ≥ this."
    )
    wholesale_price_max = django_filters.NumberFilter(
        field_name="wholesale_price", lookup_expr="lte", help_text="Wholesale price ≤ this."
    )

    class Meta:
        model = Product
        fields = ["is_active", "sold_retail", "sold_wholesale", "is_manufactured"]
