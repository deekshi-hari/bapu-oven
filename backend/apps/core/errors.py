"""
`DomainError`: raised by services when a business rule is broken.

Kept in its own module with no DRF view imports, so models and permission
classes can import it without an import loop (DRF imports the default
permission classes while its own views module is loading). The API renders
it through `apps.core.exceptions.api_exception_handler`.
"""

from rest_framework import status


class DomainError(Exception):
    """A business rule was broken (e.g. editing a finalized invoice)."""

    code = "DOMAIN_ERROR"
    status_code = status.HTTP_409_CONFLICT
    default_message = "The request conflicts with a business rule."

    def __init__(self, message=None, *, code=None, details=None, status_code=None):
        self.message = message or self.default_message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)


# ---------------------------------------------------------------------------
# Helpers shared by the services of every app
# ---------------------------------------------------------------------------
def bad_request(code: str, message: str, details: dict | None = None) -> DomainError:
    """A 400 DomainError: input that only a service can recognise as wrong."""
    return DomainError(
        message, code=code, details=details or {}, status_code=status.HTTP_400_BAD_REQUEST
    )


def field_errors(errors: dict, message: str = "Some fields are invalid.") -> DomainError:
    """A 400 VALIDATION_ERROR with per-field messages: {"field": ["message", ...]}."""
    return bad_request("VALIDATION_ERROR", message, errors)


def full_clean_or_400(instance, exclude=None) -> None:
    """Run a model's own validation (lengths, decimals, choices, constraints) and
    turn Django's ValidationError into a 400 VALIDATION_ERROR."""
    from django.core.exceptions import ValidationError

    try:
        instance.full_clean(exclude=exclude)
    except ValidationError as exc:
        raise field_errors(exc.message_dict) from exc


def make_warning(code: str, message: str, **details) -> dict:
    """A non-blocking warning returned in a reply's `warnings` list."""
    return {"code": code, "message": message, "details": details}
