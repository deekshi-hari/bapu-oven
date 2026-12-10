"""Swagger/OpenAPI documentation for the report endpoints (common errors come
from apps/core/openapi.py)."""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
)

from apps.core.openapi import error_response

from .serializers import SalesByDaySerializer, TodaySummarySerializer

_TODAY = {
    "date": "2026-11-22",
    "sales_total": "17920.50",
    "bills": 138,
    "counter": {"total": "9850.50", "bills": 129},
    "wholesale": {"total": "8070.00", "bills": 9},
    "paid": {"cash": "9754.50", "upi": "5276.00"},
    "credit_given": {"total": "2890.00", "bills": 5},
    "received": {"cash": "10834.50", "upi": "5776.00", "total": "16610.50"},
    "collected": {"cash": "1080.00", "upi": "500.00", "total": "1580.00", "bills": 4},
    "refunds": {"cash": "154.92", "upi": "0.00", "total": "154.92", "cancelled_bills": 1},
    "drawer": {"cash": "10679.58", "upi": "5776.00"},
    "by_hour": [
        {"hour": 7, "total": "1240.00", "bills": 11},
        {"hour": 8, "total": "2385.50", "bills": 19},
    ],
}

REPORTS = extend_schema_view(
    today=extend_schema(
        tags=["reports"],
        summary="Today's figures (dashboard)",
        description=(
            "Today's sales (finalized bills; cancelled ones left out), split counter / wholesale "
            "and cash / UPI / still on credit; the money **received** today (bills marked paid "
            "today, including earlier credit bills = `collected`); refunds from today's credit "
            "notes; `drawer` = received − refunds per mode (what should be in the cash drawer "
            "and the UPI account); and sales per hour. Shop time. Needs `reports.today` "
            "(Owner, Manager, Cashier)."
        ),
        responses={200: TodaySummarySerializer},
        examples=[OpenApiExample("A busy day", value=_TODAY, response_only=True)],
    ),
    sales_by_day=extend_schema(
        tags=["reports"],
        summary="Sales per day",
        description=(
            "Finalized bills per bill date, every day in the range (days without sales show "
            "0.00), with the range's total. Default: the last 7 days up to today. At most 366 "
            "days. Needs `reports.sales` (Owner, Manager)."
        ),
        parameters=[
            OpenApiParameter("date_from", OpenApiTypes.DATE, description="First day (YYYY-MM-DD)."),
            OpenApiParameter("date_to", OpenApiTypes.DATE, description="Last day; default today."),
        ],
        responses={
            200: SalesByDaySerializer,
            400: error_response(
                "Unreadable dates, date_from after date_to, or more than 366 days.",
                (
                    "INVALID_DATE_RANGE",
                    "Choose at most 366 days.",
                    {"date_from": ["The range is 400 days."]},
                ),
            ),
        },
    ),
)
