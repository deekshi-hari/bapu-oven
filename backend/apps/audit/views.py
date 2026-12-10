"""
Audit log API (BACKEND_PLAN.md → Feature1 → F1.8). Owner only (`audit.view`).

  GET /api/v1/audit-logs/        newest first, paginated; filters in audit/filters.py
  GET /api/v1/audit-logs/{id}/   one entry

Read-only: entries are written only by the services and can never be changed
or deleted, so POST/PUT/PATCH/DELETE answer 405.
"""

from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import viewsets

from apps.accounts.permissions import ActionPermissionMixin

from .filters import AuditLogFilter
from .models import AuditLog
from .serializers import AuditLogSerializer

_ENTRY = {
    "id": 9,
    "timestamp": "2025-06-01T09:10:23+05:30",
    "actor": 1,
    "actor_username": "owner",
    "actor_role": "OWNER",
    "action": "user.role_changed",
    "status": "SUCCESS",
    "target_type": "accounts.user",
    "target_id": "2",
    "target_repr": "Ravi Kumar",
    "changes": {"role": ["CASHIER", "MANAGER"]},
    "metadata": {},
    "ip_address": "192.168.1.20",
    "user_agent": "Mozilla/5.0 ...",
    "request_id": "3f1c2a8e-6b1d-4f0a-9d1e-2b7c5e8a9f01",
}


@extend_schema_view(
    list=extend_schema(
        tags=["audit"],
        summary="Audit log",
        description=(
            "Who did what, and when, newest first. Filter with the parameters below; `search` "
            "looks in the username, action and target name; `ordering` accepts `timestamp`, "
            "`action`, `actor_username`. Actions so far: `auth.login`, `auth.logout`, "
            "`auth.password_changed`, `auth.account_locked`, `user.created`, `user.updated`, "
            "`user.role_changed`, `user.deactivated`, `user.activated`, `user.password_reset`, "
            "`user.unlocked`, `role.permissions_changed`, `permission.denied`."
        ),
    ),
    retrieve=extend_schema(
        tags=["audit"],
        summary="One audit entry",
        examples=[OpenApiExample("Role change", value=_ENTRY, response_only=True)],
    ),
)
class AuditLogViewSet(ActionPermissionMixin, viewsets.ReadOnlyModelViewSet):
    """Who did what, and when. Search looks in the username, action and target name."""

    queryset = AuditLog.objects.select_related("target_type")
    serializer_class = AuditLogSerializer
    filterset_class = AuditLogFilter
    search_fields = ["actor_username", "action", "target_repr"]
    ordering_fields = ["timestamp", "action", "actor_username"]
    ordering = ["-timestamp", "-id"]
    required_permissions = {"list": "audit.view", "retrieve": "audit.view"}
