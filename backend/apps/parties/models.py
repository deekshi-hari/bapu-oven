"""
Customers (BACKEND_PLAN.md → PRODUCTS P.4, CUSTOMER ACCOUNT A.4).

* One built-in anonymous **walk-in customer** (code C0000) for every counter sale.
* Every other customer is a **wholesale customer**, with a text address, a map
  location (latitude/longitude), a credit limit and an optional credit hold.
  Credit never blocks billing: the limit, hold and due dates only produce
  warnings for the cashier (services.check_credit).

Nothing here is ever deleted: customers are deactivated.
"""

from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from apps.core.models import NoDeleteModel, TimeStampedModel

WALK_IN_CODE = "C0000"


class Customer(NoDeleteModel, TimeStampedModel):
    """A customer: the walk-in customer (`is_walk_in`) or a wholesale customer."""

    code = models.CharField(
        max_length=10, unique=True, editable=False, help_text="Automatic: C0001, C0002 ..."
    )
    is_walk_in = models.BooleanField(
        default=False, editable=False, help_text="True only for the built-in walk-in customer."
    )
    name = models.CharField(max_length=120, help_text="Printed on bills.")
    contact_person = models.CharField(max_length=80, blank=True)
    phone = models.CharField(
        max_length=15, blank=True, help_text="10 digits. Required for wholesale customers."
    )
    alt_phone = models.CharField(max_length=15, blank=True)
    address = models.TextField(blank=True, help_text="Required for wholesale customers.")
    # Map location (Feature 4). Required for wholesale customers; empty for the walk-in.
    # 6 decimals ≈ 10 cm. The Google Maps link is worked out from these (services.map_url).
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    credit_limit = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        help_text="Unpaid amount the shop is comfortable with. 0 = normally pays cash. "
        "Only used for warnings.",
    )  # fmt: skip
    credit_hold = models.BooleanField(
        default=False, help_text="Warn the cashier on every credit bill for this customer."
    )
    credit_hold_reason = models.CharField(max_length=200, blank=True)
    outstanding_balance = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, editable=False,
        help_text="Unpaid amount on bills. Kept by the Billing feature.",
    )  # fmt: skip
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_walk_in"],
                condition=Q(is_walk_in=True),
                name="parties_customer_one_walk_in",
            ),
            models.UniqueConstraint(
                Lower("name"),
                condition=Q(is_walk_in=False),
                name="parties_customer_name_ci_unique",
                violation_error_message="A customer with this name already exists.",
            ),
            models.CheckConstraint(
                condition=Q(credit_limit__gte=0), name="parties_customer_credit_limit_not_negative"
            ),
            models.CheckConstraint(
                condition=Q(is_walk_in=False) | (Q(credit_limit=0) & Q(credit_hold=False)),
                name="parties_customer_walk_in_has_no_credit",
            ),
            # --- map location and address (Feature 4) ---
            models.CheckConstraint(
                condition=(Q(latitude__isnull=True) & Q(longitude__isnull=True))
                | (Q(latitude__isnull=False) & Q(longitude__isnull=False)),
                name="parties_customer_location_both_or_neither",
                violation_error_message="Give both latitude and longitude.",
            ),
            models.CheckConstraint(
                condition=Q(latitude__isnull=True) | (Q(latitude__gte=-90) & Q(latitude__lte=90)),
                name="parties_customer_latitude_range",
            ),
            models.CheckConstraint(
                condition=Q(longitude__isnull=True)
                | (Q(longitude__gte=-180) & Q(longitude__lte=180)),
                name="parties_customer_longitude_range",
            ),
            models.CheckConstraint(
                condition=Q(is_walk_in=True)
                | (Q(latitude__isnull=False) & Q(longitude__isnull=False) & ~Q(address="")),
                name="parties_customer_wholesale_has_address_and_location",
                violation_error_message="A wholesale customer needs an address and a map location.",
            ),
            models.CheckConstraint(
                condition=Q(is_walk_in=False)
                | (Q(latitude__isnull=True) & Q(longitude__isnull=True)),
                name="parties_customer_walk_in_has_no_location",
            ),
        ]
        indexes = [models.Index(fields=["phone"], name="parties_customer_phone")]

    def __str__(self):
        return self.name
