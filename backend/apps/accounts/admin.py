"""
Django admin for accounts (BACKEND_PLAN.md → F1.2: the admin is an Owner-only
emergency tool; day-to-day management happens through the API).

Rules for every model registered here:
  * Only active Owners can open /admin/ at all (`is_staff` follows the role).
  * What each Owner can *see* is decided by our permission codes (not Django's
    model permissions), so Owners created through auth/signup/ see the same
    as the `createsuperuser` account.
  * Everything is read-only: no add, change or delete. Direct edits would skip
    the business rules (last Owner, "not yourself", ...) and the audit log.
  * The few emergency actions (unlock, deactivate, activate) go through
    accounts/services.py, so the rules and audit log still apply.
"""

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.models import Group

from apps.core.errors import DomainError

from . import permissions_catalog, services
from .models import RolePermission, User

# The app doesn't use Django's groups (roles + permission codes replace them).
admin.site.unregister(Group)


class PermissionCodeReadOnlyAdmin:
    """Mixin: visible to staff whose role has `permission_code`; never editable here."""

    permission_code: str = ""

    def _can_view(self, request) -> bool:
        """Active admin user (an Owner) whose role includes `permission_code`."""
        user = request.user
        return bool(
            user.is_active and user.is_staff and user.has_permission_code(self.permission_code)
        )

    def has_module_permission(self, request):
        """Show the app on the admin index page."""
        return self._can_view(request)

    def has_view_permission(self, request, obj=None):
        """Allow the list and the read-only detail page."""
        return self._can_view(request)

    def has_add_permission(self, request, obj=None):
        """Never: accounts are created with auth/signup/."""
        return False

    def has_change_permission(self, request, obj=None):
        """Never: changes go through the API (rules + audit log)."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Never: nothing in accounts is deleted."""
        return False


def _run_for_each(modeladmin, request, queryset, verb, func):
    """Apply a service `func(actor, user)` to each selected user, reporting
    success and any rule that blocked it (e.g. "You can't deactivate your own account")."""
    done = 0
    for user in queryset:
        try:
            func(request.user, user)
            done += 1
        except DomainError as exc:
            modeladmin.message_user(request, f"{user.username}: {exc.message}", messages.ERROR)
    if done:
        modeladmin.message_user(request, f"{verb} {done} account(s).", messages.SUCCESS)


@admin.register(User)
class UserAdmin(PermissionCodeReadOnlyAdmin, DjangoUserAdmin):
    """Staff accounts: read-only list and detail, plus emergency actions."""

    permission_code = "users.manage"
    list_display = [
        "username",
        "full_name",
        "role",
        "phone",
        "is_active",
        "locked",
        "must_change_password",
        "last_login",
    ]
    list_filter = ["role", "is_active", "must_change_password"]
    search_fields = ["username", "first_name", "last_name", "phone", "email"]
    ordering = ["username"]
    fieldsets = (
        (None, {"fields": ("username", "role", "is_active")}),
        ("Personal info", {"fields": ("first_name", "last_name", "email", "phone")}),
        (
            "Security",
            {
                "fields": (
                    "must_change_password",
                    "failed_login_attempts",
                    "locked_until",
                    "password_changed_at",
                    "last_login",
                    "date_joined",
                    "is_staff",
                    "is_superuser",
                )
            },
        ),
    )
    actions = ["unlock_accounts", "deactivate_accounts", "activate_accounts"]

    @admin.display(description="Name")
    def full_name(self, obj):
        """First and last name."""
        return obj.get_full_name()

    @admin.display(description="Locked", boolean=True)
    def locked(self, obj):
        """True while a login lock is in force."""
        return obj.is_locked

    @admin.action(description="Unlock selected accounts")
    def unlock_accounts(self, request, queryset):
        """Lift login locks (services.unlock_user; audited)."""
        _run_for_each(self, request, queryset, "Unlocked", services.unlock_user)

    @admin.action(description="Deactivate selected accounts (ends their sessions)")
    def deactivate_accounts(self, request, queryset):
        """Switch accounts off (services.deactivate_user; audited with a fixed reason)."""
        _run_for_each(
            self,
            request,
            queryset,
            "Deactivated",
            lambda actor, user: services.deactivate_user(actor, user, "Deactivated in the admin"),
        )

    @admin.action(description="Activate selected accounts")
    def activate_accounts(self, request, queryset):
        """Switch accounts back on (services.activate_user; audited)."""
        _run_for_each(self, request, queryset, "Activated", services.activate_user)


@admin.register(RolePermission)
class RolePermissionAdmin(PermissionCodeReadOnlyAdmin, admin.ModelAdmin):
    """The Owner's permission switches (read-only; change them with PATCH roles/{role}/)."""

    permission_code = "roles.manage"
    list_display = ["role", "permission", "permission_label", "allowed", "updated_by", "updated_at"]
    list_filter = ["role", "allowed"]
    search_fields = ["permission"]

    @admin.display(description="What it allows")
    def permission_label(self, obj):
        """The catalogue label for the code."""
        entry = permissions_catalog.PERMISSIONS.get(obj.permission)
        return entry.label if entry else "(unknown)"
