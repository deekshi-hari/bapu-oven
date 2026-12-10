"""
Per-request context for the audit log (IP address, user agent, request id).

`AuditContextMiddleware` (added with the API layer) fills this in for every
HTTP request. Services never need the `request` object: `log_event()` reads
the current context from here. Outside a request (management commands,
tests) the context is empty unless `request_context(...)` is used.

A ContextVar is used instead of a thread-local so it is also correct under
async servers.
"""

import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field


@dataclass(frozen=True)
class RequestContext:
    """What we know about the HTTP request that triggered an action."""

    ip_address: str | None = None
    user_agent: str = ""
    request_id: uuid.UUID | None = field(default=None)


_EMPTY = RequestContext()
_current: ContextVar[RequestContext] = ContextVar("audit_request_context", default=_EMPTY)


def get_request_context() -> RequestContext:
    """Return the context of the request being handled (empty if none)."""
    return _current.get()


def set_request_context(ctx: RequestContext):
    """Install `ctx` as the current context. Returns a token for `reset_request_context`."""
    return _current.set(ctx)


def reset_request_context(token) -> None:
    """Restore the context that was active before `set_request_context` returned `token`."""
    _current.reset(token)


@contextmanager
def request_context(ip_address=None, user_agent="", request_id=None):
    """Run a block with a given request context, e.g. in tests or scripts:

    with request_context(ip_address="192.168.1.20"):
        services.create_user(...)
    """
    token = set_request_context(
        RequestContext(ip_address=ip_address, user_agent=user_agent, request_id=request_id)
    )
    try:
        yield
    finally:
        reset_request_context(token)
