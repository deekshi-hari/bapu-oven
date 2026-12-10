"""
Wholesale customers CSV import and export (BACKEND_PLAN.md → PRODUCTS P.9).

Import runs every row through the same service functions as the screens
(create_customer / update_customer / update_credit_settings), in its own
savepoint; the whole file is rolled back on a dry run or if any row fails,
so it is saved **all or nothing**. The walk-in customer is never exported or
touched by an import.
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
    parse_decimal,
    read_csv,
)
from apps.core.errors import DomainError, bad_request

from . import services
from .models import Customer

COLUMNS = [
    "code", "name", "contact_person", "phone", "alt_phone", "address",
    "latitude", "longitude", "credit_limit",
]  # fmt: skip
# Import only: a pasted Google Maps link or "lat, lng" text, used when latitude
# and longitude are blank (CUSTOMER ACCOUNT A.7). The template shows it.
MAP_LINK = "map_link"
REQUIRED = {"name"}
TEMPLATE_COLUMNS = [*COLUMNS, MAP_LINK]
TEMPLATE_ROWS = [
    ["", "Hotel Sagar", "Ramesh", "9845012345", "", "12 MG Road, Bengaluru",
     "12.975526", "77.606934", "5000.00", ""],
    ["", "Sri Krishna Tea Stall", "Mohan", "9900011122", "9900011133", "Bus stand, Mysuru",
     "", "", "2000.00", "https://www.google.com/maps/@12.308603,76.653155,17z"],
]  # fmt: skip
IMPORT_REASON = "CSV import"


def customer_row(customer: Customer) -> list:
    """One customer as a CSV row (same columns as the import)."""
    return [
        customer.code,
        customer.name,
        customer.contact_person,
        customer.phone,
        customer.alt_phone,
        customer.address,
        customer.latitude if customer.latitude is not None else "",
        customer.longitude if customer.longitude is not None else "",
        customer.credit_limit,
    ]


def export_customers(queryset):
    """CSV download of wholesale customers in `queryset` (list filters apply;
    the walk-in customer is always left out)."""
    customers = queryset.filter(is_walk_in=False).order_by("name")
    return csv_response("customers", COLUMNS, [customer_row(c) for c in customers])


def import_template():
    """A CSV with the right columns (plus the optional map_link) and two example
    rows: one with latitude/longitude, one with a Google Maps link."""
    return csv_response("customers-template", TEMPLATE_COLUMNS, TEMPLATE_ROWS)


def _location_inputs(row: CsvRow) -> dict:
    """The map location cells as service inputs ({} when all are blank: keep the
    current location on update; the service refuses a new customer without one).

    latitude/longitude win when either is filled (only one filled → the service
    says "give both"); otherwise a filled map_link is used.
    """
    latitude, longitude = row.get("latitude"), row.get("longitude")
    if latitude or longitude:
        return {"latitude": latitude or None, "longitude": longitude or None}
    if row.get(MAP_LINK):
        return {"map_link": row.get(MAP_LINK)}
    return {}


def _import_row(actor, row: CsvRow) -> dict:
    """Create or update the wholesale customer for one row.

    Matching: by `code` if filled (it must exist and not be the walk-in),
    otherwise by name ignoring case. Blank cells keep the current value when
    updating. A new customer needs an address and a map location (latitude +
    longitude, or map_link), like on the screen. A changed credit limit goes
    through update_credit_settings with the reason "CSV import" (so it is
    audited like any credit change).
    """
    existing = None
    code = row.get("code")
    if code:
        existing = Customer.objects.filter(code__iexact=code, is_walk_in=False).first()
        if existing is None:
            raise RowError({"code": [f'No wholesale customer has code "{code}".']})
    elif row.get("name"):
        existing = Customer.objects.filter(is_walk_in=False, name__iexact=row.get("name")).first()
    if existing is None and not row.get("name"):
        raise RowError({"name": ["Required."]})

    try:
        limit = parse_decimal(row.get("credit_limit"))
    except ValueError as exc:
        raise RowError({"credit_limit": [str(exc)]}) from exc

    profile = {
        name: row.get(name)
        for name in ("name", "contact_person", "phone", "alt_phone", "address")
        if row.get(name) or existing is None
    }
    profile.update(_location_inputs(row))
    if existing is None:
        customer, _ = services.create_customer(actor, credit_limit=limit or 0, **profile)
        return {"line": row.line, "action": "create", "code": customer.code,
                "name": customer.name, "notes": []}  # fmt: skip

    tracked = (*services.PROFILE_FIELDS, *services.LOCATION_FIELDS)
    before = (services.snapshot(existing, tracked), existing.credit_limit)
    customer, _ = services.update_customer(actor, existing, **profile)
    if limit is not None and limit != customer.credit_limit:
        customer, _ = services.update_credit_settings(
            actor, customer, reason=IMPORT_REASON, credit_limit=limit
        )
    after = (services.snapshot(customer, tracked), customer.credit_limit)
    return {
        "line": row.line,
        "action": "unchanged" if before == after else "update",
        "code": customer.code,
        "name": customer.name,
        "notes": [],
    }


def import_customers(actor, upload, *, dry_run: bool = True) -> dict:
    """Import wholesale customers from a CSV file (columns in COLUMNS plus the
    optional map_link; only the `name` column must be present. New customers
    also need phone, address and a location).

    * dry_run=True (default): check every row, report what would happen, save nothing.
    * dry_run=False: save **all rows or none**; any row error → nothing saved and
      400 IMPORT_INVALID with the full report.
    Returns the same report shape as the products import.
    Rules: needs `customers.manage` (checked here and by every service it calls).
    Audit (applied imports only): import.customers with the counts, plus the
    usual customer.* entries for each row.
    """
    require_permission(actor, services.MANAGE)
    rows = read_csv(upload, required=REQUIRED, optional=set(TEMPLATE_COLUMNS) - REQUIRED)
    results = []
    with transaction.atomic():
        for row in rows:
            try:
                with transaction.atomic():
                    results.append(_import_row(actor, row))
            except RowError as exc:
                results.append(error_row(row, exc.errors))
            except DomainError as exc:
                results.append(error_row(row, errors_from_domain(exc)))
        report = build_report(results, dry_run)
        if dry_run or not report["valid"]:
            transaction.set_rollback(True)
        else:
            log_event(
                actions.IMPORT_CUSTOMERS,
                actor=actor,
                target_repr=f"{len(results)} customer row(s)",
                metadata={"file": getattr(upload, "name", ""), **report["summary"]},
            )
    if not dry_run and not report["valid"]:
        raise bad_request(
            "IMPORT_INVALID", "Nothing was imported: fix the rows with errors and try again.",
            report,
        )  # fmt: skip
    return report
