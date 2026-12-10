"""
Filters for the audit log: GET /api/v1/audit-logs/ (BACKEND_PLAN.md → F1.8).

Query parameters (all optional, combine freely):
  ?action=user.role_changed          exact action code
  ?action_prefix=user.               every action starting with this (e.g. all user actions)
  ?status=SUCCESS|FAILURE
  ?actor=4                           by the user's id
  ?actor_username=ravi               by the username recorded at the time (ignores case)
  ?target_type=accounts.user         what kind of object ("app_label.model")
  ?target_id=7                       which object (use with target_type)
  ?request_id=<uuid>                 everything done by one API request
  ?date_from=2025-04-01              on/after this shop-local date
  ?date_to=2025-04-30                on/before this shop-local date
Free-text search (?search=) and sorting (?ordering=) are set on the view.

Dates use the shop's time zone (Asia/Kolkata), so ?date_from=2025-04-01
starts at local midnight, not UTC midnight.
"""

import django_filters
from django.contrib.contenttypes.models import ContentType

from .models import AuditLog


class AuditLogFilter(django_filters.FilterSet):
    """Filters for the Owner's audit log screen."""

    action = django_filters.CharFilter(help_text="Exact action code, e.g. user.role_changed.")
    action_prefix = django_filters.CharFilter(
        field_name="action", lookup_expr="startswith", help_text="Actions starting with, e.g. user."
    )
    status = django_filters.ChoiceFilter(
        choices=AuditLog.Status.choices, help_text="SUCCESS or FAILURE."
    )
    actor = django_filters.NumberFilter(
        field_name="actor_id", help_text="Id of the user who acted."
    )
    actor_username = django_filters.CharFilter(
        lookup_expr="iexact", help_text="Username at the time (ignores case)."
    )
    target_type = django_filters.CharFilter(
        method="filter_target_type", help_text="Kind of object, e.g. accounts.user."
    )
    target_id = django_filters.CharFilter(help_text="Id of the object (use with target_type).")
    request_id = django_filters.UUIDFilter(help_text="All entries from one API request.")
    date_from = django_filters.DateFilter(
        field_name="timestamp__date",
        lookup_expr="gte",
        help_text="On/after, shop-local (YYYY-MM-DD).",
    )
    date_to = django_filters.DateFilter(
        field_name="timestamp__date",
        lookup_expr="lte",
        help_text="On/before, shop-local (YYYY-MM-DD).",
    )

    class Meta:
        model = AuditLog
        fields = ["action", "status", "target_id", "request_id"]

    def filter_target_type(self, queryset, name, value):
        """Turn "accounts.user" into the matching ContentType. Unknown → no results."""
        app_label, _, model = value.strip().lower().partition(".")
        content_type = ContentType.objects.filter(app_label=app_label, model=model).first()
        if content_type is None:
            return queryset.none()
        return queryset.filter(target_type=content_type)
