"""Audit log serializers (BACKEND_PLAN.md → Feature1 → F1.7)."""

from rest_framework import serializers

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    """One audit entry (GET audit-logs/ and audit-logs/{id}/, Owner: audit.view).

    The audit log is append-only, so this serializer is output only.

    Writable fields:
        none - entries are written only by the services (`log_event`).
    Read-only fields (all of them):
        id
        timestamp        - when it happened (shop-local time in the response).
        actor            - id of the user who did it (null for failed logins
                           with an unknown username, and for system jobs).
        actor_username   - username at the time (kept even if renamed later).
        actor_role       - role at the time.
        action           - dotted code, e.g. "user.role_changed".
        status           - "SUCCESS" or "FAILURE".
        target_type      - what kind of object, e.g. "accounts.user" (null if none).
        target_id        - that object's id ("" if none).
        target_repr      - readable name, e.g. "ravi" or "Role: Cashier".
        changes          - {"field": [old, new]}.
        metadata         - extra context, e.g. {"reason": "Left the job"}.
        ip_address       - where the request came from.
        user_agent       - browser / device.
        request_id       - links all entries made by one API request.
    """

    target_type = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "timestamp",
            "actor",
            "actor_username",
            "actor_role",
            "action",
            "status",
            "target_type",
            "target_id",
            "target_repr",
            "changes",
            "metadata",
            "ip_address",
            "user_agent",
            "request_id",
        ]
        read_only_fields = fields

    def get_target_type(self, obj) -> str | None:
        """The target's kind as "app_label.model" (e.g. "accounts.user"), or None."""
        if obj.target_type_id is None:
            return None
        return f"{obj.target_type.app_label}.{obj.target_type.model}"
