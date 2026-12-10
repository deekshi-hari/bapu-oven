"""
Filters for the customer list (BACKEND_PLAN.md → PRODUCTS P.10).

?is_active= &credit_hold= &credit_status=ON_HOLD|OVERDUE|OVER_LIMIT|NEAR_LIMIT|CASH_CUSTOMER|OK
The walk-in customer is left out unless ?include_walk_in=true (handled by the view).
Free-text search (?search=) and sorting (?ordering=) are set on the view.
"""

import django_filters

from . import services
from .models import Customer


class CustomerFilter(django_filters.FilterSet):
    """Filters for GET customers/ (and its CSV export)."""

    is_active = django_filters.BooleanFilter(help_text="false = deactivated customers.")
    credit_hold = django_filters.BooleanFilter(help_text="true = customers on credit hold.")
    credit_status = django_filters.ChoiceFilter(
        choices=[(s, s) for s in services.CREDIT_STATUSES],
        method="filter_credit_status",
        help_text="Customers whose credit status is this.",
    )

    class Meta:
        model = Customer
        fields = ["is_active", "credit_hold"]

    def filter_credit_status(self, queryset, name, value):
        """The status is worked out in Python (it combines hold, limit, outstanding
        and overdue); fine for the shop's 30-35 customers."""
        matching = [
            c.pk
            for c in queryset
            if not c.is_walk_in and services.credit_status(c)["status"] == value
        ]
        return queryset.filter(pk__in=matching)
