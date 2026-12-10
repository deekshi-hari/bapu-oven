"""
One error format for the whole API:

    {"error": {"code": "CREDIT_LIMIT_EXCEEDED", "message": "...", "details": {...}}}

Business rules raise `DomainError` (or a subclass) from service functions;
DRF's own errors (validation, auth, 404, throttling) are converted to the
same shape by `api_exception_handler`.
"""

import math

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from .errors import DomainError  # re-exported: `from apps.core.exceptions import DomainError`

__all__ = ["DomainError", "api_exception_handler"]


# Map DRF exception classes to stable, UPPER_SNAKE error codes.
_DRF_CODES = {
    exceptions.ValidationError: "VALIDATION_ERROR",
    exceptions.ParseError: "PARSE_ERROR",
    exceptions.AuthenticationFailed: "AUTHENTICATION_FAILED",
    exceptions.NotAuthenticated: "NOT_AUTHENTICATED",
    exceptions.PermissionDenied: "PERMISSION_DENIED",
    exceptions.NotFound: "NOT_FOUND",
    exceptions.MethodNotAllowed: "METHOD_NOT_ALLOWED",
    exceptions.NotAcceptable: "NOT_ACCEPTABLE",
    exceptions.UnsupportedMediaType: "UNSUPPORTED_MEDIA_TYPE",
    exceptions.Throttled: "THROTTLED",
}


def _code_for(exc):
    for cls in type(exc).__mro__:
        if cls in _DRF_CODES:
            return _DRF_CODES[cls]
    return "ERROR"


def _message_for(exc, data):
    if isinstance(exc, exceptions.ValidationError):
        return "Some fields are invalid."
    if isinstance(data, dict) and "detail" in data:
        return str(data["detail"])
    return str(exc)


def api_exception_handler(exc, context):
    if isinstance(exc, DomainError):
        body = {"error": {"code": exc.code, "message": exc.message, "details": exc.details}}
        return Response(body, status=exc.status_code)

    # Let DRF translate Http404 / Django PermissionDenied / APIException first.
    response = drf_exception_handler(exc, context)
    if response is None:
        return None  # unexpected error -> Django's 500 handling + logging

    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()

    data = response.data
    details = {}
    if isinstance(exc, exceptions.ValidationError):
        details = data if isinstance(data, dict) else {"non_field_errors": data}
    elif isinstance(data, dict):
        details = {k: v for k, v in data.items() if k != "detail"}
    if isinstance(exc, exceptions.Throttled) and exc.wait is not None:
        # Seconds until the next attempt is allowed (also in the Retry-After header).
        details["retry_after"] = math.ceil(exc.wait)

    # Authentication errors carry a more specific code (simplejwt's "token_not_valid",
    # "no_active_account" ...). Only look for it on authentication errors: on a
    # validation error, data["code"] is the error list of a *field* called "code".
    code = _code_for(exc)
    if code in {"AUTHENTICATION_FAILED", "NOT_AUTHENTICATED"}:
        sub_code = data.get("code") if isinstance(data, dict) else None
        if not isinstance(sub_code, str):
            sub_code = exc.get_codes() if isinstance(exc.get_codes(), str) else None
        if sub_code and sub_code not in {"authentication_failed", "not_authenticated"}:
            code = sub_code.upper()
            details.pop("code", None)

    response.data = {
        "error": {"code": code, "message": _message_for(exc, data), "details": details}
    }
    return response
