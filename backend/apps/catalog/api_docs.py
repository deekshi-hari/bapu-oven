"""
Swagger/OpenAPI documentation for the catalogue endpoints (units, categories,
products). Kept out of views.py so the views stay short. The common errors
(400 validation, 401, 403, 404, 429) are added by apps/core/openapi.py; only
endpoint-specific errors are listed here.
"""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)

from apps.core.openapi import error_response
from apps.core.serializers import CsvImportSerializer, ImportReportSerializer

from .serializers import (
    BulkPriceResultSerializer,
    BulkPriceUpdateSerializer,
    CategoryCreateSerializer,
    CategoryReorderSerializer,
    CategorySerializer,
    CategoryUpdateSerializer,
    ProductActivationReplySerializer,
    ProductCreateSerializer,
    ProductDetailSerializer,
    ProductListSerializer,
    ProductUpdateSerializer,
    ScreenSerializer,
    UnitCreateSerializer,
    UnitSerializer,
    UnitUpdateSerializer,
)

CSV_RESPONSE = {
    (200, "text/csv"): OpenApiResponse(
        OpenApiTypes.STR, description="CSV file (UTF-8 with BOM, opens in Excel)."
    )
}
IMPORT_ERRORS = error_response(
    "The file can't be read, or (when applying) a row has errors: nothing was saved.",
    (
        "IMPORT_INVALID",
        "The columns don't match the template.",
        {"missing_columns": ["name"], "expected_columns": ["name", "category", "..."]},
    ),
    ("IMPORT_TOO_LARGE", "The file has more than 5000 rows.", {"max_rows": 5000}),
)
IMPORT_DESCRIPTION = (
    "Upload a CSV (multipart field `file`). With `dry_run=true` (the default) every row is "
    "checked and the report says what would happen (create / update / unchanged / error); "
    "nothing is saved. With `dry_run=false` the file is saved **all or nothing**: if any row "
    "has an error, nothing is saved and 400 IMPORT_INVALID returns the report. Rows are "
    "matched by `code` (from an export) or by name. Blank cells keep the current value when "
    "updating. Files from Excel ('Save as → CSV UTF-8'), comma or semicolon separated, up to "
    "2 MB / 5,000 rows."
)

# =============================================================================
# Units
# =============================================================================
_UNIT = {
    "id": 2,
    "code": "KG",
    "name": "Kilogram",
    "symbol": "kg",
    "allow_decimal": True,
    "decimal_places": 3,
    "is_active": True,
    "product_count": 3,
    "created_at": "2025-06-01T08:00:00+05:30",
    "updated_at": "2025-06-01T08:00:00+05:30",
}
_UNIT_IN_USE = error_response(
    "Active products still use the unit.",
    (
        "UNIT_IN_USE",
        "2 active product(s) use this unit. Change or deactivate them first.",
        {"active_products": 2},
    ),
)

UNITS = extend_schema_view(
    list=extend_schema(
        tags=["units"],
        summary="Units",
        description=(
            "Units of sale. PCS (whole pieces) and KG (to the gram) are built in. "
            "5 per page (`?page=`, `?page_size=` up to 200)."
        ),
    ),
    retrieve=extend_schema(
        tags=["units"],
        summary="One unit",
        description="A unit with the number of products using it.",
        examples=[OpenApiExample("Kilogram", value=_UNIT, response_only=True)],
    ),
    create=extend_schema(
        tags=["units"],
        summary="Create a unit",
        description="Add a unit, e.g. BOX. The code is upper-cased and must be unique.",
        request=UnitCreateSerializer,
        responses={
            201: UnitSerializer,
            400: error_response(
                "Invalid or duplicate code.",
                (
                    "DUPLICATE_CODE",
                    "A unit with this code already exists.",
                    {"code": ['"BOX" is already used.']},
                ),
            ),
        },
        examples=[
            OpenApiExample(
                "Box",
                value={
                    "code": "BOX",
                    "name": "Box",
                    "symbol": "box",
                    "allow_decimal": False,
                    "decimal_places": 0,
                },
                request_only=True,
            )
        ],
    ),
    partial_update=extend_schema(
        tags=["units"],
        summary="Edit a unit",
        description=(
            "Change name, symbol or decimal rules. The code can't change, and the decimal "
            "rules are locked once any product uses the unit."
        ),
        request=UnitUpdateSerializer,
        responses={
            200: UnitSerializer,
            409: error_response(
                "Decimal rules locked.",
                (
                    "UNIT_RULES_LOCKED",
                    "The decimal rules can't change: products already use this unit.",
                    {"products": 3},
                ),
            ),
        },
    ),
    deactivate=extend_schema(
        tags=["units"],
        summary="Deactivate a unit",
        description="Hide a unit from new products. Refused while active products use it.",
        request=None,
        responses={200: UnitSerializer, 409: _UNIT_IN_USE},
    ),
    activate=extend_schema(
        tags=["units"],
        summary="Activate a unit",
        description="Make a deactivated unit available again.",
        request=None,
        responses={200: UnitSerializer},
    ),
)

# =============================================================================
# Categories
# =============================================================================
_CATEGORY = {
    "id": 1,
    "name": "Puffs",
    "sort_order": 10,
    "is_active": True,
    "product_count": 3,
    "active_product_count": 3,
    "created_at": "2025-06-01T08:00:00+05:30",
    "updated_at": "2025-06-01T08:00:00+05:30",
}
_DUPLICATE_CATEGORY = error_response(
    "Name already used.",
    (
        "DUPLICATE_NAME",
        "A category with this name already exists.",
        {"name": ['"Puffs" is already used.']},
    ),
)

CATEGORIES = extend_schema_view(
    list=extend_schema(
        tags=["categories"],
        summary="Categories",
        description=(
            "Categories in tab order (sort_order, then name), with product counts. "
            "10 per page (`?page=`, `?page_size=` up to 200)."
        ),
    ),
    retrieve=extend_schema(
        tags=["categories"],
        summary="One category",
        description="A category with its product counts.",
        examples=[OpenApiExample("Puffs", value=_CATEGORY, response_only=True)],
    ),
    create=extend_schema(
        tags=["categories"],
        summary="Create a category",
        description="Without `sort_order` the new category goes after the existing ones.",
        request=CategoryCreateSerializer,
        responses={201: CategorySerializer, 400: _DUPLICATE_CATEGORY},
        examples=[OpenApiExample("Puffs", value={"name": "Puffs"}, request_only=True)],
    ),
    partial_update=extend_schema(
        tags=["categories"],
        summary="Edit a category",
        description="Rename a category or change its sort order.",
        request=CategoryUpdateSerializer,
        responses={200: CategorySerializer, 400: _DUPLICATE_CATEGORY},
    ),
    deactivate=extend_schema(
        tags=["categories"],
        summary="Deactivate a category",
        description="Hide a category. Refused while it has active products.",
        request=None,
        responses={
            200: CategorySerializer,
            409: error_response(
                "Active products are in the category.",
                (
                    "CATEGORY_IN_USE",
                    "3 active product(s) are in this category. Move or deactivate them first.",
                    {"active_products": 3},
                ),
            ),
        },
    ),
    activate=extend_schema(
        tags=["categories"],
        summary="Activate a category",
        description="Show a deactivated category again.",
        request=None,
        responses={200: CategorySerializer},
    ),
    reorder=extend_schema(
        tags=["categories"],
        summary="Set the tab order",
        description=(
            "Send **every** category id exactly once, in the order the tabs should appear; "
            "they get sort orders 10, 20, 30 ..."
        ),
        request=CategoryReorderSerializer,
        responses={200: CategorySerializer(many=True)},
        examples=[OpenApiExample("Cakes first", value={"ids": [2, 1, 3]}, request_only=True)],
    ),
)

# =============================================================================
# Products
# =============================================================================
_PRODUCT = {
    "id": 4,
    "code": "P0004",
    "name": "Plum Cake 500 g",
    "category": 2,
    "category_name": "Cakes",
    "unit": 1,
    "unit_code": "PCS",
    "retail_price": "250.00",
    "wholesale_price": "220.00",
    "sold_retail": True,
    "sold_wholesale": True,
    "is_pack": True,
    "pack_of": 3,
    "pack_weight": "0.500",
    "is_active": True,
    "unit_detail": {
        "id": 1,
        "code": "PCS",
        "symbol": "pcs",
        "allow_decimal": False,
        "decimal_places": 0,
    },
    "pack_of_name": "Plum Cake",
    "packs": [],
    "is_manufactured": True,
    "track_stock": True,
    "description": "",
    "created_at": "2025-06-01T08:00:00+05:30",
    "updated_at": "2025-06-01T08:00:00+05:30",
}
_PRICE_ERRORS = error_response(
    "A rule about names, prices or packs was broken.",
    (
        "DUPLICATE_NAME",
        "A product with this name already exists.",
        {"name": ['"Egg Puff" is already used.']},
    ),
    (
        "PRICE_REQUIRED",
        "A price is missing.",
        {"wholesale_price": ["A product sold wholesale needs a wholesale price."]},
    ),
    (
        "INVALID_PACK",
        "The pack settings are not valid.",
        {"pack_of": ['"Egg Puff" isn\'t sold by weight; a pack must be made of a KG product.']},
    ),
    (
        "VALIDATION_ERROR",
        "Some fields are invalid.",
        {"category": ["This category is deactivated."]},
    ),
)

PRODUCTS = extend_schema_view(
    list=extend_schema(
        tags=["products"],
        summary="Products",
        description=(
            "All products with both prices. Filter with the parameters below; `search` looks in "
            "name and code; `ordering`: name, code, category__name, retail_price, "
            "wholesale_price, updated_at. 15 per page (`?page=`, `?page_size=` up to 200)."
        ),
        responses={200: ProductListSerializer(many=True)},
    ),
    retrieve=extend_schema(
        tags=["products"],
        summary="One product",
        description=(
            "A product in full. A weighed product lists its fixed-weight `packs`; a pack shows "
            "`pack_of` / `pack_of_name` and its `pack_weight` in kg."
        ),
        responses={200: ProductDetailSerializer},
        examples=[OpenApiExample("Plum Cake 500 g", value=_PRODUCT, response_only=True)],
    ),
    create=extend_schema(
        tags=["products"],
        summary="Create a product",
        description=(
            "The code (P0001 ...) is given automatically and the name must be unique. Prices "
            "are **per piece or per kg** (the unit): `retail_price` is required when sold at "
            "the counter, `wholesale_price` when sold wholesale. For a fixed-weight pack set "
            "`pack_of` (a KG product) and `pack_weight` in kg, with unit PCS. The reply has a "
            "`warnings` list (e.g. WHOLESALE_ABOVE_RETAIL)."
        ),
        request=ProductCreateSerializer,
        responses={201: ProductCreateSerializer, 400: _PRICE_ERRORS},
        examples=[
            OpenApiExample(
                "Egg Puff (per piece)",
                value={
                    "name": "Egg Puff",
                    "category": 1,
                    "unit": 1,
                    "retail_price": "15.00",
                    "wholesale_price": "12.00",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Tea Cake (weighed, per kg)",
                value={
                    "name": "Tea Cake",
                    "category": 2,
                    "unit": 2,
                    "retail_price": "360.00",
                    "wholesale_price": "320.00",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Plum Cake 500 g (fixed-weight pack)",
                value={
                    "name": "Plum Cake 500 g",
                    "category": 2,
                    "unit": 1,
                    "retail_price": "250.00",
                    "wholesale_price": "220.00",
                    "pack_of": 3,
                    "pack_weight": "0.500",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Created",
                value={**_PRODUCT, "warnings": []},
                response_only=True,
                status_codes=["201"],
            ),
        ],
    ),
    partial_update=extend_schema(
        tags=["products"],
        summary="Edit a product",
        description=(
            "Send only what changes. Price changes are recorded in the audit log "
            "(product.price_changed). The code can't change; use deactivate/activate for "
            "`is_active`. The reply has a `warnings` list."
        ),
        request=ProductUpdateSerializer,
        responses={200: ProductUpdateSerializer, 400: _PRICE_ERRORS},
        examples=[
            OpenApiExample(
                "New prices",
                value={"retail_price": "16.00", "wholesale_price": "13.00"},
                request_only=True,
            )
        ],
    ),
    deactivate=extend_schema(
        tags=["products"],
        summary="Deactivate a product",
        description=(
            "Take a product off the billing screens (it keeps its history). Deactivating a "
            "weighed product whose packs are still active gives the warning PACKS_STILL_ACTIVE."
        ),
        request=None,
        responses={200: ProductActivationReplySerializer},
    ),
    activate=extend_schema(
        tags=["products"],
        summary="Activate a product",
        description="Put a product back on sale. Its category and unit must be active.",
        request=None,
        responses={200: ProductActivationReplySerializer},
    ),
    screen=extend_schema(
        tags=["products"],
        summary="Billing-screen data",
        description=(
            "Everything a billing screen needs in one call (not paginated): active products "
            "sold on the `channel`, grouped by category in tab order, with **the price for that "
            "channel** (`retail` = walk-in counter, `wholesale` = wholesale customers) and the "
            "unit (the screen asks for a weight when `allow_decimal` is true). Fixed-weight packs "
            "follow their weighed product, lightest first."
        ),
        parameters=[
            OpenApiParameter(
                "channel",
                str,
                OpenApiParameter.QUERY,
                required=True,
                enum=["retail", "wholesale"],
                description="Which screen / which price.",
            )
        ],
        responses={200: ScreenSerializer},
        examples=[
            OpenApiExample(
                "Counter screen",
                value={
                    "channel": "retail",
                    "categories": [
                        {
                            "id": 1,
                            "name": "Puffs",
                            "products": [
                                {
                                    "id": 1,
                                    "code": "P0001",
                                    "name": "Egg Puff",
                                    "price": "15.00",
                                    "unit": {
                                        "id": 1,
                                        "code": "PCS",
                                        "symbol": "pcs",
                                        "allow_decimal": False,
                                        "decimal_places": 0,
                                    },
                                    "is_pack": False,
                                    "pack_of": None,
                                    "pack_weight": None,
                                }
                            ],
                        },
                        {
                            "id": 2,
                            "name": "Cakes",
                            "products": [
                                {
                                    "id": 3,
                                    "code": "P0003",
                                    "name": "Plum Cake",
                                    "price": "480.00",
                                    "unit": {
                                        "id": 2,
                                        "code": "KG",
                                        "symbol": "kg",
                                        "allow_decimal": True,
                                        "decimal_places": 3,
                                    },
                                    "is_pack": False,
                                    "pack_of": None,
                                    "pack_weight": None,
                                },
                                {
                                    "id": 4,
                                    "code": "P0004",
                                    "name": "Plum Cake 500 g",
                                    "price": "250.00",
                                    "unit": {
                                        "id": 1,
                                        "code": "PCS",
                                        "symbol": "pcs",
                                        "allow_decimal": False,
                                        "decimal_places": 0,
                                    },
                                    "is_pack": True,
                                    "pack_of": 3,
                                    "pack_weight": "0.500",
                                },
                            ],
                        },
                    ],
                },
                response_only=True,
            )
        ],
    ),
    bulk_price_update=extend_schema(
        tags=["products"],
        summary="Bulk price change",
        description=(
            "Raise or lower many prices at once: `target` retail / wholesale / both, `mode` "
            "percent or amount, rounded to `rounding` (0.01, 0.50, 1, 5, 10; half up). For all "
            "active products, one `category` or `product_ids`. **`dry_run` defaults to true**: "
            "check the old → new table, then send `dry_run: false` to apply. Applied changes "
            "are one audit entry (product.prices_bulk_changed)."
        ),
        request=BulkPriceUpdateSerializer,
        responses={
            200: BulkPriceResultSerializer,
            400: error_response(
                "A price would drop below ₹0.01.",
                (
                    "INVALID_PRICE_CHANGE",
                    "Some prices would drop below ₹0.01.",
                    {"products": ["Egg Puff (wholesale_price: 12.00 → 0.00)"]},
                ),
            ),
        },
        examples=[
            OpenApiExample(
                "Preview +5% on wholesale, rounded to ₹1",
                value={"target": "wholesale", "mode": "percent", "value": "5", "rounding": "1"},
                request_only=True,
            ),
            OpenApiExample(
                "Apply it",
                value={
                    "target": "wholesale",
                    "mode": "percent",
                    "value": "5",
                    "rounding": "1",
                    "dry_run": False,
                },
                request_only=True,
            ),
            OpenApiExample(
                "Preview result",
                value={
                    "dry_run": True,
                    "applied": False,
                    "count": 1,
                    "changes": [
                        {
                            "product_id": 1,
                            "code": "P0001",
                            "name": "Egg Puff",
                            "field": "wholesale_price",
                            "old": "12.00",
                            "new": "13.00",
                        }
                    ],
                },
                response_only=True,
            ),
        ],
    ),
    export=extend_schema(
        tags=["products"],
        summary="Export products (CSV)",
        description=(
            "Download products as CSV, with the same columns as the import and the same filters "
            "as the list. `?sold_wholesale=true&is_active=true` gives the wholesale rate card. "
            "Edit prices in Excel and import the file back to change them."
        ),
        responses=CSV_RESPONSE,
    ),
    import_template=extend_schema(
        tags=["products"],
        summary="Product import template (CSV)",
        description=(
            "A CSV with the import columns and example rows (Egg Puff per piece, Tea Cake and "
            "Plum Cake per kg, a Plum Cake 500 g pack). Replace the examples with your products."
        ),
        responses=CSV_RESPONSE,
    ),
    import_csv=extend_schema(
        tags=["products"],
        summary="Import products (CSV)",
        description=IMPORT_DESCRIPTION
        + " Packs may refer to a weighed product anywhere in the same file; a category that "
        "doesn't exist yet is created.",
        request={"multipart/form-data": CsvImportSerializer},
        responses={200: ImportReportSerializer, 400: IMPORT_ERRORS},
    ),
)
