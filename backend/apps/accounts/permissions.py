"""
DRF permission classes and helpers (BACKEND_PLAN.md → Feature1 → F1.6).

Which class to use
------------------
* IsActiveUser (the project default, set in settings): logged in, active, and
  not waiting to change a temporary password. Every endpoint gets this unless
  it says otherwise.
* IsAuthenticatedAllowPasswordChange: only for "me", "change-password" and
  "logout", so a user with a temporary password can still change it.
* HasPermission.for_codes("users.manage", ...): IsActiveUser + the user's role
  must include *all* the listed permission codes. Preferred way to protect
  an endpoint.
* ActionPermissionMixin: for ViewSets, maps each action to its codes in one
  place (`required_permissions = {"list": "users.manage", ...}`).
* PermissionFieldsMixin: for serializers, hides fields (e.g. cost prices)
  from users without a permission.
* HasRole / IsOwner / IsOwnerOrManager: check the role itself. Kept for rare
  cases; permission codes are preferred because the Owner can adjust them.

Permissions are always read from the database for the current request
(JWT authentication loads a fresh user each time), so role changes and the
Owner's switches apply on the user's very next request.
"""

from django.core.exceptions import ImproperlyConfigured
from rest_framework import status
from rest_framework.permissions import BasePermission

from apps.core.errors import DomainError

from . import permissions_catalog as catalog
from .models import Role


class PasswordChangeRequired(DomainError):
    """The user logged in with a temporary password and must change it first."""

    code = "PASSWORD_CHANGE_REQUIRED"
    status_code = status.HTTP_403_FORBIDDEN
    default_message = "You must change your temporary password before continuing."


def _is_logged_in_and_active(user) -> bool:
    """True for an authenticated user whose account is active."""
    return bool(user and user.is_authenticated and user.is_active)


# ---------------------------------------------------------------------------
# Base classes
# ---------------------------------------------------------------------------
class IsAuthenticatedAllowPasswordChange(BasePermission):
    """Logged in and active; a pending password change is allowed.

    Use only on the endpoints a user with a temporary password needs:
    my profile, change password and logout.
    """

    def has_permission(self, request, view):
        """Allow any active, logged-in user (401 for anonymous requests)."""
        return _is_logged_in_and_active(request.user)


class IsActiveUser(BasePermission):
    """The project-wide default: logged in, active, and no pending password change.

    Anonymous → 401 NOT_AUTHENTICATED (DRF's normal behaviour).
    Temporary password not yet changed → 403 PASSWORD_CHANGE_REQUIRED.
    """

    def has_permission(self, request, view):
        """Check login + active, then block users who must change their password."""
        user = request.user
        if not _is_logged_in_and_active(user):
            return False
        if user.must_change_password:
            raise PasswordChangeRequired()
        return True


# ---------------------------------------------------------------------------
# Permission codes
# ---------------------------------------------------------------------------
class HasPermission(IsActiveUser):
    """IsActiveUser + the user's role must include all of `required_codes`.

    Don't use this class directly; build one with `for_codes`:

        permission_classes = [HasPermission.for_codes("users.manage")]

    A denial returns 403 PERMISSION_DENIED with `details.required` and is
    written to the audit log (at most once a minute per user + code).
    """

    required_codes: tuple[str, ...] = ()

    def has_permission(self, request, view):
        """Run the IsActiveUser checks, then require every code in `required_codes`."""
        if not super().has_permission(request, view):
            return False
        user = request.user
        for code in self.required_codes:
            if not user.has_permission_code(code):
                # Imported here to avoid a circular import (services → models → ...).
                from .services import PermissionDeniedError, record_permission_denied

                record_permission_denied(user, code, request.path)
                raise PermissionDeniedError(details={"required": code})
        return True

    @classmethod
    def for_codes(cls, *codes: str):
        """Return a permission class requiring all `codes`.

        Unknown codes fail immediately (when the view module is imported), so
        a typo can't silently lock everyone out or let everyone in.
        """
        if not codes:
            raise ImproperlyConfigured("HasPermission.for_codes() needs at least one code.")
        unknown = [c for c in codes if not catalog.is_known(c)]
        if unknown:
            raise ImproperlyConfigured(f"Unknown permission code(s): {unknown}")
        name = "HasPermission_" + "_".join(c.replace(".", "_") for c in codes)
        return type(name, (cls,), {"required_codes": tuple(codes)})


class HasAnyPermission(IsActiveUser):
    """IsActiveUser + the user's role must include **at least one** of `codes`.

    Build one with `HasAnyPermission.for_codes(...)`. A denial returns 403
    PERMISSION_DENIED with `details.required_any` and is audited.
    """

    codes: tuple[str, ...] = ()

    def has_permission(self, request, view):
        """Run the IsActiveUser checks, then require one of `codes`."""
        if not super().has_permission(request, view):
            return False
        user = request.user
        if any(user.has_permission_code(code) for code in self.codes):
            return True
        from .services import PermissionDeniedError, record_permission_denied

        record_permission_denied(user, "any:" + ",".join(self.codes), request.path)
        raise PermissionDeniedError(details={"required_any": list(self.codes)})

    @classmethod
    def for_codes(cls, *codes: str):
        """Return a permission class requiring any one of `codes` (checked at import)."""
        unknown = [c for c in codes if not catalog.is_known(c)]
        if len(codes) < 2 or unknown:
            raise ImproperlyConfigured(f"HasAnyPermission needs 2+ known codes; unknown: {unknown}")
        name = "HasAnyPermission_" + "_".join(c.replace(".", "_") for c in codes)
        return type(name, (cls,), {"codes": tuple(codes)})


class AnyOf(tuple):
    """Marker for ActionPermissionMixin tables: AnyOf("a", "b") = at least one of them."""

    def __new__(cls, *codes):
        return super().__new__(cls, codes)


# Marker for ActionPermissionMixin: "any active user may do this action".
ANY_ACTIVE_USER = ()


class ActionPermissionMixin:
    """For ViewSets: one table mapping each action to the permission codes it needs.

        class UserViewSet(ActionPermissionMixin, viewsets.ModelViewSet):
            required_permissions = {
                "list": "users.manage",
                "retrieve": "users.manage",
                "deactivate": ("users.manage",),
                "catalogue": ANY_ACTIVE_USER,
            }

    Values are a code, a tuple of codes (all required), AnyOf(...) (at least
    one required) or ANY_ACTIVE_USER.
    Deny by default: an action missing from the table raises
    ImproperlyConfigured, so a new action can't go live unprotected.
    OPTIONS requests ("metadata") only need an active user.
    """

    required_permissions: dict[str, str | tuple[str, ...]] = {}

    def get_permissions(self):
        """Build the permission instances for the current action."""
        action = getattr(self, "action", None)
        if action in (None, "metadata"):
            return [IsActiveUser()]
        request = getattr(self, "request", None)
        if request is not None and request.method.lower() not in self.http_method_names:
            # DRF checks permissions before rejecting a disabled method; let it
            # reach the 405 instead of tripping the "unmapped action" guard.
            return [IsActiveUser()]
        if action not in self.required_permissions:
            raise ImproperlyConfigured(
                f"{type(self).__name__}.required_permissions has no entry for action "
                f"{action!r}. Add it (use ANY_ACTIVE_USER if no permission is needed)."
            )
        codes = self.required_permissions[action]
        if isinstance(codes, AnyOf):
            return [HasAnyPermission.for_codes(*codes)()]
        if isinstance(codes, str):
            codes = (codes,)
        if not codes:
            return [IsActiveUser()]
        return [HasPermission.for_codes(*codes)()]


# ---------------------------------------------------------------------------
# Field-level permissions (serializers)
# ---------------------------------------------------------------------------
class PermissionFieldsMixin:
    """Serializer mixin that removes fields the current user may not see.

        class ProductSerializer(PermissionFieldsMixin, serializers.ModelSerializer):
            permission_fields = {"costs.view": ["avg_unit_cost", "margin"]}

    The fields are removed completely (not just blanked) for users without
    the permission, for both reading and writing. Safe by default: if the
    serializer has no request in its context, the fields are hidden too.
    Works for nested and `many=True` serializers (they share the root context).
    """

    permission_fields: dict[str, list[str]] = {}

    def __init_subclass__(cls, **kwargs):
        """Check at class-definition time that every code in `permission_fields` exists."""
        super().__init_subclass__(**kwargs)
        unknown = [c for c in cls.permission_fields if not catalog.is_known(c)]
        if unknown:
            raise ImproperlyConfigured(f"{cls.__name__}: unknown permission code(s) {unknown}")

    def get_fields(self):
        """Return the serializer's fields minus those guarded by permissions the user lacks."""
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        for code, names in self.permission_fields.items():
            allowed = _is_logged_in_and_active(user) and user.has_permission_code(code)
            if not allowed:
                for name in names:
                    fields.pop(name, None)
        return fields


# ---------------------------------------------------------------------------
# Role checks (kept from the boilerplate; prefer permission codes)
# ---------------------------------------------------------------------------
class HasRole(IsActiveUser):
    """IsActiveUser + the user's role must be one of `allowed_roles`.

    Build one with `HasRole.for_roles(Role.OWNER, ...)`. Prefer
    HasPermission: the Owner can adjust permissions, but not this check.
    """

    allowed_roles: tuple[str, ...] = ()
    message = "Your role is not allowed to do this."

    def has_permission(self, request, view):
        """Run the IsActiveUser checks, then require one of `allowed_roles`."""
        return super().has_permission(request, view) and request.user.role in self.allowed_roles

    @classmethod
    def for_roles(cls, *roles):
        """Return a permission class that allows only the given roles."""
        return type(f"HasRole_{'_'.join(roles)}", (cls,), {"allowed_roles": tuple(roles)})


IsOwner = HasRole.for_roles(Role.OWNER)
IsOwnerOrManager = HasRole.for_roles(Role.OWNER, Role.MANAGER)
