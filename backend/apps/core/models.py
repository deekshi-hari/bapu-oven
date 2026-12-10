"""Base models and small shared tables used by every app."""

from django.conf import settings
from django.db import models, transaction
from django.db.models import F

from .errors import DomainError


class TimeStampedModel(models.Model):
    """Adds created/updated timestamps and the user who created the row."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        editable=False,
    )

    class Meta:
        abstract = True


# ---------------------------------------------------------------------------
# "Nothing is deleted": deactivate instead (BACKEND_PLAN.md → PRODUCTS P.3)
# ---------------------------------------------------------------------------
class DeleteNotAllowed(DomainError):
    """Raised when code tries to delete a row that must only be deactivated."""

    code = "DELETE_NOT_ALLOWED"
    default_message = "This record can't be deleted. Deactivate it instead."


class NoDeleteQuerySet(models.QuerySet):
    """QuerySet whose bulk `.delete()` is refused."""

    def delete(self):
        """Always refused: records are deactivated, never deleted."""
        raise DeleteNotAllowed()


class NoDeleteModel(models.Model):
    """Abstract base for records that bills will point at (products, customers ...).

    Both `instance.delete()` and `QuerySet.delete()` raise DeleteNotAllowed.
    """

    objects = NoDeleteQuerySet.as_manager()

    class Meta:
        abstract = True

    def delete(self, *args, **kwargs):
        """Always refused: records are deactivated, never deleted."""
        raise DeleteNotAllowed()


# ---------------------------------------------------------------------------
# Counters for automatic codes (P0001, C0001 ...)
# ---------------------------------------------------------------------------
class Counter(models.Model):
    """A named, ever-increasing number. Used for automatic codes.

    `next_number("product")` returns 1, 2, 3 ... It runs in the caller's
    transaction, so if that transaction is rolled back (e.g. a failed save or
    a CSV dry run) the number is given back and no gap appears.
    """

    name = models.CharField(max_length=50, unique=True)
    value = models.PositiveBigIntegerField(default=0)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} = {self.value}"

    @classmethod
    def next_number(cls, name: str) -> int:
        """Increase counter `name` by one and return the new value.

        The row is locked (select_for_update; SQLite serialises writers via
        IMMEDIATE transactions) so two simultaneous saves never get the same number.
        """
        with transaction.atomic():
            counter, _ = cls.objects.select_for_update().get_or_create(name=name)
            counter.value = F("value") + 1
            counter.save(update_fields=["value"])
            counter.refresh_from_db(fields=["value"])
            return counter.value
