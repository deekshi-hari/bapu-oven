"""
Product catalogue (BACKEND_PLAN.md → PRODUCTS P.4).

* Unit      - how a product is sold: PCS (whole pieces) or KG (to the gram).
* Category  - groups products on the billing screens (Puffs, Cakes ...).
* Product   - one thing the bakery sells, with a retail and a wholesale price.
              A fixed-weight pack ("Plum Cake 500 g") points at the weighed
              product it is made of ("Plum Cake", sold per kg).

Nothing here is ever deleted: rows are deactivated (`is_active=False`).
Business rules that need the acting user or other rows (uniqueness messages,
"can't deactivate while in use", pack rules, warnings) live in services.py;
the database constraints below are a second line of defence.
"""

from decimal import Decimal

from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from apps.core.models import NoDeleteModel, TimeStampedModel

MIN_PRICE = Decimal("0.01")


class Unit(NoDeleteModel, TimeStampedModel):
    """A unit of sale. Seeded with PCS and KG (migration 0002)."""

    code = models.CharField(max_length=10, help_text="Short code, e.g. PCS or KG.")
    name = models.CharField(max_length=40, help_text='e.g. "Pieces", "Kilogram".')
    symbol = models.CharField(max_length=10, help_text='Printed on bills, e.g. "pcs", "kg".')
    allow_decimal = models.BooleanField(
        default=False, help_text="True if quantities may have decimals (e.g. 0.350 kg)."
    )
    decimal_places = models.PositiveSmallIntegerField(
        default=0, help_text="How many decimals a quantity may have (0-3)."
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                Lower("code"),
                name="catalog_unit_code_ci_unique",
                violation_error_message="A unit with this code already exists.",
            ),
            models.CheckConstraint(
                condition=Q(decimal_places__lte=3), name="catalog_unit_decimal_places_max_3"
            ),
            models.CheckConstraint(
                condition=Q(allow_decimal=True) | Q(decimal_places=0),
                name="catalog_unit_whole_units_have_no_decimals",
            ),
        ]

    def __str__(self):
        return self.code

    def quantity_error(self, quantity: Decimal) -> str | None:
        """Why `quantity` isn't valid for this unit, or None if it is.

        PCS: whole numbers only (1.5 pieces is refused).
        KG:  at most `decimal_places` decimals (0.350 ok, 0.3505 refused).
        Used by Billing when a line is added.
        """
        if quantity is None or quantity <= 0:
            return "The quantity must be more than zero."
        exponent = quantity.normalize().as_tuple().exponent
        decimals = max(0, -exponent) if isinstance(exponent, int) else 0
        allowed = self.decimal_places if self.allow_decimal else 0
        if decimals > allowed:
            if allowed == 0:
                return f"{self.name} must be a whole number."
            return f"{self.name} can have at most {allowed} decimals."
        return None


class Category(NoDeleteModel, TimeStampedModel):
    """A group of products, shown as a tab on the billing screens."""

    name = models.CharField(max_length=80)
    sort_order = models.PositiveIntegerField(
        default=0, help_text="Order of the tabs on the billing screens (low first)."
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "categories"
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="catalog_category_name_ci_unique",
                violation_error_message="A category with this name already exists.",
            ),
        ]

    def __str__(self):
        return self.name


class Product(NoDeleteModel, TimeStampedModel):
    """Something the bakery sells, by the piece or by the kg.

    Prices are per piece or per kg (the product's unit):
      * retail_price    - what a walk-in customer pays (required if sold_retail);
      * wholesale_price - what every wholesale customer pays (required if sold_wholesale).
    A fixed-weight pack is a PCS product with `pack_of` pointing at a KG product
    and `pack_weight` in kg, e.g. "Plum Cake 500 g" = 0.500 kg of "Plum Cake".
    """

    code = models.CharField(
        max_length=10, unique=True, editable=False, help_text="Automatic: P0001, P0002 ..."
    )
    name = models.CharField(max_length=120, help_text="Unique, ignoring case. Printed on bills.")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="products")
    retail_price = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="Walk-in price per piece or per kg.",
    )  # fmt: skip
    wholesale_price = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="Wholesale price per piece or per kg (same for every wholesale customer).",
    )  # fmt: skip
    sold_retail = models.BooleanField(default=True, help_text="Sold to walk-in customers.")
    sold_wholesale = models.BooleanField(default=True, help_text="Sold to wholesale customers.")
    pack_of = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="packs",
        help_text="For fixed-weight packs: the weighed (KG) product this pack is made of.",
    )
    pack_weight = models.DecimalField(
        max_digits=14, decimal_places=3, null=True, blank=True,
        help_text="Weight of one pack in kg, e.g. 0.500.",
    )  # fmt: skip
    is_manufactured = models.BooleanField(
        default=True, help_text="Made in the bakery (False = bought and resold)."
    )
    track_stock = models.BooleanField(default=True, help_text="Used by the Inventory feature.")
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="catalog_product_name_ci_unique",
                violation_error_message="A product with this name already exists.",
            ),
            models.CheckConstraint(
                condition=Q(sold_retail=True) | Q(sold_wholesale=True),
                name="catalog_product_sold_somewhere",
                violation_error_message="A product must be sold at the counter, wholesale or both.",
            ),
            models.CheckConstraint(
                # "isnull=False" matters: in SQL, NULL >= 0.01 is neither true nor
                # false, and a CHECK constraint only rejects false.
                condition=Q(sold_retail=False)
                | (Q(retail_price__isnull=False) & Q(retail_price__gte=MIN_PRICE)),
                name="catalog_product_retail_price_required",
                violation_error_message="A product sold at the counter needs a retail price.",
            ),
            models.CheckConstraint(
                condition=Q(sold_wholesale=False)
                | (Q(wholesale_price__isnull=False) & Q(wholesale_price__gte=MIN_PRICE)),
                name="catalog_product_wholesale_price_required",
                violation_error_message="A product sold wholesale needs a wholesale price.",
            ),
            models.CheckConstraint(
                condition=Q(retail_price__isnull=True) | Q(retail_price__gte=0),
                name="catalog_product_retail_price_not_negative",
            ),
            models.CheckConstraint(
                condition=Q(wholesale_price__isnull=True) | Q(wholesale_price__gte=0),
                name="catalog_product_wholesale_price_not_negative",
            ),
            models.CheckConstraint(
                condition=(Q(pack_of__isnull=True) & Q(pack_weight__isnull=True))
                | (Q(pack_of__isnull=False) & Q(pack_weight__isnull=False) & Q(pack_weight__gt=0)),
                name="catalog_product_pack_needs_weight",
                violation_error_message="A pack needs both the weighed product and a weight.",
            ),
        ]
        indexes = [models.Index(fields=["is_active", "category"], name="catalog_prod_active_cat")]

    def __str__(self):
        return self.name

    @property
    def is_pack(self) -> bool:
        """True for a fixed-weight pack (it has `pack_of`)."""
        return self.pack_of_id is not None

    def price_for(self, channel: str) -> Decimal | None:
        """The price for "retail" or "wholesale"."""
        return self.retail_price if channel == "retail" else self.wholesale_price

    def sold_on(self, channel: str) -> bool:
        """Whether the product is sold on "retail" or "wholesale"."""
        return self.sold_retail if channel == "retail" else self.sold_wholesale
