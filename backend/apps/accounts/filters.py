"""
Filters for the staff list: GET /api/v1/users/ (BACKEND_PLAN.md → F1.8).

Query parameters (all optional, combine freely):
  ?role=CASHIER                     one role
  ?role__in=CASHIER,EMPLOYEE        several roles (comma-separated)
  ?is_active=true|false             active or deactivated accounts
  ?is_locked=true|false             login currently locked after failed attempts
  ?must_change_password=true|false  still on a temporary password
  ?joined_from=2025-04-01           date_joined on/after (shop-local date)
  ?joined_to=2025-04-30             date_joined on/before
Free-text search (?search=) and sorting (?ordering=) are set on the view.
"""

import django_filters
from django.utils import timezone

from .models import Role, User


class CharInFilter(django_filters.BaseInFilter, django_filters.CharFilter):
    """A comma-separated list of values: ?role__in=CASHIER,EMPLOYEE."""


class UserFilter(django_filters.FilterSet):
    """Filters for the Owner's staff list."""

    role = django_filters.ChoiceFilter(choices=Role.choices, help_text="One role.")
    role__in = CharInFilter(
        field_name="role", lookup_expr="in", help_text="Several roles, comma-separated."
    )
    is_active = django_filters.BooleanFilter(help_text="false = deactivated accounts.")
    is_locked = django_filters.BooleanFilter(
        method="filter_is_locked", help_text="Login currently locked after failed attempts."
    )
    must_change_password = django_filters.BooleanFilter(help_text="Still on a temporary password.")
    joined_from = django_filters.DateFilter(
        field_name="date_joined__date", lookup_expr="gte", help_text="Joined on/after (YYYY-MM-DD)."
    )
    joined_to = django_filters.DateFilter(
        field_name="date_joined__date",
        lookup_expr="lte",
        help_text="Joined on/before (YYYY-MM-DD).",
    )

    class Meta:
        model = User
        fields = ["role", "is_active", "must_change_password"]

    def filter_is_locked(self, queryset, name, value):
        """Locked = locked_until is in the future (an expired lock counts as unlocked)."""
        now = timezone.now()
        if value is True:
            return queryset.filter(locked_until__gt=now)
        if value is False:
            return queryset.exclude(locked_until__gt=now)
        return queryset
