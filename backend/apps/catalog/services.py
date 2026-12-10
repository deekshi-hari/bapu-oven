"""
Product catalogue business rules (BACKEND_PLAN.md → PRODUCTS P.6 / P.7).

Every rule about units, categories, products, prices and the billing-screen
data lives here. Views and serializers only check the shape of input and
call these functions, so the same rules apply to the API, CSV imports and
scripts. CSV import/export is in csv_io.py and uses these functions too.

Conventions (same as accounts/services.py):
  * Functions that change data run in `transaction.atomic()` and write their
    audit entry in the same transaction.
  * `actor` is the logged-in user; each function checks the actor's
    permission itself (`catalog.manage` for changes).
  * Rule violations raise DomainError (400 / 409); soft problems are returned
    as a list of warnings next to the saved object: `(obj, warnings)`.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Max, Prefetch, Q

from apps.accounts.services import require_permission
from apps.audit import actions
from apps.audit.services import diff, log_event
from apps.core.errors import DomainError, bad_request, field_errors, full_clean_or_400, make_warning
from apps.core.models import Counter
from apps.core.money import ROUNDING_STEPS, q2, round_to_step, to_decimal

from .models import MIN_PRICE, Category, Product, Unit

MANAGE = "catalog.manage"
RETAIL, WHOLESALE = "retail", "wholesale"
CHANNELS = (RETAIL, WHOLESALE)

UNIT_EDITABLE_FIELDS = ("name", "symbol", "allow_decimal", "decimal_places")
CATEGORY_EDITABLE_FIELDS = ("name", "sort_order")
PRODUCT_EDITABLE_FIELDS = (
    "name",
    "category",
    "unit",
    "retail_price",
    "wholesale_price",
    "sold_retail",
    "sold_wholesale",
    "pack_of",
    "pack_weight",
    "is_manufactured",
    "track_stock",
    "description",
)
PRICE_FIELDS = ("retail_price", "wholesale_price")
UNIT_CODE_PATTERN = re.compile(r"^[A-Z0-9_]{1,10}$")
CATEGORY_SORT_STEP = 10


# ===========================================================================
# Errors
# ===========================================================================
class InUse(DomainError):
    """The record is still used by active products, so it can't be changed this way."""

    status_code = 409


def _conflict(code: str, message: str, **details) -> DomainError:
    """A 409 DomainError: the request is valid but a business rule forbids it now."""
    return InUse(message, code=code, details=details)


# ===========================================================================
# Small helpers
# ===========================================================================
def _clean_text(value) -> str:
    """Trim text input; None becomes ""."""
    return (value or "").strip()


def _reject_unknown_fields(fields: dict, allowed) -> None:
    """400 UNKNOWN_FIELD if `fields` has keys outside `allowed`."""
    unknown = sorted(set(fields) - set(allowed))
    if unknown:
        raise bad_request(
            "UNKNOWN_FIELD", "These fields can't be changed here.", {"fields": unknown}
        )


def _ensure_unique(model, field: str, value: str, exclude_pk=None, code="DUPLICATE_NAME"):
    """400 DUPLICATE_NAME (or `code`) if another row has `value` in `field`, ignoring case."""
    clash = model.objects.filter(**{f"{field}__iexact": value})
    if exclude_pk is not None:
        clash = clash.exclude(pk=exclude_pk)
    if clash.exists():
        raise bad_request(
            code,
            f"A {model._meta.verbose_name} with this {field} already exists.",
            {field: [f'"{value}" is already used.']},
        )


def product_snapshot(product: Product) -> dict:
    """Readable values for the audit log: names instead of ids for related rows."""
    return {
        "name": product.name,
        "category": product.category.name if product.category_id else None,
        "unit": product.unit.code if product.unit_id else None,
        "retail_price": product.retail_price,
        "wholesale_price": product.wholesale_price,
        "sold_retail": product.sold_retail,
        "sold_wholesale": product.sold_wholesale,
        "pack_of": product.pack_of.name if product.pack_of_id else None,
        "pack_weight": product.pack_weight,
        "is_manufactured": product.is_manufactured,
        "track_stock": product.track_stock,
        "description": product.description,
    }


def _lock(model, instance):
    """Re-read `instance` with a row lock inside the current transaction."""
    return model.objects.select_for_update().get(pk=instance.pk)


# ===========================================================================
# Units
# ===========================================================================
def unit_in_use(unit: Unit) -> bool:
    """True if any product (active or not) uses the unit. Its decimal rules are
    then locked, because existing quantities were entered under them."""
    return unit.products.exists()


def _check_unit_rules(allow_decimal: bool, decimal_places) -> int:
    """Validate the decimal rules of a unit and return `decimal_places` as int.

    Whole-number units (allow_decimal False) must have 0 decimals; decimal
    units need 1-3 decimals.
    """
    try:
        places = int(decimal_places)
    except (TypeError, ValueError) as exc:
        raise field_errors({"decimal_places": ["Use a whole number from 0 to 3."]}) from exc
    if not allow_decimal and places != 0:
        raise field_errors({"decimal_places": ["A whole-number unit can't have decimals; use 0."]})
    if allow_decimal and not 1 <= places <= 3:
        raise field_errors({"decimal_places": ["A decimal unit needs 1 to 3 decimals."]})
    return places


@transaction.atomic
def create_unit(
    actor,
    *,
    code: str,
    name: str,
    symbol: str,
    allow_decimal: bool = False,
    decimal_places: int = 0,
) -> Unit:
    """Create a unit of sale (e.g. BOX later).

    Rules: needs `catalog.manage`; `code` is upper-cased, 1-10 of A-Z 0-9 _,
    unique ignoring case (DUPLICATE_CODE); decimal rules as in `_check_unit_rules`.
    Audit: unit.created.
    """
    require_permission(actor, MANAGE)
    code = _clean_text(code).upper()
    if not UNIT_CODE_PATTERN.match(code):
        raise field_errors({"code": ["Use 1-10 letters, digits or _ (e.g. BOX)."]})
    _ensure_unique(Unit, "code", code, code="DUPLICATE_CODE")
    unit = Unit(
        code=code,
        name=_clean_text(name),
        symbol=_clean_text(symbol),
        allow_decimal=bool(allow_decimal),
        decimal_places=_check_unit_rules(bool(allow_decimal), decimal_places),
        created_by=actor,
    )
    full_clean_or_400(unit)
    unit.save()
    log_event(
        actions.UNIT_CREATED,
        actor=actor,
        target=unit,
        changes=diff({}, {f: getattr(unit, f) for f in ("code", *UNIT_EDITABLE_FIELDS)}),
    )
    return unit


@transaction.atomic
def update_unit(actor, unit: Unit, **fields) -> Unit:
    """Edit a unit's name, symbol or decimal rules. The code can't change.

    Rules: needs `catalog.manage`; only UNIT_EDITABLE_FIELDS; the decimal rules
    (`allow_decimal`, `decimal_places`) are locked once any product uses the
    unit (409 UNIT_RULES_LOCKED).
    Audit: unit.updated (only if something changed).
    """
    require_permission(actor, MANAGE)
    _reject_unknown_fields(fields, UNIT_EDITABLE_FIELDS)
    unit = _lock(Unit, unit)
    before = {f: getattr(unit, f) for f in UNIT_EDITABLE_FIELDS}

    for name in ("name", "symbol"):
        if name in fields:
            setattr(unit, name, _clean_text(fields[name]))
    if "allow_decimal" in fields or "decimal_places" in fields:
        allow = bool(fields.get("allow_decimal", unit.allow_decimal))
        places = fields.get("decimal_places", 0 if not allow else unit.decimal_places)
        places = _check_unit_rules(allow, places)
        if (allow, places) != (unit.allow_decimal, unit.decimal_places) and unit_in_use(unit):
            raise _conflict(
                "UNIT_RULES_LOCKED",
                "The decimal rules can't change: products already use this unit.",
                products=unit.products.count(),
            )
        unit.allow_decimal, unit.decimal_places = allow, places

    full_clean_or_400(unit)
    changes = diff(before, {f: getattr(unit, f) for f in UNIT_EDITABLE_FIELDS})
    if changes:
        unit.save()
        log_event(actions.UNIT_UPDATED, actor=actor, target=unit, changes=changes)
    return unit


@transaction.atomic
def set_unit_active(actor, unit: Unit, active: bool) -> Unit:
    """Deactivate or activate a unit.

    Rules: needs `catalog.manage`; a unit used by an **active** product can't
    be deactivated (409 UNIT_IN_USE, with the count). No change → no audit.
    Audit: unit.deactivated / unit.activated.
    """
    require_permission(actor, MANAGE)
    unit = _lock(Unit, unit)
    if unit.is_active == active:
        return unit
    if not active:
        in_use = unit.products.filter(is_active=True).count()
        if in_use:
            raise _conflict(
                "UNIT_IN_USE",
                f"{in_use} active product(s) use this unit. Change or deactivate them first.",
                active_products=in_use,
            )
    unit.is_active = active
    unit.save(update_fields=["is_active", "updated_at"])
    log_event(
        actions.UNIT_ACTIVATED if active else actions.UNIT_DEACTIVATED,
        actor=actor,
        target=unit,
        changes={"is_active": [not active, active]},
    )
    return unit


# ===========================================================================
# Categories
# ===========================================================================
def _next_sort_order() -> int:
    """A sort order after every existing category (new tabs go last)."""
    highest = Category.objects.aggregate(top=Max("sort_order"))["top"] or 0
    return highest + CATEGORY_SORT_STEP


@transaction.atomic
def create_category(actor, *, name: str, sort_order: int | None = None) -> Category:
    """Create a category. Without `sort_order` it goes after the existing ones.

    Rules: needs `catalog.manage`; name required, unique ignoring case (DUPLICATE_NAME).
    Audit: category.created.
    """
    require_permission(actor, MANAGE)
    name = _clean_text(name)
    if name:
        _ensure_unique(Category, "name", name)
    category = Category(
        name=name,
        sort_order=_next_sort_order() if sort_order is None else sort_order,
        created_by=actor,
    )
    full_clean_or_400(category)
    category.save()
    log_event(
        actions.CATEGORY_CREATED,
        actor=actor,
        target=category,
        changes=diff({}, {"name": category.name, "sort_order": category.sort_order}),
    )
    return category


@transaction.atomic
def update_category(actor, category: Category, **fields) -> Category:
    """Rename a category or change its position.

    Rules: needs `catalog.manage`; only `name` and `sort_order`; name unique
    ignoring case. Audit: category.updated (only if something changed).
    """
    require_permission(actor, MANAGE)
    _reject_unknown_fields(fields, CATEGORY_EDITABLE_FIELDS)
    category = _lock(Category, category)
    before = {f: getattr(category, f) for f in CATEGORY_EDITABLE_FIELDS}
    if "name" in fields:
        category.name = _clean_text(fields["name"])
        if category.name:
            _ensure_unique(Category, "name", category.name, exclude_pk=category.pk)
    if "sort_order" in fields:
        category.sort_order = fields["sort_order"]
    full_clean_or_400(category)
    changes = diff(before, {f: getattr(category, f) for f in CATEGORY_EDITABLE_FIELDS})
    if changes:
        category.save()
        log_event(actions.CATEGORY_UPDATED, actor=actor, target=category, changes=changes)
    return category


@transaction.atomic
def set_category_active(actor, category: Category, active: bool) -> Category:
    """Deactivate or activate a category.

    Rules: needs `catalog.manage`; a category with **active** products can't be
    deactivated (409 CATEGORY_IN_USE, with the count). No change → no audit.
    Audit: category.deactivated / category.activated.
    """
    require_permission(actor, MANAGE)
    category = _lock(Category, category)
    if category.is_active == active:
        return category
    if not active:
        in_use = category.products.filter(is_active=True).count()
        if in_use:
            raise _conflict(
                "CATEGORY_IN_USE",
                f"{in_use} active product(s) are in this category. Move or deactivate them first.",
                active_products=in_use,
            )
    category.is_active = active
    category.save(update_fields=["is_active", "updated_at"])
    log_event(
        actions.CATEGORY_ACTIVATED if active else actions.CATEGORY_DEACTIVATED,
        actor=actor,
        target=category,
        changes={"is_active": [not active, active]},
    )
    return category


@transaction.atomic
def reorder_categories(actor, ordered_ids: list[int]) -> list[Category]:
    """Set the order of the category tabs on the billing screens.

    `ordered_ids` must list **every** category id exactly once, in the new
    order; they get sort orders 10, 20, 30 ...
    Rules: needs `catalog.manage`; missing, unknown or repeated ids → 400.
    Audit: category.reordered (old and new order of names).
    """
    require_permission(actor, MANAGE)
    ids = list(ordered_ids or [])
    existing = list(Category.objects.select_for_update().order_by("sort_order", "name"))
    known = {c.pk for c in existing}
    problems = {}
    if len(ids) != len(set(ids)):
        problems["repeated"] = sorted({i for i in ids if ids.count(i) > 1})
    if set(ids) - known:
        problems["unknown"] = sorted(set(ids) - known)
    if known - set(ids):
        problems["missing"] = sorted(known - set(ids))
    if problems:
        raise bad_request(
            "VALIDATION_ERROR",
            "Send every category id exactly once, in the new order.",
            {"ids": ["Send every category id exactly once, in the new order."], **problems},
        )

    by_id = {c.pk: c for c in existing}
    before = [c.name for c in existing]
    for position, pk in enumerate(ids, start=1):
        category = by_id[pk]
        category.sort_order = position * CATEGORY_SORT_STEP
        category.save(update_fields=["sort_order", "updated_at"])
    after = [by_id[pk].name for pk in ids]
    if before != after:
        log_event(
            actions.CATEGORY_REORDERED,
            actor=actor,
            target_repr="Category order",
            changes={"order": [before, after]},
        )
    return [by_id[pk] for pk in ids]


# ===========================================================================
# Products
# ===========================================================================
def _next_product_code() -> str:
    """P0001, P0002 ... (no gaps: the counter rolls back with a failed save)."""
    return f"P{Counter.next_number('product'):04d}"


def _validate_product(product: Product, *, check_category: bool, check_unit: bool) -> list:
    """Apply every product rule; return the soft warnings.

    Errors (400):
      * VALIDATION_ERROR: empty name, inactive category/unit, not sold anywhere,
        negative price, too many decimals;
      * DUPLICATE_NAME: name used by another product (ignoring case);
      * PRICE_REQUIRED: sold at the counter without a retail price, or sold
        wholesale without a wholesale price;
      * INVALID_PACK: the pack rules in BACKEND_PLAN.md → PRODUCTS P.4.
    Warnings: WHOLESALE_ABOVE_RETAIL.
    """
    product.name = _clean_text(product.name)
    if product.name:
        _ensure_unique(Product, "name", product.name, exclude_pk=product.pk)

    errors = {}
    # Read the current state from the database, not from the (maybe stale) objects passed in.
    if check_category and product.category_id:
        if not Category.objects.filter(pk=product.category_id, is_active=True).exists():
            errors["category"] = ["This category is deactivated."]
    if check_unit and product.unit_id:
        if not Unit.objects.filter(pk=product.unit_id, is_active=True).exists():
            errors["unit"] = ["This unit is deactivated."]
    if not product.sold_retail and not product.sold_wholesale:
        errors["sold_retail"] = ["Sell the product at the counter, wholesale or both."]
    for field in PRICE_FIELDS:
        value = getattr(product, field)
        if value is not None and value < 0:
            errors[field] = ["A price can't be negative."]
    if errors:
        raise field_errors(errors)

    missing = {}
    if product.sold_retail and (product.retail_price is None or product.retail_price < MIN_PRICE):
        missing["retail_price"] = ["A product sold at the counter needs a retail price."]
    if product.sold_wholesale and (
        product.wholesale_price is None or product.wholesale_price < MIN_PRICE
    ):
        missing["wholesale_price"] = ["A product sold wholesale needs a wholesale price."]
    if missing:
        raise bad_request("PRICE_REQUIRED", "A price is missing.", missing)

    _validate_pack(product)
    full_clean_or_400(product)

    warnings = []
    if (
        product.retail_price is not None
        and product.wholesale_price is not None
        and product.wholesale_price > product.retail_price
    ):
        warnings.append(
            make_warning(
                "WHOLESALE_ABOVE_RETAIL",
                "The wholesale price is higher than the retail price.",
                retail_price=str(product.retail_price),
                wholesale_price=str(product.wholesale_price),
            )
        )
    return warnings


def _validate_pack(product: Product) -> None:
    """Fixed-weight pack rules (400 INVALID_PACK).

    A pack ("Plum Cake 500 g") must use a whole-number unit (PCS); the product
    it is a pack of must use a weight unit (KG), must not be a pack itself and
    must not be the same product; the pack weight must be > 0 with at most 3
    decimals. A product that has packs must keep a weight unit and can't
    itself become a pack.
    """
    problems = {}
    is_pack = product.pack_of_id is not None or product.pack_weight is not None
    if is_pack:
        if product.pack_of_id is None:
            problems["pack_of"] = ["Choose the weighed product this pack is made of."]
        if product.pack_weight is None:
            problems["pack_weight"] = ["Enter the weight of one pack in kg, e.g. 0.500."]
        elif product.pack_weight <= 0:
            problems["pack_weight"] = ["The pack weight must be more than 0."]
        elif -product.pack_weight.normalize().as_tuple().exponent > 3:
            problems["pack_weight"] = ["Use at most 3 decimals (grams)."]
        if product.unit_id and product.unit.allow_decimal:
            problems["unit"] = ["A pack is sold by the piece: use a whole-number unit (PCS)."]
        base = product.pack_of
        if base is not None:
            if product.pk is not None and base.pk == product.pk:
                problems["pack_of"] = ["A product can't be a pack of itself."]
            elif base.pack_of_id is not None:
                problems["pack_of"] = [f'"{base.name}" is itself a pack.']
            elif not base.unit.allow_decimal:
                problems["pack_of"] = [
                    f'"{base.name}" isn\'t sold by weight; a pack must be made of a KG product.'
                ]
    if product.pk is not None and product.packs.exists():
        if is_pack:
            problems["pack_of"] = ["This product has packs, so it can't be a pack itself."]
        if product.unit_id and not product.unit.allow_decimal:
            problems["unit"] = ["This product has packs, so it must stay a weight unit (KG)."]
    if problems:
        raise bad_request("INVALID_PACK", "The pack settings are not valid.", problems)


@transaction.atomic
def create_product(
    actor,
    *,
    name: str,
    category: Category,
    unit: Unit,
    retail_price=None,
    wholesale_price=None,
    sold_retail: bool = True,
    sold_wholesale: bool = True,
    pack_of: Product | None = None,
    pack_weight=None,
    is_manufactured: bool = True,
    track_stock: bool = True,
    description: str = "",
) -> tuple[Product, list]:
    """Create a product; returns (product, warnings).

    The code (P0001 ...) is given automatically. Prices are per piece or per kg.
    Rules: needs `catalog.manage`; everything in `_validate_product` (unique
    name, active category and unit, prices required per channel, pack rules).
    Audit: product.created (with all values).
    """
    require_permission(actor, MANAGE)
    product = Product(
        name=name,
        category=category,
        unit=unit,
        retail_price=retail_price,
        wholesale_price=wholesale_price,
        sold_retail=sold_retail,
        sold_wholesale=sold_wholesale,
        pack_of=pack_of,
        pack_weight=pack_weight,
        is_manufactured=is_manufactured,
        track_stock=track_stock,
        description=_clean_text(description),
        created_by=actor,
    )
    # The code is taken first (model validation needs it); if anything below
    # fails, the transaction rolls the counter back, so no number is lost.
    product.code = _next_product_code()
    warnings = _validate_product(product, check_category=True, check_unit=True)
    product.save()
    log_event(
        actions.PRODUCT_CREATED,
        actor=actor,
        target=product,
        changes=diff({}, product_snapshot(product)),
        metadata={"code": product.code},
    )
    return product, warnings


def _has_been_billed(product: Product) -> bool:
    """True if the product is on any bill (Feature 3). Its unit is then locked,
    because the quantities on those bills were entered in that unit."""
    from apps.sales.models import InvoiceLine  # avoids an import loop

    return InvoiceLine.objects.filter(product=product).exists()


@transaction.atomic
def update_product(actor, product: Product, **fields) -> tuple[Product, list]:
    """Edit a product; returns (product, warnings). Send only what changes.

    Rules: needs `catalog.manage`; only PRODUCT_EDITABLE_FIELDS (code and
    is_active can't be changed here); a newly chosen category/unit must be
    active; the unit can't change once the product is on a bill (409
    UNIT_LOCKED_BY_INVOICES); every rule in `_validate_product`.
    Audit: product.price_changed for retail/wholesale price changes and
    product.updated for everything else (each only if something changed).
    """
    require_permission(actor, MANAGE)
    _reject_unknown_fields(fields, PRODUCT_EDITABLE_FIELDS)
    product = _lock(Product, product)
    before = product_snapshot(product)
    for name, value in fields.items():
        if name == "description":
            value = _clean_text(value)
        setattr(product, name, value)

    if before["unit"] != product.unit.code and _has_been_billed(product):
        raise _conflict(
            "UNIT_LOCKED_BY_INVOICES",
            "This product is already on bills, so its unit can't change. "
            "Create a new product for the new unit instead.",
        )
    warnings = _validate_product(
        product,
        check_category="category" in fields and before["category"] != product.category.name,
        check_unit="unit" in fields and before["unit"] != product.unit.code,
    )
    changes = diff(before, product_snapshot(product))
    if not changes:
        return product, warnings

    product.save()
    price_changes = {k: changes.pop(k) for k in PRICE_FIELDS if k in changes}
    if changes:
        log_event(actions.PRODUCT_UPDATED, actor=actor, target=product, changes=changes)
    if price_changes:
        log_event(actions.PRODUCT_PRICE_CHANGED, actor=actor, target=product, changes=price_changes)
    return product, warnings


@transaction.atomic
def set_product_active(actor, product: Product, active: bool) -> tuple[Product, list]:
    """Deactivate or activate a product; returns (product, warnings).

    Deactivated products disappear from the billing screens but keep their
    history. Rules: needs `catalog.manage`; activating needs an active category
    and unit (400). Deactivating a weighed product whose packs are still active
    is allowed with the warning PACKS_STILL_ACTIVE. No change → no audit.
    Audit: product.deactivated / product.activated.
    """
    require_permission(actor, MANAGE)
    product = _lock(Product, product)
    warnings = []
    if product.is_active == active:
        return product, warnings
    if active:
        errors = {}
        if not product.category.is_active:
            errors["category"] = ["The category is deactivated; activate it first."]
        if not product.unit.is_active:
            errors["unit"] = ["The unit is deactivated; activate it first."]
        if errors:
            raise field_errors(errors)
    else:
        active_packs = list(product.packs.filter(is_active=True).values_list("name", flat=True))
        if active_packs:
            warnings.append(
                make_warning(
                    "PACKS_STILL_ACTIVE",
                    "Its packs are still on sale. Deactivate them too if they're no longer sold.",
                    packs=active_packs,
                )
            )
    product.is_active = active
    product.save(update_fields=["is_active", "updated_at"])
    log_event(
        actions.PRODUCT_ACTIVATED if active else actions.PRODUCT_DEACTIVATED,
        actor=actor,
        target=product,
        changes={"is_active": [not active, active]},
    )
    return product, warnings


# ===========================================================================
# Bulk price changes
# ===========================================================================
@dataclass
class PriceChange:
    """One price that a bulk change moves from `old` to `new`."""

    product: Product
    field: str  # "retail_price" or "wholesale_price"
    old: Decimal
    new: Decimal


def _new_price(old: Decimal, mode: str, value: Decimal, step: Decimal) -> Decimal:
    """Apply a % or ₹ change to one price and round it to `step`."""
    raw = old * (1 + value / 100) if mode == "percent" else old + value
    return round_to_step(raw, step)


@transaction.atomic
def bulk_update_prices(
    actor,
    *,
    target: str,
    mode: str,
    value,
    rounding="1",
    category: Category | None = None,
    product_ids: list[int] | None = None,
    include_inactive: bool = False,
    dry_run: bool = True,
) -> dict:
    """Raise or lower many prices at once, e.g. "+5% on all wholesale prices,
    rounded to ₹1". Returns {"dry_run", "applied", "count", "changes": [PriceChange]}.

    target:  "retail", "wholesale" or "both".
    mode:    "percent" (value 5 = +5 %, -10 = -10 %) or "amount" (value 2.00 = +₹2).
    rounding: step the new price is rounded to: 0.01, 0.50, 1, 5 or 10 (half up).
    Which products: all, one `category`, or the given `product_ids`; active
    only unless `include_inactive`. A price is changed only if the product is
    sold on that channel.
    dry_run (default True): work out the changes and save nothing.

    Rules: needs `catalog.manage`; no result may drop below ₹0.01
    (400 INVALID_PRICE_CHANGE lists them); unknown product ids → 400.
    Audit (when applied): one product.prices_bulk_changed entry listing every change.
    """
    require_permission(actor, MANAGE)
    errors = {}
    if target not in ("retail", "wholesale", "both"):
        errors["target"] = ['Use "retail", "wholesale" or "both".']
    if mode not in ("percent", "amount"):
        errors["mode"] = ['Use "percent" or "amount".']
    try:
        value = to_decimal(value)
    except Exception:  # noqa: BLE001 - any bad number is a field error
        errors["value"] = ["Enter a number."]
    try:
        step = to_decimal(rounding)
        if step not in ROUNDING_STEPS:
            raise ValueError
    except Exception:  # noqa: BLE001
        errors["rounding"] = ["Use 0.01, 0.50, 1, 5 or 10."]
    if errors:
        raise field_errors(errors)

    products = Product.objects.select_related("unit", "category").select_for_update()
    if not include_inactive:
        products = products.filter(is_active=True)
    if category is not None:
        products = products.filter(category=category)
    if product_ids:
        found = set(products.filter(pk__in=product_ids).values_list("pk", flat=True))
        missing = sorted(set(product_ids) - found)
        if missing:
            raise field_errors({"product_ids": [f"Unknown or inactive product ids: {missing}"]})
        products = products.filter(pk__in=product_ids)

    fields = PRICE_FIELDS if target == "both" else (f"{target}_price",)
    changes, too_low = [], []
    for product in products.order_by("name"):
        for field in fields:
            channel = RETAIL if field == "retail_price" else WHOLESALE
            old = getattr(product, field)
            if old is None or not product.sold_on(channel):
                continue
            new = _new_price(old, mode, value, step)
            if new < MIN_PRICE:
                too_low.append(f"{product.name} ({field}: {old} → {new})")
            elif new != old:
                changes.append(PriceChange(product, field, old, new))
    if too_low:
        raise bad_request(
            "INVALID_PRICE_CHANGE",
            "Some prices would drop below ₹0.01.",
            {"products": too_low},
        )

    if not dry_run and changes:
        for change in changes:
            setattr(change.product, change.field, change.new)
            change.product.save(update_fields=[change.field, "updated_at"])
        log_event(
            actions.PRODUCT_PRICES_BULK_CHANGED,
            actor=actor,
            target_repr=f"{len(changes)} price(s)",
            changes={
                f"{c.product.code} {c.product.name} {c.field}": [str(c.old), str(c.new)]
                for c in changes
            },
            metadata={
                "target": target,
                "mode": mode,
                "value": str(value),
                "rounding": str(step),
                "category": category.name if category else None,
                "product_ids": product_ids or None,
                "include_inactive": include_inactive,
            },
        )
    return {
        "dry_run": dry_run,
        "applied": not dry_run and bool(changes),
        "count": len(changes),
        "changes": changes,
    }


# ===========================================================================
# Billing-screen data and prices
# ===========================================================================
def channel_for(customer) -> str:
    """ "retail" for no customer or the walk-in customer, else "wholesale"."""
    return RETAIL if customer is None or customer.is_walk_in else WHOLESALE


def _screen_sort_key(product: Product):
    """Within a category: weighed products followed by their packs, lightest
    first ("Plum Cake", "Plum Cake 250 g", "Plum Cake 500 g", "Plum Cake 1 kg"),
    everything else by name."""
    base_name = product.pack_of.name if product.pack_of_id else product.name
    return (base_name.lower(), product.pack_of_id is not None, product.pack_weight or 0)


def screen_products(channel: str) -> list[dict]:
    """Everything a billing screen needs, in one call (no pagination; ~100 products).

    `channel` "retail" (counter, walk-in prices) or "wholesale" (wholesale prices).
    Returns active categories in tab order, each with its active products sold
    on that channel: [{"category": Category, "products": [Product, ...]}, ...].
    Categories with no products for the channel are left out.
    Read only; permission is checked by the view (`catalog.view`).
    """
    if channel not in CHANNELS:
        raise field_errors({"channel": ['Use "retail" or "wholesale".']})
    sold = Q(sold_retail=True) if channel == RETAIL else Q(sold_wholesale=True)
    products = Product.objects.filter(sold, is_active=True).select_related("unit", "pack_of")
    categories = (
        Category.objects.filter(is_active=True)
        .prefetch_related(Prefetch("products", queryset=products, to_attr="screen_products"))
        .order_by("sort_order", "name")
    )
    groups = []
    for category in categories:
        items = sorted(category.screen_products, key=_screen_sort_key)
        if items:
            groups.append({"category": category, "products": items})
    return groups


@dataclass
class PriceQuote:
    """The price one customer pays for one product."""

    product: Product
    channel: str  # "retail" or "wholesale"
    price: Decimal  # per piece or per kg (product.unit)


def resolve_price(customer, product: Product) -> PriceQuote:
    """What `customer` pays per unit of `product` (used by Billing).

    Walk-in (or no customer) → retail price; wholesale customer → wholesale
    price (the same for every wholesale customer).
    Errors (409): PRODUCT_INACTIVE; NOT_SOLD_RETAIL / NOT_SOLD_WHOLESALE when
    the product isn't sold to that kind of customer.
    """
    channel = channel_for(customer)
    if not product.is_active:
        raise _conflict("PRODUCT_INACTIVE", f'"{product.name}" is deactivated.')
    if not product.sold_on(channel):
        code = "NOT_SOLD_RETAIL" if channel == RETAIL else "NOT_SOLD_WHOLESALE"
        who = "walk-in" if channel == RETAIL else "wholesale"
        raise _conflict(code, f'"{product.name}" isn\'t sold to {who} customers.')
    return PriceQuote(product=product, channel=channel, price=q2(product.price_for(channel)))


# ===========================================================================
# Read helpers used by the views
# ===========================================================================
def units_with_counts():
    """Units annotated with `product_count` (all products using them)."""
    return Unit.objects.annotate(product_count=Count("products"))


def categories_with_counts():
    """Categories annotated with `product_count` and `active_product_count`."""
    return Category.objects.annotate(
        product_count=Count("products"),
        active_product_count=Count("products", filter=Q(products__is_active=True)),
    )
