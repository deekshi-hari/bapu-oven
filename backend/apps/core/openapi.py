"""
OpenAPI (Swagger) helpers shared by every app.

* ErrorResponseSerializer - the one error format used by the whole API.
* error_response(...)     - document a specific error (status + codes + examples)
                            on a view: `responses={409: error_response(...)}`.
* add_common_error_responses - a drf-spectacular post-processing hook that adds
  the errors *every* endpoint can return, so views only list their own:
      400 VALIDATION_ERROR      operations with a request body or query filters
      401 NOT_AUTHENTICATED     operations that need a login
      403 PERMISSION_DENIED / PASSWORD_CHANGE_REQUIRED   (same)
      404 NOT_FOUND             operations with an {id}-style path parameter
      429 THROTTLED             every operation (rate limits)
  Responses a view already documents are left untouched.
"""

from drf_spectacular.utils import OpenApiExample, OpenApiResponse
from rest_framework import serializers

ERROR_COMPONENT = "ErrorResponse"
ERROR_REF = {"$ref": f"#/components/schemas/{ERROR_COMPONENT}"}


class ErrorBodySerializer(serializers.Serializer):
    """The inside of an error reply."""

    code = serializers.CharField(help_text="Stable UPPER_SNAKE code, e.g. INVALID_CREDENTIALS.")
    message = serializers.CharField(help_text="Human-readable message to show the user.")
    details = serializers.DictField(
        help_text="Extra information: field errors for VALIDATION_ERROR, "
        "`required` for PERMISSION_DENIED, `retry_after` for THROTTLED, ..."
    )


class ErrorResponseSerializer(serializers.Serializer):
    """Every error from this API has this shape."""

    error = ErrorBodySerializer()

    class Meta:
        ref_name = ERROR_COMPONENT


def _example(code: str, message: str, details: dict | None = None) -> dict:
    """The JSON body of an error reply."""
    return {"error": {"code": code, "message": message, "details": details or {}}}


def error_response(description: str, *examples: tuple) -> OpenApiResponse:
    """Document one error status on a view.

        responses={409: error_response("Rule broken",
                       ("LAST_OWNER", "There must always be at least one active Owner.")),}

    Each example is (code, message) or (code, message, details).
    """
    return OpenApiResponse(
        response=ErrorResponseSerializer,
        description=description,
        examples=[
            OpenApiExample(example[0], value=_example(*example), response_only=True)
            for example in examples
        ],
    )


# --- common errors added by the hook --------------------------------------------
_COMMON = {
    "400": (
        "Invalid input (field errors are in `details`).",
        {
            "VALIDATION_ERROR": _example(
                "VALIDATION_ERROR",
                "Some fields are invalid.",
                {"username": ["This field is required."]},
            )
        },
    ),
    "401": (
        "Not logged in, or the access token is missing, expired or revoked.",
        {
            "NOT_AUTHENTICATED": _example(
                "NOT_AUTHENTICATED", "Authentication credentials were not provided."
            ),
            "TOKEN_NOT_VALID": _example(
                "TOKEN_NOT_VALID",
                "Given token not valid for any token type",
                {"messages": [{"token_class": "AccessToken", "message": "Token is expired"}]},
            ),
            "PASSWORD_CHANGED": _example(
                "PASSWORD_CHANGED", "The user's password has been changed."
            ),
        },
    ),
    "403": (
        "Logged in, but not allowed: the role lacks the permission, or a "
        "temporary password must be changed first.",
        {
            "PERMISSION_DENIED": _example(
                "PERMISSION_DENIED",
                "You don't have permission to do this.",
                {"required": "users.manage"},
            ),
            "PASSWORD_CHANGE_REQUIRED": _example(
                "PASSWORD_CHANGE_REQUIRED",
                "You must change your temporary password before continuing.",
            ),
        },
    ),
    "404": (
        "No such object.",
        {"NOT_FOUND": _example("NOT_FOUND", "No User matches the given query.")},
    ),
    "429": (
        "Too many requests. Wait `details.retry_after` seconds (also in the Retry-After header).",
        {
            "THROTTLED": _example(
                "THROTTLED",
                "Request was throttled. Expected available in 42 seconds.",
                {"retry_after": 42},
            )
        },
    ),
}

# Static copy of ErrorResponseSerializer, used only if no view referenced it.
_ERROR_SCHEMA = {
    "type": "object",
    "description": "Every error from this API has this shape.",
    "properties": {
        "error": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "message": {"type": "string"},
                "details": {"type": "object", "additionalProperties": {}},
            },
            "required": ["code", "message", "details"],
        }
    },
    "required": ["error"],
}


def _response(status: str) -> dict:
    """An OpenAPI response object for one of the common errors."""
    description, examples = _COMMON[status]
    return {
        "description": description,
        "content": {
            "application/json": {
                "schema": ERROR_REF,
                "examples": {
                    name: {"value": value, "summary": name} for name, value in examples.items()
                },
            }
        },
    }


def add_common_error_responses(result, generator, request, public):
    """drf-spectacular post-processing hook (see SPECTACULAR_SETTINGS).

    Adds the errors every endpoint can return, based on what the operation
    looks like, without overwriting responses a view documented itself.
    """
    result.setdefault("components", {}).setdefault("schemas", {}).setdefault(
        ERROR_COMPONENT, _ERROR_SCHEMA
    )
    for path_item in result.get("paths", {}).values():
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            responses = operation.setdefault("responses", {})
            needs_login = any(operation.get("security") or [{}])  # [{}] = public
            parameters = operation.get("parameters", [])
            has_filters = any(p.get("in") == "query" for p in parameters)
            has_path_id = any(p.get("in") == "path" for p in parameters)

            wanted = ["429"]
            if "requestBody" in operation or has_filters:
                wanted.append("400")
            if needs_login:
                wanted += ["401", "403"]
            if has_path_id:
                wanted.append("404")
            for status in wanted:
                if status not in responses:
                    responses[status] = _response(status)
                    continue
                # The view documented this status itself: keep its text and examples,
                # and add the common examples it didn't mention (if it uses our format).
                content = responses[status].get("content", {}).get("application/json", {})
                if content.get("schema") == ERROR_REF:
                    common = _response(status)["content"]["application/json"]["examples"]
                    examples = content.setdefault("examples", {})
                    for name, example in common.items():
                        if name not in examples and not any(
                            e.get("value", {}).get("error", {}).get("code") == name
                            for e in examples.values()
                        ):
                            examples[name] = example
            operation["responses"] = dict(sorted(responses.items()))
    return result
