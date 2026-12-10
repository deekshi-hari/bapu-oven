"""
Report API (BACKEND_PLAN.md → REPORTS, first part), under /api/v1/reports/:

  today/          today's figures for the dashboard      reports.today
  sales-by-day/   sales per day for a range (default 7)  reports.sales

Read only. The figures are worked out in services.py.
"""

from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import ActionPermissionMixin

from . import api_docs as docs
from . import services
from .permissions import REPORT_PERMISSIONS
from .serializers import SalesByDaySerializer, TodaySummarySerializer


@docs.REPORTS
class ReportViewSet(ActionPermissionMixin, viewsets.GenericViewSet):
    """Dashboard reports."""

    required_permissions = REPORT_PERMISSIONS
    pagination_class = None
    filter_backends = []

    def get_serializer_class(self):
        """Reply shapes (used by the schema)."""
        return TodaySummarySerializer if self.action == "today" else SalesByDaySerializer

    @action(detail=False, methods=["get"])
    def today(self, request):
        """GET reports/today/ → services.today_summary."""
        return Response(TodaySummarySerializer(services.today_summary()).data)

    @action(detail=False, methods=["get"], url_path="sales-by-day", url_name="sales-by-day")
    def sales_by_day(self, request):
        """GET reports/sales-by-day/?date_from=&date_to= → services.sales_by_day."""
        data = services.sales_by_day(
            request.query_params.get("date_from"), request.query_params.get("date_to")
        )
        return Response(SalesByDaySerializer(data).data)
