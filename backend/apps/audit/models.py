"""
Audit log data model (BACKEND_PLAN.md → Feature1 → F1.4).

The audit log is append-only. That is enforced in four places:
  1. AuditLog.save() refuses to update an existing row; AuditLog.delete() refuses.
  2. AuditLogQuerySet blocks .update() / .delete() (and so bulk_update too).
  3. The admin is read-only (added together with the audit admin/API).
  4. SQLite triggers abort any UPDATE/DELETE (migration 0002).

Secrets never get stored: keys such as "password", "refresh", "access" or
anything containing "token"/"secret" are removed from `changes`/`metadata`,
and any value that looks like a JWT is masked.
"""

import re

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone

from apps.core.errors import DomainError

APPEND_ONLY_MESSAGE = "The audit log is append-only: entries can't be changed or deleted."

_SENSITIVE_EXACT = {"password", "old_password", "new_password", "refresh", "access"}
_SENSITIVE_PARTS = ("token", "secret")
_JWT_RE = re.compile(r"^eyJ[\w-]+\.[\w-]+\.[\w-]*$")
REDACTED = "[redacted]"


def _is_sensitive_key(key) -> bool:
    k = str(key).lower()
    return k in _SENSITIVE_EXACT or any(part in k for part in _SENSITIVE_PARTS)


def scrub(value):
    """Return a copy of `value` with secrets removed (dicts/lists, any depth)."""
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items() if not _is_sensitive_key(k)}
    if isinstance(value, list | tuple):
        return [scrub(v) for v in value]
    if isinstance(value, str) and _JWT_RE.match(value):
        return REDACTED
    return value


def _truncate(text: str, length: int) -> str:
    text = text or ""
    return text if len(text) <= length else text[: length - 1] + "…"


class AppendOnlyError(DomainError):
    code = "AUDIT_LOG_APPEND_ONLY"
    default_message = APPEND_ONLY_MESSAGE


class AuditLogQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise AppendOnlyError()

    def delete(self):
        raise AppendOnlyError()

    def for_target(self, obj):
        return self.filter(
            target_type=ContentType.objects.get_for_model(obj), target_id=str(obj.pk)
        )


class AuditLog(models.Model):
    class Status(models.TextChoices):
        SUCCESS = "SUCCESS", "Success"
        FAILURE = "FAILURE", "Failure"

    timestamp = models.DateTimeField(default=timezone.now, db_index=True, editable=False)

    # Who did it. Null for failed logins with an unknown username and for system jobs.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="audit_entries",
    )
    # Copied at the time, so old entries still read correctly after a rename/role change.
    actor_username = models.CharField(max_length=150, blank=True)
    actor_role = models.CharField(max_length=20, blank=True)

    # What happened: dotted code from apps/audit/actions.py, e.g. "user.role_changed".
    action = models.CharField(max_length=64, db_index=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SUCCESS)

    # What it happened to (a user now; invoices, payments, ... in later features).
    target_type = models.ForeignKey(
        ContentType, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    target_id = models.CharField(max_length=64, blank=True)
    target_repr = models.CharField(max_length=200, blank=True)

    changes = models.JSONField(default=dict, blank=True)  # {"field": [old, new]}
    metadata = models.JSONField(default=dict, blank=True)  # reason, attempted_username, ...

    # Request context
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    request_id = models.UUIDField(null=True, blank=True, db_index=True)

    objects = AuditLogQuerySet.as_manager()

    class Meta:
        ordering = ["-timestamp", "-id"]
        indexes = [
            models.Index(fields=["action", "timestamp"], name="audit_action_time_idx"),
            models.Index(fields=["target_type", "target_id"], name="audit_target_idx"),
            models.Index(fields=["actor", "timestamp"], name="audit_actor_time_idx"),
        ]

    def __str__(self):
        who = self.actor_username or "system"
        what = f" → {self.target_repr}" if self.target_repr else ""
        return f"{self.timestamp:%Y-%m-%d %H:%M:%S} {who} {self.action}{what} [{self.status}]"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise AppendOnlyError()
        if self.actor_id and not self.actor_username:
            self.actor_username = self.actor.get_username()
            self.actor_role = getattr(self.actor, "role", "") or ""
        self.changes = scrub(self.changes or {})
        self.metadata = scrub(self.metadata or {})
        self.target_repr = _truncate(self.target_repr, 200)
        self.user_agent = _truncate(self.user_agent, 255)
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError()

    def set_target(self, obj) -> None:
        """Point this entry at a model instance (type, id and a readable name)."""
        self.target_type = ContentType.objects.get_for_model(obj)
        self.target_id = str(obj.pk)
        self.target_repr = _truncate(str(obj), 200)
