"""
Audit services: the single way every feature writes to the audit log.

    from apps.audit import actions
    from apps.audit.services import log_event

    log_event(actions.USER_CREATED, actor=request_user, target=new_user,
              changes={"role": [None, "CASHIER"]})

Call `log_event` *inside* the same `transaction.atomic()` block as the change
it describes: if the change is rolled back, the audit entry is too, so the log
never claims something happened that didn't.
"""

from django.db import models

from .context import get_request_context
from .models import AuditLog


def log_event(
    action: str,
    *,
    actor=None,
    target: models.Model | None = None,
    target_repr: str = "",
    changes: dict | None = None,
    metadata: dict | None = None,
    status: str = AuditLog.Status.SUCCESS,
) -> AuditLog:
    """Write one audit entry and return it.

    action       dotted code from apps/audit/actions.py, e.g. "user.role_changed".
    actor        the user who did it (None for unknown-user logins / system jobs).
                 Anonymous users are treated as None.
    target       the model instance the action was about (sets type, id, name).
    target_repr  readable name when there is no model instance (e.g. a role "Cashier").
                 Ignored if `target` is given.
    changes      {"field": [old, new]}; build it with `diff()`.
    metadata     any extra context: reason, attempted_username, ...
    status       AuditLog.Status.SUCCESS or FAILURE.

    IP address, user agent and request id come from the current request
    context. Secrets in `changes`/`metadata` are removed by the model.
    """
    if actor is not None and not getattr(actor, "is_authenticated", False):
        actor = None

    ctx = get_request_context()
    entry = AuditLog(
        action=action,
        actor=actor,
        status=status,
        target_repr=target_repr,
        changes=changes or {},
        metadata=metadata or {},
        ip_address=ctx.ip_address,
        user_agent=ctx.user_agent,
        request_id=ctx.request_id,
    )
    if target is not None:
        entry.set_target(target)
    entry.save()
    return entry


def snapshot(instance: models.Model, fields) -> dict:
    """Current values of `fields` on `instance`, for use as `before`/`after` in `diff()`."""
    return {name: getattr(instance, name) for name in fields}


def diff(before: dict, after: dict, fields=None) -> dict:
    """Build the `changes` dict {"field": [old, new]} for fields whose value changed.

    `fields` limits which keys are compared (default: every key in either dict).
    Values are made JSON-friendly (dates/decimals/UUIDs become strings).
    Sensitive keys (password, tokens, ...) are dropped by the AuditLog model.
    """
    keys = fields if fields is not None else sorted(set(before) | set(after))
    return {
        key: [_jsonable(before.get(key)), _jsonable(after.get(key))]
        for key in keys
        if before.get(key) != after.get(key)
    }


def _jsonable(value):
    """Turn a model field value into something JSONField can store as-is."""
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, models.Model):
        return value.pk
    return str(value)
