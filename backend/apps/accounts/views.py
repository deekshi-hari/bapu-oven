"""
Authentication views (BACKEND_PLAN.md → Feature1 → F1.8 / F1.9).

All under /api/v1/auth/:

  POST  login/            public             username + password -> tokens + profile
  POST  token/refresh/    public (token)     refresh token -> new token pair
  POST  logout/           logged in          blacklist the refresh token
  GET   profile/          logged in          my profile, role and permissions
  PATCH profile/          logged in          edit my name, email, phone
  POST  change-password/  logged in          new password; ends all other sessions
  POST  signup/           Owner only         create a staff account (temporary password)
  POST  forgot-password/  Owner only         set a temporary password for a staff member
  GET   permissions/      logged in          the permission catalogue, grouped

and, under /api/v1/ (Owner only):

  GET   users/                     staff list (filters: accounts/filters.py)
  GET   users/{id}/                one account
  PATCH users/{id}/                edit name/email/phone/role
  POST  users/{id}/deactivate/     switch off (reason required; ends sessions)
  POST  users/{id}/activate/       switch back on
  POST  users/{id}/unlock/         lift a login lock
  GET   roles/                     the four roles with their permissions
  GET   roles/{role}/              one role
  PATCH roles/{role}/              switch permissions on/off for a role
  POST  roles/{role}/reset/        back to the role's defaults

There is no public sign-up and no email/SMS reset: staff accounts are created
and reset by the Owner (plan F1.1), so nobody can give themselves access.

Views stay thin: serializers check the input and call accounts/services.py,
where the rules, token blacklisting and audit logging happen.

Rate limiting (settings.REST_FRAMEWORK, see also README):
  login            5/min per IP        ("login" scope)
  change/forgot    10/hour per user    ("password" scope)
  everything else  60/min per IP (anonymous), 600/min per user
plus the account lockout after 10 wrong passwords in a row (services).
"""

from rest_framework import generics, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, ScopedRateThrottle, UserRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from . import api_docs as docs
from . import permissions_catalog, services
from .filters import UserFilter
from .models import Role, User
from .permissions import ActionPermissionMixin, HasPermission, IsAuthenticatedAllowPasswordChange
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


# ---------------------------------------------------------------------------
# Public
# ---------------------------------------------------------------------------
@docs.LOGIN
class LoginView(TokenObtainPairView):
    """POST auth/login/: username + password → access token, refresh token and profile.

    Public. Throttled to 5 attempts a minute per IP, and the account locks
    for 15 minutes after 10 wrong passwords in a row. A user with a temporary
    password can log in, but must change it before doing anything else.
    """

    serializer_class = LoginSerializer
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]  # per IP
    throttle_scope = "login"


@docs.REFRESH
class RefreshView(TokenRefreshView):
    """POST auth/token/refresh/: refresh token → new access + refresh token.

    Public (the refresh token is the credential). Each refresh token works
    once (rotation + blacklist). Tokens from before a password change, or of
    deactivated/locked accounts, are refused. Anonymous rate limit applies.
    """

    serializer_class = RefreshSerializer
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AnonRateThrottle]


# ---------------------------------------------------------------------------
# Own account (allowed while a password change is pending)
# ---------------------------------------------------------------------------
@docs.LOGOUT
class LogoutView(generics.GenericAPIView):
    """POST auth/logout/: blacklist the refresh token so this session can't be renewed.

    The access token runs out on its own within 30 minutes; the frontend
    should drop both tokens. Only your own token can be sent.
    """

    permission_classes = [IsAuthenticatedAllowPasswordChange]
    serializer_class = LogoutSerializer

    def post(self, request):
        """Validate the token and blacklist it through the service."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(status=status.HTTP_205_RESET_CONTENT)


@docs.PROFILE_VIEW
class ProfileView(generics.RetrieveUpdateAPIView):
    """GET / PATCH auth/profile/: the logged-in user's own profile.

    GET returns the profile with role and effective permissions (the
    frontend uses them to decide which screens to show). PATCH may change
    first_name, last_name, email and phone only; role, username and the
    security fields are read-only here.
    """

    serializer_class = MeSerializer
    permission_classes = [IsAuthenticatedAllowPasswordChange]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        """Always the logged-in user: nobody can read or edit someone else's profile here."""
        return self.request.user


@docs.CHANGE_PASSWORD
class ChangePasswordView(generics.GenericAPIView):
    """POST auth/change-password/: change your own password.

    After the change **every existing session is ended**: all the user's
    refresh tokens are blacklisted, and all access tokens issued before the
    change are refused (they carry a hash of the old password). A fresh
    token pair for this device is returned. Also completes the forced change
    after a temporary password. Throttled to 10 an hour per user.
    """

    permission_classes = [IsAuthenticatedAllowPasswordChange]
    serializer_class = ChangePasswordSerializer
    throttle_classes = [UserRateThrottle, ScopedRateThrottle]  # per user
    throttle_scope = "password"

    def post(self, request):
        """Change the password through the service and return the new tokens."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


# ---------------------------------------------------------------------------
# Owner only (users.manage)
# ---------------------------------------------------------------------------
@docs.SIGNUP
class SignupView(generics.CreateAPIView):
    """POST auth/signup/: the Owner creates a staff account.

    Not a public sign-up: requires `users.manage` (Owner only). The account
    gets the given role (Employee if none) and the temporary password; the
    person must change it at their first login. Replies 201 with the account.
    """

    serializer_class = UserCreateSerializer
    permission_classes = [HasPermission.for_codes("users.manage")]


@docs.FORGOT_PASSWORD
class ForgotPasswordView(generics.GenericAPIView):
    """POST auth/forgot-password/: the Owner sets a temporary password for a staff member.

    Requires `users.manage` (Owner only). The staff member's sessions all end
    (refresh tokens blacklisted, access tokens refused), their login lock is
    cleared, and they must choose a new password at their next login.
    Throttled to 10 an hour per Owner (plus the normal per-user limit).
    """

    serializer_class = ForgotPasswordSerializer
    permission_classes = [HasPermission.for_codes("users.manage")]
    throttle_classes = [UserRateThrottle, ScopedRateThrottle]  # per user
    throttle_scope = "password"

    def post(self, request):
        """Reset through the service; reply 204 (nothing to return)."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Permission catalogue (any logged-in user)
# ---------------------------------------------------------------------------
@docs.PERMISSION_CATALOGUE
class PermissionCatalogView(APIView):
    """GET auth/permissions/: every permission code with its label, grouped by screen.

    Open to any active user: it is only the list of codes that exist, not who
    has them (a user's own codes are in auth/profile/).
    """

    def get(self, request):
        """Return the catalogue in its defined order."""
        groups = permissions_catalog.grouped_catalogue()
        return Response(PermissionGroupSerializer(groups, many=True).data)


# ---------------------------------------------------------------------------
# Staff accounts (Owner: users.manage)
# ---------------------------------------------------------------------------
@docs.USERS
class UserViewSet(
    ActionPermissionMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """The Owner's staff screen: list, view, edit, deactivate/activate, unlock.

    There is no create here (use auth/signup/) and no delete: accounts are
    deactivated, never deleted (DELETE and PUT answer 405). Passwords are
    reset with auth/forgot-password/. Every change goes through
    accounts/services.py, which applies the Owner rules and writes the audit log.
    """

    queryset = User.objects.all()
    filterset_class = UserFilter
    search_fields = ["username", "first_name", "last_name", "phone", "email"]
    ordering_fields = ["username", "first_name", "role", "last_login", "date_joined"]
    ordering = ["username"]
    http_method_names = ["get", "post", "patch", "head", "options"]
    required_permissions = {
        "list": "users.manage",
        "retrieve": "users.manage",
        "partial_update": "users.manage",
        "deactivate": "users.manage",
        "activate": "users.manage",
        "unlock": "users.manage",
    }

    def get_serializer_class(self):
        """A different serializer per action (list rows are shorter than details)."""
        return {
            "list": UserListSerializer,
            "partial_update": UserUpdateSerializer,
            "deactivate": DeactivateSerializer,
        }.get(self.action, UserDetailSerializer)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        """POST users/{id}/deactivate/ {reason}: switch the account off and end its sessions."""
        serializer = self.get_serializer(self.get_object(), data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        """POST users/{id}/activate/: switch a deactivated account back on."""
        user = services.activate_user(request.user, self.get_object())
        return Response(UserDetailSerializer(user, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def unlock(self, request, pk=None):
        """POST users/{id}/unlock/: lift a login lock before it runs out."""
        user = services.unlock_user(request.user, self.get_object())
        return Response(UserDetailSerializer(user, context=self.get_serializer_context()).data)


# ---------------------------------------------------------------------------
# Roles & permission switches (Owner: roles.manage)
# ---------------------------------------------------------------------------


@docs.ROLES
class RoleViewSet(ActionPermissionMixin, viewsets.ViewSet):
    """The Owner's roles screen. Roles are fixed (Owner, Manager, Cashier,
    Employee); only their permission switches change. The role in the URL is
    matched ignoring case (roles/cashier/ works)."""

    lookup_field = "role"
    lookup_value_regex = "[A-Za-z_]+"
    required_permissions = {
        "list": "roles.manage",
        "retrieve": "roles.manage",
        "partial_update": "roles.manage",
        "reset": "roles.manage",
    }

    @staticmethod
    def _role(value: str) -> str:
        """The role from the URL, upper-cased; 404 if there is no such role."""
        role = (value or "").upper()
        if role not in Role.values:
            raise NotFound(f"There is no role {value!r}.")
        return role

    def list(self, request):
        """Every role with its defaults, switches and effective permissions."""
        roles = [services.describe_role(role) for role in Role.values]
        return Response(RoleSerializer(roles, many=True).data)

    def retrieve(self, request, role=None):
        """One role."""
        return Response(RoleSerializer(services.describe_role(self._role(role))).data)

    def partial_update(self, request, role=None):
        """Switch permissions: {"permissions": {"costs.view": true, "reports.profit": null}}."""
        serializer = RolePermissionsUpdateSerializer(
            self._role(role), data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def reset(self, request, role=None):
        """Remove every switch for the role (back to its defaults)."""
        return Response(
            RoleSerializer(services.reset_role_permissions(request.user, self._role(role))).data
        )
