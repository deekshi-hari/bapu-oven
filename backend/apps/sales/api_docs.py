"""
Swagger/OpenAPI documentation for the billing endpoints (kept out of views.py).
Common errors (400 validation, 401, 403, 404, 429) are added by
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

from apps.core.openapi import error_response

from .serializers import (
    BulkMarkPaidSerializer,
    CancelInvoiceSerializer,
    CartBriefSerializer,
    CartCreateSerializer,
    CartItemAddSerializer,
    CartItemUpdateSerializer,
    CartSerializer,
    CartUpdateSerializer,
    CheckoutSerializer,
    CreditNoteDetailSerializer,
    CreditNoteListSerializer,
    CustomerAccountSerializer,
    CustomerOutstandingSerializer,
    DocumentRegisterSerializer,
    InvoiceDetailSerializer,
    InvoiceListSerializer,
    MarkPaidSerializer,
    OutstandingSummarySerializer,
    PurchaseHistorySerializer,
    SequenceSerializer,
    UndoPaidSerializer,
)

# --- shared examples -------------------------------------------------------------
_UNIT_PCS = {"code": "PCS", "symbol": "pcs", "allow_decimal": False, "decimal_places": 0}
_UNIT_KG = {"code": "KG", "symbol": "kg", "allow_decimal": True, "decimal_places": 3}
_CART = {
    "id": "6f1c2a8e-3b1d-4f0a-9d1e-2b7c5e8a9f01",
    "status": "OPEN",
    "channel": "RETAIL",
    "customer": {
        "id": 1,
        "code": "C0000",
        "name": "Walk-in Customer",
        "phone": "",
        "is_walk_in": True,
    },
    "label": "",
    "note": "",
    "bill_discount_type": "NONE",
    "bill_discount_value": "0.00",
    "items": [
        {
            "id": 11,
            "product": 1,
            "product_code": "P0001",
            "product_name": "Egg Puff",
            "unit": _UNIT_PCS,
            "quantity": "2.000",
            "unit_price": "15.00",
            "gross_amount": "30.00",
            "discount_type": "NONE",
            "discount_value": "0.00",
            "discount_amount": "0.00",
            "bill_discount_share": "0.00",
            "net_amount": "30.00",
            "position": 1,
            "available": True,
            "problem": None,
            "problem_message": "",
        },
        {
            "id": 12,
            "product": 2,
            "product_code": "P0002",
            "product_name": "Tea Cake",
            "unit": _UNIT_KG,
            "quantity": "0.347",
            "unit_price": "360.00",
            "gross_amount": "124.92",
            "discount_type": "NONE",
            "discount_value": "0.00",
            "discount_amount": "0.00",
            "bill_discount_share": "0.00",
            "net_amount": "124.92",
            "position": 2,
            "available": True,
            "problem": None,
            "problem_message": "",
        },
    ],
    "totals": {
        "subtotal_gross": "154.92",
        "line_discount_total": "0.00",
        "subtotal": "154.92",
        "bill_discount_amount": "0.00",
        "discount_total": "0.00",
        "grand_total": "154.92",
        "discount_pct": "0.00",
        "discount_limit_pct": "2.00",
        "above_discount_limit": False,
        "bill_discount_capped": False,
    },
    "unavailable_items": [],
    "credit_warnings": [],
    "invoice": None,
    "created_by": "ravi",
    "created_at": "2026-11-22T10:15:00+05:30",
    "updated_at": "2026-11-22T10:16:30+05:30",
}
_INVOICE = {
    "id": 1,
    "number": "CB260000001",
    "invoice_date": "2026-11-22",
    "channel": "RETAIL",
    "customer": 1,
    "customer_code": "C0000",
    "customer_name": "Walk-in Customer",
    "discount_total": "0.00",
    "grand_total": "154.92",
    "payment_status": "PAID",
    "payment_mode": "CASH",
    "paid_on": "2026-11-22",
    "due_date": None,
    "is_overdue": False,
    "status": "FINALIZED",
    "finalized_by": "ravi",
    "created_at": "2026-11-22T10:17:02+05:30",
    "series": "COUNTER_BILL",
    "customer_phone": "",
    "customer_address": "",
    "subtotal_gross": "154.92",
    "line_discount_total": "0.00",
    "bill_discount_type": "NONE",
    "bill_discount_value": "0.00",
    "bill_discount_amount": "0.00",
    "discount_pct": "0.00",
    "amount_tendered": "200.00",
    "change_returned": "45.08",
    "payment_updated_by": "ravi",
    "payment_updated_at": "2026-11-22T10:17:02+05:30",
    "acknowledged_warnings": [],
    "note": "",
    "lines": [
        {
            "line_no": 1,
            "product": 1,
            "product_code": "P0001",
            "product_name": "Egg Puff",
            "unit_code": "PCS",
            "unit_symbol": "pcs",
            "pack_of": None,
            "pack_weight": None,
            "quantity": "2.000",
            "unit_price": "15.00",
            "gross_amount": "30.00",
            "discount_type": "NONE",
            "discount_value": "0.00",
            "discount_amount": "0.00",
            "bill_discount_share": "0.00",
            "net_amount": "30.00",
        },
        {
            "line_no": 2,
            "product": 2,
            "product_code": "P0002",
            "product_name": "Tea Cake",
            "unit_code": "KG",
            "unit_symbol": "kg",
            "pack_of": None,
            "pack_weight": None,
            "quantity": "0.347",
            "unit_price": "360.00",
            "gross_amount": "124.92",
            "discount_type": "NONE",
            "discount_value": "0.00",
            "discount_amount": "0.00",
            "bill_discount_share": "0.00",
            "net_amount": "124.92",
        },
    ],
    "credit_note": None,
}
_CREDIT_NOTE = {
    "id": 1,
    "number": "CN260000001",
    "note_date": "2026-11-22",
    "invoice": 1,
    "invoice_number": "CB260000001",
    "customer": 1,
    "customer_name": "Walk-in Customer",
    "amount": "154.92",
    "invoice_was": "PAID",
    "refund_mode": "CASH",
    "refund_amount": "154.92",
    "reason": "Wrong items billed",
    "created_by": "owner",
    "created_at": "2026-11-22T11:02:00+05:30",
    "customer_code": "C0000",
    "customer_phone": "",
    "customer_address": "",
    "lines": [],
}
_CART_CLOSED = (
    "CART_CLOSED",
    "This cart is closed (checked out or discarded).",
    {"status": "DISCARDED"},
)
_SELL_ERRORS = error_response(
    "The product can't be sold to this customer, or the cart is closed.",
    ("NOT_SOLD_WHOLESALE", '"Cream Roll" isn\'t sold to wholesale customers.'),
    ("PRODUCT_INACTIVE", '"Egg Puff" is deactivated.'),
    _CART_CLOSED,
)
_DISCOUNT_403 = error_response(
    "The total discount would be above 2 % (Owner/Manager can give more).",
    (
        "DISCOUNT_ABOVE_LIMIT",
        "The discount is 3.00 %. You can give at most 2 %; ask the Owner or a Manager.",
        {"discount_pct": "3.00", "limit_pct": "2", "required": "sales.discount_above_limit"},
    ),
    (
        "PERMISSION_DENIED",
        "You don't have permission to do this.",
        {"required": "sales.wholesale_invoice"},
    ),
)
_INPUT_400 = error_response(
    "Wrong quantity for the unit, or a discount too large.",
    (
        "INVALID_QUANTITY",
        "Pieces must be a whole number.",
        {"quantity": ["Pieces must be a whole number."]},
    ),
    (
        "DISCOUNT_TOO_LARGE",
        "The discount is more than the line amount (₹30.00).",
        {"discount_value": ["At most ₹30.00."]},
    ),
)
_ITEM_PARAM = OpenApiParameter("item_id", int, OpenApiParameter.PATH, description="Cart line id.")

# =============================================================================
# Carts
# =============================================================================
CARTS = extend_schema_view(
    list=extend_schema(
        tags=["carts"],
        summary="Open and held carts",
        description=(
            "Carts of the kinds of customer you may bill, newest first. Without `status` "
            "only OPEN and HELD carts are listed (e.g. held bills to pick up at any counter)."
        ),
        responses={200: CartBriefSerializer(many=True)},
    ),
    create=extend_schema(
        tags=["carts"],
        summary="Start a cart",
        description=(
            "Start a bill. Leave out `customer` for the walk-in customer (retail prices, "
            "needs sales.counter_bill); give a wholesale customer's id for wholesale prices "
            "(needs sales.wholesale_invoice)."
        ),
        request=CartCreateSerializer,
        responses={
            201: CartSerializer,
            409: error_response(
                "Customer deactivated.", ("CUSTOMER_INACTIVE", "Hotel Sagar is deactivated.")
            ),
        },
        examples=[
            OpenApiExample("Walk-in", value={}, request_only=True),
            OpenApiExample("Wholesale customer", value={"customer": 5}, request_only=True),
        ],
    ),
    retrieve=extend_schema(
        tags=["carts"],
        summary="One cart with live totals",
        description=(
            "Items with the **current** price, line and bill discounts, totals (2 decimals, "
            "never rounded), discount % against the 2 % limit, items that can't be billed any "
            "more, and for wholesale customers the credit warnings a credit checkout would show."
        ),
        responses={200: CartSerializer},
        examples=[OpenApiExample("Walk-in cart", value=_CART, response_only=True)],
    ),
    partial_update=extend_schema(
        tags=["carts"],
        summary="Change customer, discount, hold",
        description=(
            "Send only what changes: `customer` (re-prices the cart; null = walk-in), "
            "`bill_discount_type`/`bill_discount_value`, `label`, `note`, or `status` HELD "
            "(hold the bill) / OPEN (resume)."
        ),
        request=CartUpdateSerializer,
        responses={
            200: CartSerializer,
            400: _INPUT_400,
            403: _DISCOUNT_403,
            409: error_response(
                "Items not sold to the new customer, customer deactivated, or cart closed.",
                (
                    "CART_HAS_UNAVAILABLE_ITEMS",
                    "Some items can't be sold to this customer.",
                    {
                        "items": [
                            {
                                "item_id": 11,
                                "product_id": 7,
                                "product_name": "Cream Roll",
                                "code": "NOT_SOLD_WHOLESALE",
                                "message": "...",
                            }
                        ]
                    },
                ),
                ("CUSTOMER_INACTIVE", "Hotel Sagar is deactivated."),
                _CART_CLOSED,
            ),
        },
        examples=[
            OpenApiExample(
                "2 % bill discount",
                value={"bill_discount_type": "PERCENT", "bill_discount_value": "2"},
                request_only=True,
            ),
            OpenApiExample(
                "Hold the bill", value={"status": "HELD", "label": "Blue shirt"}, request_only=True
            ),
            OpenApiExample(
                "Switch to a wholesale customer", value={"customer": 5}, request_only=True
            ),
        ],
    ),
    add_item=extend_schema(
        tags=["carts"],
        summary="Add a product",
        description=(
            "Add a product, or add to its quantity if it's already in the cart. Quantity: whole "
            "pieces for PCS, up to 3 decimals for KG (e.g. 0.347). An optional line discount "
            "(% or ₹) counts towards the 2 % limit. Replies with the whole cart."
        ),
        request=CartItemAddSerializer,
        responses={201: CartSerializer, 400: _INPUT_400, 403: _DISCOUNT_403, 409: _SELL_ERRORS},
        examples=[
            OpenApiExample("2 Egg Puffs", value={"product": 1, "quantity": "2"}, request_only=True),
            OpenApiExample(
                "Weighed tea cake", value={"product": 2, "quantity": "0.347"}, request_only=True
            ),
        ],
    ),
    update_item=extend_schema(
        methods=["PATCH"],
        tags=["carts"],
        summary="Change a line",
        description="Change a line's quantity and/or line discount. Replies with the whole cart.",
        parameters=[_ITEM_PARAM],
        request=CartItemUpdateSerializer,
        responses={
            200: CartSerializer,
            400: _INPUT_400,
            403: _DISCOUNT_403,
            409: error_response("Cart closed.", _CART_CLOSED),
        },
        examples=[OpenApiExample("3 pieces", value={"quantity": "3"}, request_only=True)],
    ),
    clear=extend_schema(
        tags=["carts"],
        summary="Remove every line",
        description="Empty the cart (customer, label and bill discount stay).",
        request=None,
        responses={200: CartSerializer, 409: error_response("Cart closed.", _CART_CLOSED)},
    ),
    discard=extend_schema(
        tags=["carts"],
        summary="Throw the cart away",
        description="Discard the cart; no bill number is used. Not for checked-out carts.",
        request=None,
        responses={200: CartSerializer, 409: error_response("Cart closed.", _CART_CLOSED)},
    ),
    checkout=extend_schema(
        tags=["carts"],
        summary="Checkout: make the bill",
        description=(
            "Finalize the cart into a bill with the next gap-free number: **CB** + year + 7 digits "
            "for walk-in (e.g. CB260000001), **WS** for wholesale. Prices are fixed now; the bill "
            "can never be changed afterwards.\n\n"
            "* Walk-in: `payment_status` PAID with `payment_mode` CASH or UPI (the full amount); "
            "`amount_tendered` (cash) must cover the total and the change is worked out.\n"
            "* Wholesale: PAID (as above) or CREDIT (due the next day). For CREDIT, if the "
            "customer "
            "is on hold, overdue, over the limit or a cash customer, the reply is **409 "
            "CREDIT_WARNINGS_NOT_ACKNOWLEDGED** listing the warnings: show them; if the cashier "
            "goes ahead, send the same request again with their codes in `acknowledged_warnings`. "
            "Credit never refuses a bill.\n\n"
            "201 with the new bill; checking out an already checked-out cart returns its bill "
            "again (200), so retrying after a network error is safe."
        ),
        request=CheckoutSerializer,
        responses={
            201: InvoiceDetailSerializer,
            200: OpenApiResponse(
                InvoiceDetailSerializer, description="Already checked out: the same bill."
            ),
            400: error_response(
                "Empty cart, payment problem or discount too large.",
                ("CART_EMPTY", "Add at least one item before checking out."),
                (
                    "PAYMENT_MODE_REQUIRED",
                    "Choose how the bill is paid: CASH or UPI (the full amount).",
                    {"payment_mode": ["Use CASH or UPI."]},
                ),
                (
                    "NOT_ENOUGH_TENDERED",
                    "₹100.00 doesn't cover the bill of ₹154.92 (no part payments).",
                    {"amount_tendered": ["At least ₹154.92."]},
                ),
                ("DISCOUNT_TOO_LARGE", "A ₹ discount is now larger than what it applies to."),
            ),
            403: _DISCOUNT_403,
            409: error_response(
                "Warnings to acknowledge, walk-in credit, unavailable items or closed cart.",
                (
                    "CREDIT_WARNINGS_NOT_ACKNOWLEDGED",
                    "Show the credit warnings to the cashier and let them decide.",
                    {
                        "warnings": [
                            {
                                "code": "CREDIT_OVERDUE",
                                "requires_acknowledgement": True,
                                "message": "Hotel Sagar has ₹960.00 unpaid past its due date "
                                "(1 bill(s), oldest 2026-11-20).",
                                "details": {
                                    "overdue": "960.00",
                                    "overdue_bills": 1,
                                    "oldest_overdue_date": "2026-11-20",
                                },
                            }
                        ],
                        "missing": ["CREDIT_OVERDUE"],
                    },
                ),
                ("WALK_IN_MUST_PAY", "Walk-in bills are paid in full by cash or UPI."),
                (
                    "CART_HAS_UNAVAILABLE_ITEMS",
                    "Some items can't be billed any more. Remove or change them.",
                ),
                ("CUSTOMER_INACTIVE", "Hotel Sagar is deactivated."),
                _CART_CLOSED,
            ),
        },
        examples=[
            OpenApiExample(
                "Walk-in, cash",
                value={
                    "payment_status": "PAID",
                    "payment_mode": "CASH",
                    "amount_tendered": "200.00",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Walk-in, UPI",
                value={"payment_status": "PAID", "payment_mode": "UPI"},
                request_only=True,
            ),
            OpenApiExample(
                "Wholesale on credit", value={"payment_status": "CREDIT"}, request_only=True
            ),
            OpenApiExample(
                "Credit, warning accepted",
                value={"payment_status": "CREDIT", "acknowledged_warnings": ["CREDIT_OVERDUE"]},
                request_only=True,
            ),
            OpenApiExample("Bill", value=_INVOICE, response_only=True, status_codes=["201"]),
        ],
    ),
)

# =============================================================================
# Bills
# =============================================================================
_INVOICE_CANCELLED = ("INVOICE_CANCELLED", "CB260000001 is cancelled.", {"number": "CB260000001"})

INVOICES = extend_schema_view(
    list=extend_schema(
        tags=["invoices"],
        summary="Bills",
        description=(
            "Finalized bills, newest first. Owner and Manager see all; others see today's bills, "
            "every unpaid (credit) bill and bills whose payment changed today. `search` looks in "
            "the number and customer; `ordering`: invoice_date, number, grand_total, created_at."
        ),
        responses={200: InvoiceListSerializer(many=True)},
    ),
    retrieve=extend_schema(
        tags=["invoices"],
        summary="One bill",
        description="A bill with its lines, payment details and (if cancelled) its credit note.",
        responses={200: InvoiceDetailSerializer},
        examples=[OpenApiExample("Counter bill", value=_INVOICE, response_only=True)],
    ),
    mark_paid=extend_schema(
        tags=["invoices"],
        summary="Mark a bill paid",
        description=(
            "The customer paid the **whole** bill by CASH or UPI (no part payments). `paid_on` "
            "defaults to today (not before the bill date, not in the future). The customer's "
            "outstanding goes down. Owner, Manager and Cashier."
        ),
        request=MarkPaidSerializer,
        responses={
            200: InvoiceDetailSerializer,
            400: error_response(
                "Bad paid date or payment mode.",
                (
                    "INVALID_PAID_DATE",
                    "The paid date must be between the bill date and today.",
                    {"paid_on": ["Between 2026-11-20 and 2026-11-22."]},
                ),
            ),
            409: error_response(
                "Already paid or cancelled.",
                ("ALREADY_PAID", "WS260000007 is already paid.", {"number": "WS260000007"}),
                _INVOICE_CANCELLED,
            ),
        },
        examples=[OpenApiExample("Paid by UPI", value={"payment_mode": "UPI"}, request_only=True)],
    ),
    mark_paid_bulk=extend_schema(
        operation_id="sales_invoices_mark_paid_bulk",
        tags=["invoices"],
        summary="Mark several bills paid",
        description=(
            "A customer settles several unpaid bills at once: all must belong to the same "
            "customer; all or nothing. Replies with the bills."
        ),
        request=BulkMarkPaidSerializer,
        responses={
            200: InvoiceListSerializer(many=True),
            400: error_response(
                "Bills of different customers, or unknown ids.",
                (
                    "MIXED_CUSTOMERS",
                    "All the bills must belong to the same customer.",
                    {"invoice_ids": ["Bills of different customers."]},
                ),
            ),
            409: error_response(
                "A bill is already paid or cancelled.",
                ("ALREADY_PAID", "WS260000007 is already paid.", {"number": "WS260000007"}),
            ),
        },
        examples=[
            OpenApiExample(
                "Three bills by cash",
                value={"invoice_ids": [7, 9, 12], "payment_mode": "CASH"},
                request_only=True,
            )
        ],
    ),
    undo_paid=extend_schema(
        tags=["invoices"],
        summary="Undo 'paid' (back to credit)",
        description=(
            "A correction: a wholesale bill marked paid by mistake goes back to credit. A reason "
            "is required and kept in the audit log. Owner, Manager and Cashier."
        ),
        request=UndoPaidSerializer,
        responses={
            200: InvoiceDetailSerializer,
            409: error_response(
                "Not paid, cancelled, or a walk-in bill.",
                ("NOT_PAID", "WS260000007 isn't marked paid.", {"number": "WS260000007"}),
                ("WALK_IN_MUST_PAY", "Walk-in bills are always paid."),
                _INVOICE_CANCELLED,
            ),
        },
        examples=[
            OpenApiExample(
                "Marked by mistake", value={"reason": "Marked paid by mistake"}, request_only=True
            )
        ],
    ),
    cancel=extend_schema(
        tags=["invoices"],
        summary="Cancel with a credit note",
        description=(
            "Cancel the **whole** bill (no partial returns): a credit note CN + year + 7 digits is "
            "made. Paid bill: the full amount is given back, `refund_mode` CASH or UPI (default: "
            "how it was paid). Credit bill: nothing is given back and the amount stops being "
            "owed. The bill keeps its number. Owner and Manager."
        ),
        request=CancelInvoiceSerializer,
        responses={
            201: CreditNoteDetailSerializer,
            400: error_response(
                "Refund mode missing or not applicable.",
                (
                    "REFUND_MODE_REQUIRED",
                    "Say how the full amount was given back: CASH or UPI.",
                    {"refund_mode": ["Use CASH or UPI."]},
                ),
            ),
            409: error_response("Already cancelled.", _INVOICE_CANCELLED),
        },
        examples=[
            OpenApiExample(
                "Wrong bill, refunded in cash",
                value={"reason": "Wrong items billed", "refund_mode": "CASH"},
                request_only=True,
            ),
            OpenApiExample(
                "Credit note", value=_CREDIT_NOTE, response_only=True, status_codes=["201"]
            ),
        ],
    ),
)

# =============================================================================
# Credit notes, outstanding, sequences
# =============================================================================
CREDIT_NOTES = extend_schema_view(
    list=extend_schema(
        tags=["credit notes"],
        summary="Credit notes",
        description="Cancellations, newest first. Owner and Manager see all; others see today's.",
        responses={200: CreditNoteListSerializer(many=True)},
    ),
    retrieve=extend_schema(
        tags=["credit notes"],
        summary="One credit note",
        description="A credit note with its lines and the cancelled bill.",
        responses={200: CreditNoteDetailSerializer},
        examples=[OpenApiExample("Refunded", value=_CREDIT_NOTE, response_only=True)],
    ),
)

OUTSTANDING = extend_schema_view(
    list=extend_schema(
        tags=["outstanding"],
        summary="Who owes money",
        description=(
            "Every customer with unpaid (credit) bills, biggest first: outstanding, overdue "
            "(unpaid past the due date, i.e. the day after the bill), number of bills and the "
            "oldest due date; totals at the top."
        ),
        responses={200: OutstandingSummarySerializer},
    ),
    retrieve=extend_schema(
        tags=["outstanding"],
        summary="One customer's unpaid bills",
        description="One customer's unpaid bills, oldest first, with totals (to mark them paid).",
        parameters=[OpenApiParameter("id", int, OpenApiParameter.PATH, description="Customer id.")],
        responses={200: CustomerOutstandingSerializer},
    ),
)

SEQUENCES = extend_schema_view(
    list=extend_schema(
        tags=["numbering"],
        summary="Bill numbers",
        description=(
            "For counter bills (CB), wholesale bills (WS) and credit notes (CN): the current "
            "financial year, how many numbers are used, the last and the next number. Numbers "
            "restart at 0000001 every financial year (April)."
        ),
        responses={200: SequenceSerializer(many=True)},
    ),
    documents=extend_schema(
        tags=["numbering"],
        summary="Numbers used (bills and credit notes)",
        description=(
            "Every number used, counter bills (CB), wholesale bills (WS) and credit notes "
            "(CN) in one list, filtered by series and dates: number, date and time, customer, "
            "amount, whether the bill was cancelled, and the linked document (a cancelled "
            "bill's credit note, or a credit note's bill). `summary` covers the whole filter "
            "(not just the page): per series, how many numbers were used and the first and "
            "last of them. Read only. Needs `sales.view_history` (Owner, Manager)."
        ),
        parameters=[
            OpenApiParameter(
                "series",
                str,
                enum=["COUNTER_BILL", "WHOLESALE_BILL", "CREDIT_NOTE"],
                description="Only one series. Leave out for all three.",
            ),
            OpenApiParameter(
                "date_from", OpenApiTypes.DATE, description="Bill / credit-note date on or after."
            ),
            OpenApiParameter(
                "date_to", OpenApiTypes.DATE, description="Bill / credit-note date on or before."
            ),
            OpenApiParameter("search", str, description="Part of the number or customer name."),
            OpenApiParameter(
                "ordering",
                str,
                enum=["-created_at", "created_at", "number", "-number"],
                description="Newest first (default), oldest first, or by number "
                "(series, financial year, number).",
            ),
            OpenApiParameter("page", int, description="Page number."),
            OpenApiParameter(
                "page_size", int, description="Rows per page: 50 by default, max 200."
            ),
        ],
        responses={200: DocumentRegisterSerializer},
        examples=[
            OpenApiExample(
                "Wholesale bills, one day",
                response_only=True,
                value={
                    "count": 1,
                    "next": None,
                    "previous": None,
                    "period": {"date_from": "2026-11-22", "date_to": "2026-11-22"},
                    "summary": [
                        {
                            "series": "WHOLESALE_BILL",
                            "prefix": "WS",
                            "documents": 1,
                            "first_number": "WS260000007",
                            "last_number": "WS260000007",
                        }
                    ],
                    "results": [
                        {
                            "series": "WHOLESALE_BILL",
                            "number": "WS260000007",
                            "date": "2026-11-22",
                            "created_at": "2026-11-22T09:40:12+05:30",
                            "customer_name": "Hotel Sagar",
                            "amount": "1080.00",
                            "cancelled": False,
                            "invoice": 42,
                            "credit_note": None,
                            "related_number": None,
                        }
                    ],
                },
            )
        ],
    ),
)

# =============================================================================
# Customer account and purchase history (CUSTOMER ACCOUNT A.7)
# =============================================================================
_HISTORY_ID = OpenApiParameter(
    "id", int, OpenApiParameter.PATH, description="Wholesale customer id (walk-in → 409)."
)
_DATE_FROM = OpenApiParameter(
    "date_from",
    OpenApiTypes.DATE,
    description="First bill date to include (YYYY-MM-DD). Leave out: no limit.",
)
_DATE_TO = OpenApiParameter(
    "date_to",
    OpenApiTypes.DATE,
    description="Last bill date to include (YYYY-MM-DD). Leave out: no limit.",
)
_HISTORY_ERRORS = {
    400: error_response(
        "Unreadable date, or date_from after date_to.",
        (
            "INVALID_DATE_RANGE",
            "date_from is after date_to.",
            {"date_from": ["Must be on or before 2026-04-30."]},
        ),
    ),
    409: error_response(
        "The walk-in customer has no account.",
        (
            "WALK_IN_CUSTOMER",
            "The walk-in customer is anonymous, so it has no account or purchase history.",
        ),
    ),
}
_PERIOD = {
    "date_from": "2026-04-01",
    "date_to": "2026-04-30",
    "first_purchase": "2026-04-01",
    "last_purchase": "2026-04-29",
}
_TOTALS = {
    "bills": 29,
    "amount": "18420.50",
    "paid_amount": "17340.50",
    "unpaid_amount": "1080.00",
    "cancelled_bills": 1,
}
_EGG_PUFF = {
    "product_id": 1,
    "code": "P0001",
    "name": "Egg Puff",
    "unit": {"code": "PCS", "symbol": "pcs"},
}
_TEA_CAKE = {
    "product_id": 2,
    "code": "P0002",
    "name": "Tea Cake",
    "unit": {"code": "KG", "symbol": "kg"},
}
_ACCOUNT = {
    "customer": {
        "id": 1,
        "code": "C0001",
        "name": "Hotel Sagar",
        "contact_person": "Ramesh",
        "phone": "9845012345",
        "alt_phone": "",
        "address": "12 MG Road, Bengaluru",
        "latitude": "12.975526",
        "longitude": "77.606934",
        "map_url": "https://www.google.com/maps/search/?api=1&query=12.975526,77.606934",
        "is_active": True,
        "credit_limit": "5000.00",
        "credit_hold": False,
    },
    "outstanding": {
        "as_of": "2026-04-30",
        "outstanding": "1080.00",
        "overdue": "120.00",
        "unpaid_bills": 2,
        "overdue_bills": 1,
        "oldest_due_date": "2026-04-29",
        "credit_status": "OVERDUE",
    },
    "period": _PERIOD,
    "totals": _TOTALS,
    "items": [
        {
            **_TEA_CAKE,
            "quantity": "18.500",
            "bills": 12,
            "amount": "5920.00",
            "average_price": "320.00",
            "first_bought": "2026-04-02",
            "last_bought": "2026-04-29",
        },
        {
            **_EGG_PUFF,
            "quantity": "250.000",
            "bills": 25,
            "amount": "3000.00",
            "average_price": "12.00",
            "first_bought": "2026-04-01",
            "last_bought": "2026-04-29",
        },
    ],
}
_PURCHASES = {
    "count": 26,
    "next": "http://shop-pc:8000/api/v1/customers/1/purchases/?date_from=2026-04-01"
    "&date_to=2026-04-30&page=2&page_size=1",
    "previous": None,
    "period": _PERIOD,
    "totals": _TOTALS,
    "results": [
        {
            "date": "2026-04-29",
            "bills_count": 1,
            "amount": "120.00",
            "paid_amount": "0.00",
            "unpaid_amount": "120.00",
            "cancelled_bills": 1,
            "bills": [
                {
                    "id": 41,
                    "number": "WS260000040",
                    "time": "07:42:10",
                    "grand_total": "360.00",
                    "payment_status": "CREDIT",
                    "payment_mode": None,
                    "status": "CANCELLED",
                    "credit_note": "CN260000002",
                },
                {
                    "id": 42,
                    "number": "WS260000041",
                    "time": "07:45:31",
                    "grand_total": "120.00",
                    "payment_status": "CREDIT",
                    "payment_mode": None,
                    "status": "FINALIZED",
                    "credit_note": None,
                },
            ],
            "items": [{**_EGG_PUFF, "quantity": "10.000", "amount": "120.00"}],
        }
    ],
}
_WHO = (
    " Needs `customers.view` and `sales.view_history` (Owner and Manager by default; "
    "cashiers get 403)."
)
_RULES = (
    " Purchases are the customer's **finalized** bills by bill date; cancelled bills are left "
    "out of quantities and amounts. Quantities are per product in its own unit (pcs or kg); "
    "fixed-weight packs are their own rows, never added into kg. Amounts are net of line and "
    "bill discounts (what the customer really paid), 2 decimals, never rounded."
)

CUSTOMER_HISTORY = extend_schema_view(
    account=extend_schema(
        tags=["customer account"],
        summary="Customer account: money owed, totals and items bought",
        description=(
            "One wholesale customer: details with the map location, what they owe **now** "
            "(outstanding and overdue are never limited by the dates), totals for the period "
            "and every product bought in the period with the total quantity, bills, amount, "
            "average price and first/last date. Leave out both dates for everything till now."
            + _RULES
            + _WHO
        ),
        parameters=[
            _HISTORY_ID,
            _DATE_FROM,
            _DATE_TO,
            OpenApiParameter(
                "ordering",
                str,
                enum=["-amount", "-quantity", "name", "-last_bought"],
                description="Order of the items: biggest amount first (default), biggest "
                "quantity, name, or most recently bought.",
            ),
        ],
        responses={200: CustomerAccountSerializer, **_HISTORY_ERRORS},
        examples=[OpenApiExample("Hotel Sagar, April", value=_ACCOUNT, response_only=True)],
    ),
    purchases=extend_schema(
        tags=["customer account"],
        summary="Customer purchases day by day",
        description=(
            "What the customer bought on each day, newest day first; only days with bills. "
            "Each day has its bills (cancelled ones shown, marked CANCELLED with the credit "
            "note number) and its items, with day totals that leave cancelled bills out. "
            "Pages are pages of **days** (default 31, at most 366); `period` and `totals` "
            "cover the whole filtered period on every page. Use `date` for one day." + _RULES + _WHO
        ),
        parameters=[
            _HISTORY_ID,
            _DATE_FROM,
            _DATE_TO,
            OpenApiParameter(
                "date",
                OpenApiTypes.DATE,
                description="One day only (YYYY-MM-DD); not with date_from/date_to.",
            ),
            OpenApiParameter("page", int, description="Page number (1 = the newest days)."),
            OpenApiParameter(
                "page_size", int, description="Days per page: 31 by default, max 366."
            ),
        ],
        responses={200: PurchaseHistorySerializer, **_HISTORY_ERRORS},
        examples=[OpenApiExample("One day", value=_PURCHASES, response_only=True)],
    ),
)

# DELETE carts/{id}/items/{item_id}/ is a second method on the same URL as
# update_item, so its docs are applied directly to that method in views.py.
REMOVE_ITEM = extend_schema(
    methods=["DELETE"],
    tags=["carts"],
    summary="Remove a line",
    description="Remove one line from the cart. Replies with the whole cart.",
    parameters=[_ITEM_PARAM],
    request=None,
    responses={200: CartSerializer, 409: error_response("Cart closed.", _CART_CLOSED)},
)
