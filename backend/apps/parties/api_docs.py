"""
Swagger/OpenAPI documentation for the customer endpoints. Kept out of views.py
so the views stay short. Common errors (400/401/403/404/429) are added by
apps/core/openapi.py; only endpoint-specific errors are listed here.
"""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)

from apps.catalog.api_docs import IMPORT_DESCRIPTION, IMPORT_ERRORS
from apps.core.openapi import error_response
from apps.core.serializers import CsvImportSerializer, ImportReportSerializer

from .serializers import (
    CreditSettingsSerializer,
    CreditStatusSerializer,
    CustomerActivationReplySerializer,
    CustomerCreateSerializer,
    CustomerDetailSerializer,
    CustomerListSerializer,
    CustomerUpdateSerializer,
)

CSV_RESPONSE = {
    (200, "text/csv"): OpenApiResponse(
        OpenApiTypes.STR, description="CSV file (UTF-8 with BOM, opens in Excel)."
    )
}
_CREDIT = {
    "status": "NEAR_LIMIT",
    "credit_limit": "5000.00",
    "outstanding": "4200.00",
    "available": "800.00",
    "utilisation_pct": "84.0",
    "overdue": "0.00",
    "oldest_overdue_date": None,
    "overdue_bills": 0,
    "credit_hold": False,
    "credit_hold_reason": "",
    "due_days": 1,
}
_CUSTOMER = {
    "id": 1,
    "code": "C0001",
    "name": "Hotel Sagar",
    "contact_person": "Ramesh",
    "phone": "9845012345",
    "address": "12 MG Road, Bengaluru",
    "latitude": "12.975526",
    "longitude": "77.606934",
    "map_url": "https://www.google.com/maps/search/?api=1&query=12.975526,77.606934",
    "credit_limit": "5000.00",
    "credit_hold": False,
    "outstanding_balance": "4200.00",
    "credit_status": "NEAR_LIMIT",
    "is_walk_in": False,
    "is_active": True,
    "alt_phone": "",
    "notes": "",
    "credit_hold_reason": "",
    "credit": _CREDIT,
    "created_at": "2025-06-01T08:00:00+05:30",
    "updated_at": "2025-06-01T08:00:00+05:30",
}
_WALK_IN = error_response(
    "Not possible for the walk-in customer.",
    ("WALK_IN_CUSTOMER", "The walk-in customer can't be changed like this."),
)
_CUSTOMER_ERRORS = error_response(
    "Invalid phone, duplicate name, missing address or location, or a bad location.",
    (
        "INVALID_PHONE",
        "Enter a 10-digit phone number.",
        {"phone": ["Enter a 10-digit phone number, e.g. 9845012345."]},
    ),
    (
        "DUPLICATE_NAME",
        "A customer with this name already exists.",
        {"name": ['"Hotel Sagar" is already used.']},
    ),
    (
        "VALIDATION_ERROR",
        "Please correct the highlighted fields.",
        {
            "address": ["A wholesale customer needs an address."],
            "location": [
                "A wholesale customer needs a map location: latitude and longitude, or a "
                "Google Maps link."
            ],
        },
    ),
    (
        "INVALID_LOCATION",
        "0, 0 is not the customer's location. Pick the place on the map again.",
        {"location": ["0, 0 is not a real location."]},
    ),
    (
        "MAP_LINK_NO_COORDINATES",
        "This link doesn't contain the coordinates (short share links like maps.app.goo.gl "
        "don't). In Google Maps, long-press the place and copy the numbers shown "
        "(e.g. 12.971599, 77.594566), or paste the full link from the browser's address bar.",
        {"map_link": ["No coordinates found in this link."]},
    ),
)
_LOCATION_HELP = (
    " **Map location** (required for every wholesale customer): send `latitude` + `longitude` "
    '(e.g. from the phone\'s "use my current location"; rounded to 6 decimals) **or** '
    "`map_link`: a Google Maps link from the browser's address bar (`@lat,lng`, `?q=lat,lng`, "
    '`!3d…!4d…`) or the "12.975526, 77.606934" text Google Maps shows when you long-press '
    "a place. Short share links (maps.app.goo.gl) don't contain the coordinates → 400 "
    "MAP_LINK_NO_COORDINATES. A point outside India is saved with the warning "
    "LOCATION_OUTSIDE_INDIA (latitude and longitude swapped?). Every reply has `map_url`, "
    "which opens the place in Google Maps."
)

CUSTOMERS = extend_schema_view(
    list=extend_schema(
        tags=["customers"],
        summary="Wholesale customers",
        description=(
            "Wholesale customers with their address, map location (`map_url` opens it in "
            "Google Maps) and credit status. The walk-in customer is left out "
            "unless `include_walk_in=true`. `search` looks in code, name, contact and phones; "
            "`ordering`: name, code, outstanding_balance, credit_limit, created_at."
        ),
        parameters=[
            OpenApiParameter(
                "include_walk_in",
                bool,
                OpenApiParameter.QUERY,
                description="Also list the built-in walk-in customer.",
            )
        ],
        responses={200: CustomerListSerializer(many=True)},
    ),
    retrieve=extend_schema(
        tags=["customers"],
        summary="One customer",
        description="A customer in full, with the credit status (null for the walk-in customer).",
        responses={200: CustomerDetailSerializer},
        examples=[OpenApiExample("Hotel Sagar", value=_CUSTOMER, response_only=True)],
    ),
    create=extend_schema(
        tags=["customers"],
        summary="Create a wholesale customer",
        description=(
            "The code (C0001 ...) is given automatically; the name must be unique, and a phone "
            "number (+91, spaces and a leading 0 are removed), a text `address` and a map "
            "location are required. `credit_limit` 0 means the customer normally pays cash. "
            "The reply has a `warnings` list (POSSIBLE_DUPLICATE if another customer has the "
            "same phone; LOCATION_OUTSIDE_INDIA)." + _LOCATION_HELP
        ),
        request=CustomerCreateSerializer,
        responses={201: CustomerCreateSerializer, 400: _CUSTOMER_ERRORS},
        examples=[
            OpenApiExample(
                "Hotel Sagar",
                value={
                    "name": "Hotel Sagar",
                    "phone": "+91 98450 12345",
                    "contact_person": "Ramesh",
                    "address": "12 MG Road, Bengaluru",
                    "latitude": 12.975526,
                    "longitude": 77.606934,
                    "credit_limit": "5000.00",
                },
                request_only=True,
            ),
            OpenApiExample(
                "With a Google Maps link",
                value={
                    "name": "Sri Krishna Tea Stall",
                    "phone": "9900011122",
                    "address": "Bus stand, Mysuru",
                    "map_link": "https://www.google.com/maps/@12.308603,76.653155,17z",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Created",
                value={
                    **_CUSTOMER,
                    "outstanding_balance": "0.00",
                    "credit_status": "OK",
                    "warnings": [],
                },
                response_only=True,
                status_codes=["201"],
            ),
        ],
    ),
    partial_update=extend_schema(
        tags=["customers"],
        summary="Edit a customer",
        description=(
            "Change name, contact, phones, address, map location or notes. A wholesale "
            "customer's phone, address and location can't be cleared. Credit settings have "
            "their own endpoint (`credit/`). For the walk-in customer only the name can change."
            + _LOCATION_HELP
        ),
        request=CustomerUpdateSerializer,
        responses={200: CustomerUpdateSerializer, 400: _CUSTOMER_ERRORS, 409: _WALK_IN},
    ),
    deactivate=extend_schema(
        tags=["customers"],
        summary="Deactivate a customer",
        description=(
            "Hide a wholesale customer. Refused while they owe money, and never for the "
            "walk-in customer."
        ),
        request=None,
        responses={
            200: CustomerActivationReplySerializer,
            409: error_response(
                "Money is owed, or it is the walk-in customer.",
                (
                    "CUSTOMER_HAS_DUES",
                    "This customer still owes ₹1200.00. Collect it before deactivating.",
                    {"outstanding": "1200.00"},
                ),
                ("WALK_IN_CUSTOMER", "The walk-in customer can't be deactivated."),
            ),
        },
    ),
    activate=extend_schema(
        tags=["customers"],
        summary="Activate a customer",
        description="Make a deactivated wholesale customer available again.",
        request=None,
        responses={200: CustomerActivationReplySerializer, 409: _WALK_IN},
    ),
    credit=extend_schema(
        methods=["GET"],
        tags=["customers"],
        summary="Credit status",
        description=(
            "Limit, outstanding, available, overdue and a status word (ON_HOLD, OVERDUE, "
            "OVER_LIMIT, NEAR_LIMIT, CASH_CUSTOMER, OK). All statuses are **information only**: "
            "credit never blocks a bill. Credit bills are due the next day (`due_days`)."
        ),
        responses={200: CreditStatusSerializer, 409: _WALK_IN},
        examples=[OpenApiExample("Near the limit", value=_CREDIT, response_only=True)],
    ),
    walk_in=extend_schema(
        tags=["customers"],
        summary="The walk-in customer",
        description="The built-in anonymous customer (C0000) used for every counter sale.",
        responses={200: CustomerDetailSerializer},
    ),
    export=extend_schema(
        tags=["customers"],
        summary="Export customers (CSV)",
        description=(
            "Download wholesale customers as CSV (same columns as the import, same filters as "
            "the list). The walk-in customer is never exported."
        ),
        responses=CSV_RESPONSE,
    ),
    import_template=extend_schema(
        tags=["customers"],
        summary="Customer import template (CSV)",
        description=(
            "A CSV with the import columns and two example rows: one with `latitude` and "
            "`longitude`, one with a `map_link` instead."
        ),
        responses=CSV_RESPONSE,
    ),
    import_csv=extend_schema(
        tags=["customers"],
        summary="Import customers (CSV)",
        description=IMPORT_DESCRIPTION
        + " A changed credit limit is saved as a credit change with the reason 'CSV import'."
        " New customers need `phone`, `address` and a location: `latitude` + `longitude`, or "
        "`map_link` (used when the numbers are blank). Blank cells keep the current value "
        "when updating.",
        request={"multipart/form-data": CsvImportSerializer},
        responses={200: ImportReportSerializer, 400: IMPORT_ERRORS},
    ),
)

# PATCH customers/{id}/credit/ is a second method on the `credit` action, so its
# docs are applied directly to that method in views.py.
UPDATE_CREDIT = extend_schema(
    methods=["PATCH"],
    tags=["customers"],
    summary="Change credit limit / hold",
    description=(
        "Owner and Manager. A `reason` is required (kept in the audit log). Switching the "
        "hold on needs `credit_hold_reason` (the cashier sees it). These settings only make "
        "warnings on credit bills; they never block billing. Reply: the new credit status "
        "plus `warnings` (LIMIT_BELOW_OUTSTANDING)."
    ),
    request=CreditSettingsSerializer,
    responses={200: CreditSettingsSerializer, 409: _WALK_IN},
    examples=[
        OpenApiExample(
            "Raise the limit",
            value={"credit_limit": "8000.00", "reason": "Orders grew for the wedding season"},
            request_only=True,
        ),
        OpenApiExample(
            "Put on hold",
            value={
                "credit_hold": True,
                "credit_hold_reason": "Paid late twice this month",
                "reason": "Late payments",
            },
            request_only=True,
        ),
    ],
)
