"""
Django admin for the audit log: read-only, for users with `audit.view` (Owners).

Nothing can be added, changed or deleted here (the log is append-only;
see audit/models.py for the other safeguards).
"""

import json

from django.contrib import admin
from django.utils.html import format_html

from apps.accounts.admin import PermissionCodeReadOnlyAdmin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(PermissionCodeReadOnlyAdmin, admin.ModelAdmin):
    """Browse who did what, and when."""

    permission_code = "audit.view"
    list_display = [
        "timestamp",
        "actor_username",
        "actor_role",
        "action",
        "status",
        "target_repr",
        "ip_address",
    ]
    list_filter = ["status", "actor_role", "action"]
    search_fields = ["actor_username", "action", "target_repr"]
    date_hierarchy = "timestamp"
    ordering = ["-timestamp", "-id"]
    list_per_page = 100
    fields = [
        "timestamp",
        "actor",
        "actor_username",
        "actor_role",
        "action",
        "status",
        "target_type",
        "target_id",
        "target_repr",
        "changes_pretty",
        "metadata_pretty",
        "ip_address",
        "user_agent",
        "request_id",
    ]
    readonly_fields = fields

    @admin.display(description="Changes")
    def changes_pretty(self, obj):
        """`changes` as indented JSON."""
        return _pretty(obj.changes)

    @admin.display(description="Metadata")
    def metadata_pretty(self, obj):
        """`metadata` as indented JSON."""
        return _pretty(obj.metadata)


def _pretty(value):
    """Render a JSON value readably (escaped, in a <pre> block)."""
    return format_html("<pre>{}</pre>", json.dumps(value, indent=2, ensure_ascii=False))
