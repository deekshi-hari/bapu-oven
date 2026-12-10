"""
Products CSV import and export (BACKEND_PLAN.md → PRODUCTS P.9).

Import runs every row through the same service functions as the screens
(create_product / update_product / set_product_active / create_category), so
a CSV row is checked exactly like a form. Each row runs in its own savepoint;
at the end everything is rolled back if it was a dry run or any row failed,
so a file is saved **all or nothing**.
"""

from django.db import transaction

from apps.accounts.services import require_permission
from apps.audit import actions
from apps.audit.services import log_event
from apps.core.csv_tools import (
    CsvRow,
    RowError,
    build_report,
    csv_response,
    error_row,
    errors_from_domain,
    format_bool,
    parse_bool,
    parse_decimal,
    read_csv,
)
from apps.core.errors import DomainError, bad_request

from . import services
from .models import Category, Product, Unit

COLUMNS = [
    "code",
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
    "is_active",
]
REQUIRED = {"name"}

# Example rows for the template (prices are only examples).
TEMPLATE_ROWS = [
    ["", "Egg Puff", "Puffs", "PCS", "15.00", "12.00", "yes", "yes", "", "", "yes", "yes"],
    ["", "Tea Cake", "Cakes", "KG", "360.00", "320.00", "yes", "yes", "", "", "yes", "yes"],
    ["", "Plum Cake", "Cakes", "KG", "480.00", "420.00", "yes", "yes", "", "", "yes", "yes"],
    [
        "", "Plum Cake 500 g", "Cakes", "PCS", "250.00", "220.00",
        "yes", "yes", "Plum Cake", "0.500", "yes", "yes",
    ],
]  # fmt: skip


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
def product_row(product: Product) -> list:
    """One product as a CSV row (same columns as the import)."""
    return [
        product.code,
        product.name,
        product.category.name,
        product.unit.code,
        product.retail_price,
        product.wholesale_price,
        format_bool(product.sold_retail),
        format_bool(product.sold_wholesale),
        product.pack_of.name if product.pack_of_id else "",
        product.pack_weight,
        format_bool(product.is_manufactured),
        format_bool(product.is_active),
    ]


def export_products(queryset):
    """CSV download of `queryset` (the list endpoint's filters apply).

    Export → edit prices in Excel → import is the price-change workflow; an
    export of wholesale products is the wholesale rate card.
    """
    products = queryset.select_related("category", "unit", "pack_of").order_by("name")
    return csv_response("products", COLUMNS, [product_row(p) for p in products])


def import_template():
    """An empty-to-fill CSV with the right columns and four example rows."""
    return csv_response("products-template", COLUMNS, TEMPLATE_ROWS)


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------
def _parse(row: CsvRow, *, creating: bool) -> tuple[dict, dict]:
    """Read the cells of one row.

    Returns (fields, extras): `fields` go to create_product/update_product,
    `extras` holds `is_active` and notes. Blank cells: defaults when creating,
    "keep the current value" when updating.
    """
    fields, errors, notes = {}, {}, []

    def cell(name):
        return row.get(name)

    if cell("name"):
        fields["name"] = cell("name")

    if cell("category"):
        category = Category.objects.filter(name__iexact=cell("category")).first()
        if category is None:
            fields["_new_category"] = cell("category")
            notes.append(f'Category "{cell("category")}" will be created.')
        else:
            fields["category"] = category
    elif creating:
        errors["category"] = ["Required for a new product."]

    if cell("unit"):
        unit = Unit.objects.filter(code__iexact=cell("unit")).first()
        if unit is None:
            errors["unit"] = [f'Unknown unit "{cell("unit")}". Use PCS or KG.']
        else:
            fields["unit"] = unit
    elif creating:
        errors["unit"] = ["Required for a new product (PCS or KG)."]

    for name in ("retail_price", "wholesale_price", "pack_weight"):
        try:
            value = parse_decimal(cell(name))
        except ValueError as exc:
            errors[name] = [str(exc)]
            continue
        if value is not None:
            fields[name] = value

    for name in ("sold_retail", "sold_wholesale", "is_manufactured"):
        if cell(name) or creating:
            try:
                fields[name] = parse_bool(cell(name), True)
            except ValueError as exc:
                errors[name] = [str(exc)]

    if cell("pack_of"):
        base = Product.objects.filter(name__iexact=cell("pack_of")).first()
        if base is None:
            errors["pack_of"] = [f'No product called "{cell("pack_of")}".']
        else:
            fields["pack_of"] = base

    extras = {"notes": notes}
    if cell("is_active"):
        try:
            extras["is_active"] = parse_bool(cell("is_active"), True)
        except ValueError as exc:
            errors["is_active"] = [str(exc)]
    if errors:
        raise RowError(errors)
    return fields, extras


def _import_row(actor, row: CsvRow) -> dict:
    """Create or update the product for one row (inside the caller's savepoint).

    Matching: by `code` if filled (it must exist), otherwise by name ignoring case.
    Returns the row report: {"line", "action", "code", "name", "notes"}.
    """
    existing = None
    if row.get("code"):
        existing = Product.objects.filter(code__iexact=row.get("code")).first()
        if existing is None:
            raise RowError({"code": [f'No product has code "{row.get("code")}".']})
    elif row.get("name"):
        existing = Product.objects.filter(name__iexact=row.get("name")).first()
    if existing is None and not row.get("name"):
        raise RowError({"name": ["Required."]})

    fields, extras = _parse(row, creating=existing is None)
    new_category = fields.pop("_new_category", None)
    if new_category:
        fields["category"] = services.create_category(actor, name=new_category)

    if existing is None:
        product, _ = services.create_product(actor, **fields)
        action = "create"
    else:
        before = services.product_snapshot(existing), existing.is_active
        product, _ = services.update_product(actor, existing, **fields)
        action = "update"
    if "is_active" in extras and extras["is_active"] != product.is_active:
        product, _ = services.set_product_active(actor, product, extras["is_active"])
    if action == "update" and (services.product_snapshot(product), product.is_active) == before:
        action = "unchanged"
    return {
        "line": row.line,
        "action": action,
        "code": product.code,
        "name": product.name,
        "notes": extras["notes"],
    }


def import_products(actor, upload, *, dry_run: bool = True) -> dict:
    """Import products from a CSV file (columns in COLUMNS; only `name` required).

    * dry_run=True (default): check every row, report what would happen, save nothing.
    * dry_run=False: save **all rows or none**. If any row has an error nothing
      is saved and 400 IMPORT_INVALID is raised with the full report.
    Rows that make packs are processed after the others, so a pack may refer
    to a weighed product anywhere in the same file. A category that doesn't
    exist yet is created (noted in the report).
    Returns {"dry_run", "valid", "summary": {rows, create, update, unchanged,
    errors}, "rows": [{"line", "action", "code", "name", "notes", "errors"}]}.
    Rules: needs `catalog.manage` (checked here and by every service it calls).
    Audit (applied imports only): import.products with the counts, plus the
    usual product.created / product.updated / ... entries for each row.
    """
    require_permission(actor, services.MANAGE)
    rows = read_csv(upload, required=REQUIRED, optional=set(COLUMNS) - REQUIRED)
    ordered = sorted(rows, key=lambda r: (1 if r.get("pack_of") else 0, r.line))
    results = []
    with transaction.atomic():
        for row in ordered:
            try:
                with transaction.atomic():
                    results.append(_import_row(actor, row))
            except RowError as exc:
                results.append(error_row(row, exc.errors))
            except DomainError as exc:
                results.append(error_row(row, errors_from_domain(exc)))
        results.sort(key=lambda r: r["line"])
        report = build_report(results, dry_run)
        if dry_run or not report["valid"]:
            transaction.set_rollback(True)
        else:
            log_event(
                actions.IMPORT_PRODUCTS,
                actor=actor,
                target_repr=f"{len(results)} product row(s)",
                metadata={"file": getattr(upload, "name", ""), **report["summary"]},
            )
    if not dry_run and not report["valid"]:
        raise bad_request(
            "IMPORT_INVALID", "Nothing was imported: fix the rows with errors and try again.",
            report,
        )  # fmt: skip
    return report
