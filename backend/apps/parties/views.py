"""
Customer API (BACKEND_PLAN.md → PRODUCTS P.10), under /api/v1/customers/:

  list, create · {id}/ get, patch · {id}/deactivate/, {id}/activate/
  {id}/credit/ (GET status, PATCH limit/hold) · walk-in/ · export/ ·
  import-template/ · import/

Views stay thin: serializers check input and call services.py (rules, audit
log); CSV work is in csv_io.py. Who may call what: permissions.py. DELETE and
PUT answer 405.
"""

from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from apps.accounts.permissions import ActionPermissionMixin
from apps.core.serializers import CsvImportSerializer

from . import api_docs as docs
from . import csv_io, services
from .filters import CustomerFilter
from .models import Customer
from .permissions import CUSTOMER_PERMISSIONS
from .serializers import (
    CreditSettingsSerializer,
    CreditStatusSerializer,
    CustomerActivationReplySerializer,
    CustomerCreateSerializer,
    CustomerDetailSerializer,
    CustomerListSerializer,
    CustomerUpdateSerializer,
)

TRUE_WORDS = {"1", "true", "yes", "on"}


@docs.CUSTOMERS
class CustomerViewSet(
    ActionPermissionMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """The walk-in customer and the wholesale customers."""

    required_permissions = CUSTOMER_PERMISSIONS
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_class = CustomerFilter
    search_fields = ["code", "name", "contact_person", "phone", "alt_phone"]
    ordering_fields = ["name", "code", "outstanding_balance", "credit_limit", "created_at"]
    ordering = ["name"]

    def get_queryset(self):
        """All customers; lists and exports leave out the walk-in customer unless
        ?include_walk_in=true (it can always be fetched by id or walk-in/)."""
        queryset = Customer.objects.all()
        if self.action in ("list", "export"):
            include = self.request.query_params.get("include_walk_in", "").lower() in TRUE_WORDS
            if not include or self.action == "export":
                queryset = queryset.filter(is_walk_in=False)
        return queryset

    def get_serializer_class(self):
        """Input serializers for writes; list rows are shorter than details."""
        return {
            "list": CustomerListSerializer,
            "create": CustomerCreateSerializer,
            "partial_update": CustomerUpdateSerializer,
            "update_credit": CreditSettingsSerializer,
            "credit": CreditStatusSerializer,
            "import_csv": CsvImportSerializer,
        }.get(self.action, CustomerDetailSerializer)

    def _activation_reply(self, customer):
        """The customer in full plus an empty `warnings` list."""
        reply = CustomerActivationReplySerializer(customer, context=self.get_serializer_context())
        return Response(reply.data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        """POST customers/{id}/deactivate/ → services.set_customer_active(False)."""
        customer = services.set_customer_active(request.user, self.get_object(), False)
        return self._activation_reply(customer)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        """POST customers/{id}/activate/ → services.set_customer_active(True)."""
        customer = services.set_customer_active(request.user, self.get_object(), True)
        return self._activation_reply(customer)

    @action(detail=True, methods=["get"])
    def credit(self, request, pk=None):
        """GET customers/{id}/credit/ → services.credit_status."""
        return Response(CreditStatusSerializer(services.credit_status(self.get_object())).data)

    @docs.UPDATE_CREDIT
    @credit.mapping.patch
    def update_credit(self, request, pk=None):
        """PATCH customers/{id}/credit/ → services.update_credit_settings."""
        serializer = self.get_serializer(self.get_object(), data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @action(detail=False, methods=["get"], url_path="walk-in", url_name="walk-in")
    def walk_in(self, request):
        """GET customers/walk-in/ → services.get_walk_in_customer."""
        customer = services.get_walk_in_customer()
        return Response(CustomerDetailSerializer(customer).data)

    @action(detail=False, methods=["get"])
    def export(self, request):
        """GET customers/export/ (list filters apply) → csv_io.export_customers."""
        return csv_io.export_customers(self.filter_queryset(self.get_queryset()))

    @action(detail=False, methods=["get"], url_path="import-template")
    def import_template(self, request):
        """GET customers/import-template/ → csv_io.import_template."""
        return csv_io.import_template()

    @action(
        detail=False,
        methods=["post"],
        url_path="import",
        url_name="import",
        parser_classes=[MultiPartParser, FormParser],
    )
    def import_csv(self, request):
        """POST customers/import/ (multipart: file, dry_run) → csv_io.import_customers."""
        upload = self.get_serializer(data=request.data)
        upload.is_valid(raise_exception=True)
        report = csv_io.import_customers(
            request.user, upload.validated_data["file"], dry_run=upload.validated_data["dry_run"]
        )
        return Response(report)
