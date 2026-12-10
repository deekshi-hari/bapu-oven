"""
Accounts data models (BACKEND_PLAN.md → Feature1 → F1.4).

* User            - a staff member who logs in; has exactly one Role.
* RolePermission  - the Owner's switches on top of each role's default permissions.
"""

from django.conf import settings
from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from apps.core.errors import DomainError

from . import permissions_catalog as catalog


class Role(models.TextChoices):
    OWNER = "OWNER", "Owner"
    MANAGER = "MANAGER", "Manager"
    CASHIER = "CASHIER", "Cashier"
    EMPLOYEE = "EMPLOYEE", "Employee"


# Roles whose permissions the Owner can adjust (everything except OWNER).
ADJUSTABLE_ROLE_CHOICES = [(r.value, r.label) for r in Role if r != Role.OWNER]


# ---------------------------------------------------------------------------
# User
# ---------------------------------------------------------------------------
class UserQuerySet(models.QuerySet):
    def delete(self):
        raise DomainError(
            "Users are never deleted. Deactivate the account instead.",
            code="USER_DELETE_NOT_ALLOWED",
        )

    def active(self):
        return self.filter(is_active=True)

    def owners(self):
        return self.filter(role=Role.OWNER)


class BakeryUserManager(UserManager.from_queryset(UserQuerySet)):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", Role.OWNER)
        if extra_fields["role"] != Role.OWNER:
            raise ValueError("A superuser must have the OWNER role.")
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    """
    A staff member who logs in to the system.

    Rules kept by the model itself:
      * `is_staff` (Django admin access) is True only for Owners, and
        `is_superuser` is cleared if the user stops being an Owner.
      * Users are never deleted (instance or bulk); they are deactivated.
    Business rules that need the acting user (last Owner, "not yourself", ...)
    live in accounts/services.py.
    """

    role = models.CharField(
        max_length=20, choices=Role.choices, default=Role.EMPLOYEE, db_index=True
    )
    phone = models.CharField(max_length=20, blank=True)

    # Security fields
    must_change_password = models.BooleanField(
        default=False,
        help_text="Set after the Owner creates the account or resets its password. "
        "The user must choose a new password before doing anything else.",
    )
    failed_login_attempts = models.PositiveSmallIntegerField(
        default=0, help_text="Failed logins in a row. Reset to 0 after a successful login."
    )
    locked_until = models.DateTimeField(
        null=True, blank=True, help_text="Login is refused until this time."
    )
    password_changed_at = models.DateTimeField(
        null=True, blank=True, help_text="Set by the password change/reset services."
    )

    objects = BakeryUserManager()

    class Meta:
        ordering = ["username"]
        constraints = [
            # "Ravi" and "ravi" must not be two different accounts.
            models.UniqueConstraint(
                Lower("username"),
                name="accounts_user_username_ci_unique",
                violation_error_message="A user with that username already exists.",
            ),
        ]

    def __str__(self):
        return self.get_full_name() or self.username

    # --- persistence rules --------------------------------------------------
    def save(self, *args, **kwargs):
        is_owner = self.role == Role.OWNER
        self.is_staff = is_owner
        if not is_owner:
            self.is_superuser = False

        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "role" in update_fields:
            kwargs["update_fields"] = {*update_fields, "is_staff", "is_superuser"}

        super().save(*args, **kwargs)
        self.clear_permission_cache()

    def delete(self, *args, **kwargs):
        raise DomainError(
            "Users are never deleted. Deactivate the account instead.",
            code="USER_DELETE_NOT_ALLOWED",
        )

    # --- roles & permissions ------------------------------------------------
    @property
    def role_label(self) -> str:
        return Role(self.role).label

    def has_role(self, *roles) -> bool:
        return self.is_active and self.role in roles

    def get_permissions(self) -> frozenset[str]:
        """Effective permission codes. Remembered on this instance, which lives
        for one request (JWT auth loads a fresh user for every request)."""
        if not self.is_active:
            return frozenset()
        if not hasattr(self, "_permission_cache"):
            overrides = {}
            if self.role != Role.OWNER:
                overrides = dict(
                    RolePermission.objects.filter(role=self.role).values_list(
                        "permission", "allowed"
                    )
                )
            self._permission_cache = catalog.effective_permissions(self.role, overrides)
        return self._permission_cache

    def has_permission_code(self, code: str) -> bool:
        if not catalog.is_known(code):
            # A typo in a view must fail loudly, not silently deny/allow.
            raise ValueError(f"Unknown permission code: {code!r}")
        return code in self.get_permissions()

    def clear_permission_cache(self) -> None:
        self.__dict__.pop("_permission_cache", None)

    # --- login lock ---------------------------------------------------------
    @property
    def is_locked(self) -> bool:
        return self.locked_until is not None and self.locked_until > timezone.now()


# ---------------------------------------------------------------------------
# RolePermission
# ---------------------------------------------------------------------------
class RolePermission(models.Model):
    """
    One Owner switch: give (`allowed=True`) or take away (`allowed=False`) a
    permission for a role, compared with that role's defaults. A row exists
    only where the Owner changed something; "reset to defaults" deletes rows.
    The Owner role and locked (Owner-only) permissions can never be switched.
    """

    role = models.CharField(max_length=20, choices=ADJUSTABLE_ROLE_CHOICES)
    permission = models.CharField(max_length=64)
    allowed = models.BooleanField()
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["role", "permission"]
        constraints = [
            models.UniqueConstraint(
                fields=["role", "permission"], name="accounts_rolepermission_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(role__in=[value for value, _ in ADJUSTABLE_ROLE_CHOICES]),
                name="accounts_rolepermission_not_owner",
                violation_error_message="The Owner role's permissions can't be changed.",
            ),
        ]

    def __str__(self):
        return f"{self.role}: {self.permission} = {'on' if self.allowed else 'off'}"

    def save(self, *args, **kwargs):
        # Always check the permission code, even when saved outside a form/serializer.
        self.clean()
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if not catalog.is_known(self.permission):
            raise ValidationError({"permission": f"Unknown permission {self.permission!r}."})
        if not catalog.is_switchable(self.permission):
            raise ValidationError(
                {"permission": f"{self.permission!r} is Owner-only and can't be switched."}
            )
        if self.role not in catalog.ADJUSTABLE_ROLES:
            raise ValidationError({"role": "The Owner role's permissions can't be changed."})
