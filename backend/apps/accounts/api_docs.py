"""
Swagger/OpenAPI documentation for the accounts endpoints.

Kept out of views.py so the views stay short. Each constant is a
drf-spectacular decorator applied to one view in views.py. Errors that every
endpoint can return (400 validation, 401, 403, 404, 429) are added
automatically by apps/core/openapi.py; only endpoint-specific errors are
listed here.
"""

from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)

from apps.core.openapi import error_response

from .models import Role
from .serializers import (
    ChangePasswordSerializer,
    DeactivateSerializer,
    ForgotPasswordSerializer,
    LoginSerializer,
    LogoutSerializer,
    MeSerializer,
    PermissionGroupSerializer,
    RefreshSerializer,
    RolePermissionsUpdateSerializer,
    RoleSerializer,
    UserCreateSerializer,
    UserDetailSerializer,
    UserListSerializer,
    UserUpdateSerializer,
)

# --- shared example values ----------------------------------------------------
TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VyX2lkIjoiMiJ9.c2lnbmF0dXJl"
CASHIER_PERMISSIONS = [
    "catalog.view",
    "customers.view",
    "payments.record",
    "payments.void",
    "reports.today",
    "sales.counter_bill",
    "sales.wholesale_invoice",
]
PROFILE = {
    "id": 2,
    "username": "ravi",
    "first_name": "Ravi",
    "last_name": "Kumar",
    "full_name": "Ravi Kumar",
    "email": "",
    "phone": "9812345678",
    "role": "CASHIER",
    "role_label": "Cashier",
    "must_change_password": False,
    "permissions": CASHIER_PERMISSIONS,
    "last_login": "2025-06-01T09:02:11+05:30",
}
USER_DETAIL = {
    "id": 2,
    "username": "ravi",
    "full_name": "Ravi Kumar",
    "role": "CASHIER",
    "role_label": "Cashier",
    "phone": "9812345678",
    "is_active": True,
    "is_locked": False,
    "must_change_password": True,
    "last_login": None,
    "date_joined": "2025-06-01T08:45:00+05:30",
    "first_name": "Ravi",
    "last_name": "Kumar",
    "email": "",
    "locked_until": None,
    "failed_login_attempts": 0,
    "password_changed_at": "2025-06-01T08:45:00+05:30",
    "permissions": CASHIER_PERMISSIONS,
}
ROLE_MANAGER = {
    "role": "MANAGER",
    "label": "Manager",
    "editable": True,
    "defaults": ["catalog.manage", "catalog.view", "...21 codes"],
    "overrides": {"costs.view": True},
    "permissions": ["catalog.manage", "catalog.view", "costs.view", "...22 codes"],
    "user_count": 1,
}

# --- errors specific to these endpoints ------------------------------------------
INVALID_PASSWORD = (
    "INVALID_PASSWORD",
    "The password is not strong enough.",
    {"new_password": ["This password is too common."]},
)
OWNER_ONLY = ("OWNER_ONLY", "Only an Owner can do this to an Owner account.")
PERMISSION_DENIED = (
    "PERMISSION_DENIED",
    "You don't have permission to do this.",
    {"required": "users.manage"},
)
PASSWORD_CHANGE_REQUIRED = (
    "PASSWORD_CHANGE_REQUIRED",
    "You must change your temporary password before continuing.",
)
ROLE_PARAM = OpenApiParameter(
    "role",
    str,
    OpenApiParameter.PATH,
    enum=Role.values,
    description="The role (case doesn't matter in the URL).",
)

# =============================================================================
# auth/
# =============================================================================
LOGIN = extend_schema(
    tags=["auth"],
    summary="Log in",
    description=(
        "Public. Returns an **access** token (30 min; send as `Authorization: Bearer <access>`), "
        "a **refresh** token (12 h; use with `token/refresh/`) and the user's profile with role "
        "and permission codes.\n\n"
        "Username is matched ignoring case. Wrong username, wrong password and inactive account "
        "all give the same `INVALID_CREDENTIALS`. After 10 wrong passwords in a row the account "
        "locks for 15 minutes (`ACCOUNT_LOCKED`). Limited to 5 attempts a minute per IP.\n\n"
        "If `user.must_change_password` is true, call `change-password/` next: everything else "
        "answers `PASSWORD_CHANGE_REQUIRED` until then."
    ),
    request=LoginSerializer,
    responses={
        200: LoginSerializer,
        401: error_response(
            "Wrong username or password, or inactive account.",
            ("INVALID_CREDENTIALS", "Incorrect username or password."),
        ),
        403: error_response(
            "Account locked after too many wrong passwords.",
            (
                "ACCOUNT_LOCKED",
                "Too many failed login attempts. Try again after 14:32, or ask the Owner "
                "to unlock the account.",
                {"locked_until": "2025-06-01T14:32:05+05:30"},
            ),
        ),
    },
    examples=[
        OpenApiExample(
            "Log in", value={"username": "ravi", "password": "your-password"}, request_only=True
        ),
        OpenApiExample(
            "Logged in",
            value={"access": TOKEN, "refresh": TOKEN, "user": PROFILE},
            response_only=True,
        ),
    ],
)

REFRESH = extend_schema(
    tags=["auth"],
    summary="Get a new token pair",
    description=(
        "Public (the refresh token is the credential). Returns a new access **and** refresh "
        "token; the refresh token sent is blacklisted, so each one works only once. Refused for "
        "deactivated or locked accounts and for tokens issued before the last password change."
    ),
    request=RefreshSerializer,
    responses={
        200: RefreshSerializer,
        401: error_response(
            "Token expired, already used, revoked, or the account is inactive.",
            ("TOKEN_NOT_VALID", "Token is blacklisted"),
        ),
        403: error_response(
            "Account locked.",
            ("ACCOUNT_LOCKED", "Too many failed login attempts. Try again after 14:32, ..."),
        ),
    },
    examples=[
        OpenApiExample("Refresh", value={"refresh": TOKEN}, request_only=True),
        OpenApiExample("New pair", value={"access": TOKEN, "refresh": TOKEN}, response_only=True),
    ],
)

LOGOUT = extend_schema(
    tags=["auth"],
    summary="Log out",
    description=(
        "Blacklists the refresh token so this session can't be renewed. The access token "
        "expires on its own within 30 minutes; the frontend should forget both. Only your own "
        "token can be sent. Allowed while a password change is pending."
    ),
    request=LogoutSerializer,
    responses={
        205: OpenApiResponse(description="Logged out. No body."),
        400: error_response(
            "The token is not valid or is someone else's.",
            ("TOKEN_NOT_VALID", "Token is blacklisted"),
            ("TOKEN_USER_MISMATCH", "This token belongs to another user."),
        ),
    },
    examples=[OpenApiExample("Log out", value={"refresh": TOKEN}, request_only=True)],
)

PROFILE_VIEW = extend_schema_view(
    get=extend_schema(
        tags=["auth"],
        summary="My profile",
        description=(
            "The logged-in user's profile, role and effective **permission codes** (use them to "
            "decide which screens to show). Allowed while a password change is pending."
        ),
        responses={200: MeSerializer},
        examples=[OpenApiExample("Profile", value=PROFILE, response_only=True)],
    ),
    patch=extend_schema(
        tags=["auth"],
        summary="Edit my profile",
        description=(
            "Change your own `first_name`, `last_name`, `email` or `phone`. Role, username and "
            "the security fields are read-only here (they're ignored if sent)."
        ),
        request=MeSerializer,
        responses={200: MeSerializer},
        examples=[
            OpenApiExample("New phone number", value={"phone": "9876543210"}, request_only=True)
        ],
    ),
)

CHANGE_PASSWORD = extend_schema(
    tags=["auth"],
    summary="Change my password",
    description=(
        "Changes your password and **ends every session**: all your refresh tokens are "
        "blacklisted and older access tokens are refused. A fresh token pair for this device is "
        "returned; switch to it. Also completes the forced change after a temporary password. "
        "Limited to 10 an hour."
    ),
    request=ChangePasswordSerializer,
    responses={
        200: ChangePasswordSerializer,
        400: error_response(
            "Current password wrong, new one too weak or the same.",
            (
                "WRONG_PASSWORD",
                "The current password is incorrect.",
                {"old_password": ["The current password is incorrect."]},
            ),
            (
                "SAME_PASSWORD",
                "The new password must be different from the current one.",
                {"new_password": ["Choose a password you haven't just used."]},
            ),
            INVALID_PASSWORD,
            ("VALIDATION_ERROR", "Some fields are invalid.", {"new_password": ["Required."]}),
        ),
    },
    examples=[
        OpenApiExample(
            "Change",
            value={"old_password": "Temp-Pass-2025", "new_password": "My-Own-Pass-77"},
            request_only=True,
        ),
        OpenApiExample("New tokens", value={"access": TOKEN, "refresh": TOKEN}, response_only=True),
    ],
)

SIGNUP = extend_schema(
    tags=["auth"],
    summary="Create a staff account (Owner)",
    description=(
        "**Owner only** (`users.manage`); not a public sign-up. Creates an account with a "
        "**temporary password** the person must change at first login. `role` defaults to "
        "`EMPLOYEE`; only an Owner can create another Owner. Usernames: 3-150 letters, digits, "
        "`.`, `_`, `-`; unique ignoring case."
    ),
    request=UserCreateSerializer,
    responses={
        201: UserDetailSerializer,
        400: error_response(
            "Invalid input, username taken, or weak password.",
            (
                "VALIDATION_ERROR",
                "Some fields are invalid.",
                {"username": ["A user with that username already exists."]},
            ),
            (
                "INVALID_PASSWORD",
                "The password is not strong enough.",
                {"password": ["This password is too common."]},
            ),
        ),
        403: error_response(
            "Not the Owner, or a temporary password must be changed first.",
            PERMISSION_DENIED,
            OWNER_ONLY,
            PASSWORD_CHANGE_REQUIRED,
        ),
    },
    examples=[
        OpenApiExample(
            "New cashier",
            value={
                "username": "ravi",
                "password": "Temp-Pass-2025",
                "role": "CASHIER",
                "first_name": "Ravi",
                "last_name": "Kumar",
                "phone": "9812345678",
            },
            request_only=True,
        ),
        OpenApiExample(
            "Kitchen staff (role defaults to EMPLOYEE)",
            value={"username": "meena", "password": "Temp-Pass-2025", "first_name": "Meena"},
            request_only=True,
        ),
        OpenApiExample("Created", value=USER_DETAIL, response_only=True, status_codes=["201"]),
    ],
)

FORGOT_PASSWORD = extend_schema(
    tags=["auth"],
    summary="Reset a staff member's forgotten password (Owner)",
    description=(
        "**Owner only** (`users.manage`). Sets a temporary password for the staff member "
        "(found by username, ignoring case). All their sessions end, their login lock is "
        "cleared, and they must choose a new password at their next login. Not for your own "
        "account (use `change-password/`). Limited to 10 an hour."
    ),
    request=ForgotPasswordSerializer,
    responses={
        204: OpenApiResponse(description="Temporary password set. No body."),
        400: error_response(
            "Unknown username or weak password.",
            (
                "VALIDATION_ERROR",
                "Some fields are invalid.",
                {"username": ["No staff account has this username."]},
            ),
            INVALID_PASSWORD,
        ),
        403: error_response(
            "Not the Owner.", PERMISSION_DENIED, OWNER_ONLY, PASSWORD_CHANGE_REQUIRED
        ),
        409: error_response(
            "Own account.",
            ("CANNOT_MODIFY_SELF", "Use 'change password' for your own account."),
        ),
    },
    examples=[
        OpenApiExample(
            "Reset",
            value={"username": "ravi", "new_password": "Reset-Pass-2025"},
            request_only=True,
        )
    ],
)

PERMISSION_CATALOGUE = extend_schema(
    tags=["auth"],
    summary="Permission catalogue",
    description=(
        "Every permission code with its label, grouped by screen. Any logged-in user may read "
        "it (it says what exists, not who has it). `locked` codes are Owner-only."
    ),
    responses={200: PermissionGroupSerializer(many=True)},
    examples=[
        OpenApiExample(
            "Catalogue (shortened)",
            value=[
                {
                    "group": "Administration",
                    "permissions": [
                        {
                            "code": "users.manage",
                            "label": "Manage staff accounts",
                            "group": "Administration",
                            "locked": True,
                        }
                    ],
                },
                {
                    "group": "Sales",
                    "permissions": [
                        {
                            "code": "sales.counter_bill",
                            "label": "Create/finalize/print counter bills",
                            "group": "Sales",
                            "locked": False,
                        }
                    ],
                },
            ],
            response_only=True,
        )
    ],
)

# =============================================================================
# users/
# =============================================================================
_RULES_409 = error_response(
    "A business rule blocked the change.",
    ("CANNOT_MODIFY_SELF", "You can't change your own role."),
    ("LAST_OWNER", "There must always be at least one active Owner."),
)
_USERS_403 = error_response("Not the Owner.", PERMISSION_DENIED, OWNER_ONLY)

USERS = extend_schema_view(
    list=extend_schema(
        tags=["users"],
        summary="Staff list",
        description=(
            "All staff accounts, active and deactivated. Filter with the parameters below; "
            "`search` looks in username, names, phone and email; `ordering` accepts "
            "`username`, `first_name`, `role`, `last_login`, `date_joined` (prefix `-` for "
            "descending)."
        ),
        responses={200: UserListSerializer(many=True)},
    ),
    retrieve=extend_schema(
        tags=["users"],
        summary="One staff account",
        description="Full details, including lock status and effective permissions.",
        responses={200: UserDetailSerializer},
        examples=[OpenApiExample("Account", value=USER_DETAIL, response_only=True)],
    ),
    partial_update=extend_schema(
        tags=["users"],
        summary="Edit a staff account",
        description=(
            "Change name, email, phone and/or **role**. Send only what changes. Nobody can change "
            "their own role; only an Owner can edit an Owner or make someone an Owner; the last "
            "active Owner can't be demoted. A role change applies on the user's next request. "
            "Username, password and active status can't be changed here."
        ),
        request=UserUpdateSerializer,
        responses={200: UserDetailSerializer, 403: _USERS_403, 409: _RULES_409},
        examples=[
            OpenApiExample("Promote to Manager", value={"role": "MANAGER"}, request_only=True),
            OpenApiExample(
                "Update contact",
                value={"phone": "9812300000", "email": "ravi@example.com"},
                request_only=True,
            ),
        ],
    ),
    deactivate=extend_schema(
        tags=["users"],
        summary="Deactivate (ends sessions)",
        description=(
            "Switches the account off (accounts are never deleted) and ends all its sessions. "
            "A reason is required and kept in the audit log. Not for your own account or the "
            "last active Owner. Deactivating an inactive account changes nothing."
        ),
        request=DeactivateSerializer,
        responses={
            200: UserDetailSerializer,
            403: _USERS_403,
            409: error_response(
                "A business rule blocked it.",
                ("CANNOT_MODIFY_SELF", "You can't deactivate your own account."),
                ("LAST_OWNER", "There must always be at least one active Owner."),
            ),
        },
        examples=[
            OpenApiExample("Left the job", value={"reason": "Left the job"}, request_only=True)
        ],
    ),
    activate=extend_schema(
        tags=["users"],
        summary="Reactivate",
        description="Switches a deactivated account back on. They log in with their password.",
        request=None,
        responses={200: UserDetailSerializer, 403: _USERS_403},
    ),
    unlock=extend_schema(
        tags=["users"],
        summary="Lift a login lock",
        description=(
            "Clears a lock from too many wrong passwords (and the failure count) before the "
            "15 minutes run out."
        ),
        request=None,
        responses={200: UserDetailSerializer, 403: _USERS_403},
    ),
)

# =============================================================================
# roles/
# =============================================================================
ROLES = extend_schema_view(
    list=extend_schema(
        tags=["roles"],
        summary="All roles",
        description=(
            "The four roles with their default permissions, the Owner's switches (`overrides`), "
            "the resulting permissions and how many active users have each role."
        ),
        responses={200: RoleSerializer(many=True)},
    ),
    retrieve=extend_schema(
        tags=["roles"],
        summary="One role",
        parameters=[ROLE_PARAM],
        responses={200: RoleSerializer},
        examples=[OpenApiExample("Manager", value=ROLE_MANAGER, response_only=True)],
    ),
    partial_update=extend_schema(
        tags=["roles"],
        summary="Switch permissions for a role",
        description=(
            "`true` gives a permission, `false` takes it away, `null` puts it back to the "
            "role's default. Owner-only codes (`users.manage`, `roles.manage`, `audit.view`, "
            "`settings.manage`) and the OWNER role can't be changed. Applies on each affected "
            "user's next request."
        ),
        parameters=[ROLE_PARAM],
        request=RolePermissionsUpdateSerializer,
        responses={
            200: RoleSerializer,
            400: error_response(
                "Unknown or Owner-only permission code.",
                (
                    "UNKNOWN_PERMISSION",
                    "Unknown permission code(s).",
                    {"permissions": ["sales.refund"]},
                ),
                (
                    "PERMISSION_LOCKED",
                    "These permissions are Owner-only and can't be given to other roles.",
                    {"permissions": ["users.manage"]},
                ),
                (
                    "VALIDATION_ERROR",
                    "Some fields are invalid.",
                    {"permissions": ["This field is required."]},
                ),
            ),
            409: error_response(
                "The Owner role can't be changed.",
                (
                    "OWNER_ROLE_LOCKED",
                    "The Owner role always has every permission and can't be changed.",
                ),
            ),
        },
        examples=[
            OpenApiExample(
                "Let Managers see costs and profit",
                value={"permissions": {"costs.view": True, "reports.profit": True}},
                request_only=True,
            ),
            OpenApiExample(
                "Back to default for one code",
                value={"permissions": {"reports.profit": None}},
                request_only=True,
            ),
        ],
    ),
    reset=extend_schema(
        tags=["roles"],
        summary="Back to default permissions",
        description="Removes every switch for the role.",
        parameters=[ROLE_PARAM],
        request=None,
        responses={
            200: RoleSerializer,
            409: error_response(
                "The Owner role can't be changed.",
                (
                    "OWNER_ROLE_LOCKED",
                    "The Owner role always has every permission and can't be changed.",
                ),
            ),
        },
    ),
)
