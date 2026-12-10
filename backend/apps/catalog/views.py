"""
Catalogue API (BACKEND_PLAN.md → PRODUCTS P.10), under /api/v1/catalog/:

  units/           list, create · {id}/ get, patch · {id}/deactivate/, {id}/activate/
  categories/      same as units + reorder/
  products/        same as units + screen/, bulk-price-update/, export/,
                   import-template/, import/

Views stay thin: serializers check input and call services.py (rules, audit
log); CSV work is in csv_io.py. Who may call what: permissions.py. DELETE and
PUT answer 405 (nothing is deleted; use PATCH).
"""

from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from apps.accounts.permissions import ActionPermissionMixin
from apps.core.serializers import CsvImportSerializer

from . import api_docs as docs
from . import csv_io, services
from .filters import CategoryFilter, ProductFilter, UnitFilter
from .models import Product
from .pagination import CategoryPagination, ProductPagination, UnitPagination
from .permissions import CATEGORY_PERMISSIONS, PRODUCT_PERMISSIONS, UNIT_PERMISSIONS
from .serializers import (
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
    ScreenQuerySerializer,
    ScreenSerializer,
    UnitCreateSerializer,
    UnitSerializer,
    UnitUpdateSerializer,
)


class _CatalogViewSet(
    ActionPermissionMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """List, get, create and PATCH; no PUT and no DELETE (405)."""

    http_method_names = ["get", "post", "patch", "head", "options"]


@docs.UNITS
class UnitViewSet(_CatalogViewSet):
    """Units of sale (PCS, KG ...)."""

    pagination_class = UnitPagination
    required_permissions = UNIT_PERMISSIONS
    filterset_class = UnitFilter
    search_fields = ["code", "name"]
    ordering_fields = ["code", "name"]
    ordering = ["code"]

    def get_queryset(self):
        """Units with their product counts."""
        return services.units_with_counts()

    def get_serializer_class(self):
        """Create / update input serializers; UnitSerializer for replies."""
        return {
            "create": UnitCreateSerializer,
            "partial_update": UnitUpdateSerializer,
        }.get(self.action, UnitSerializer)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        """POST units/{id}/deactivate/ → services.set_unit_active(False)."""
        unit = services.set_unit_active(request.user, self.get_object(), False)
        return Response(UnitSerializer(unit).data)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        """POST units/{id}/activate/ → services.set_unit_active(True)."""
        unit = services.set_unit_active(request.user, self.get_object(), True)
        return Response(UnitSerializer(unit).data)


@docs.CATEGORIES
class CategoryViewSet(_CatalogViewSet):
    """Product categories (tabs on the billing screens)."""

    pagination_class = CategoryPagination
    required_permissions = CATEGORY_PERMISSIONS
    filterset_class = CategoryFilter
    search_fields = ["name"]
    ordering_fields = ["sort_order", "name"]
    ordering = ["sort_order", "name"]

    def get_queryset(self):
        """Categories with their product counts."""
        return services.categories_with_counts()

    def get_serializer_class(self):
        """Create / update / reorder input serializers; CategorySerializer for replies."""
        return {
            "create": CategoryCreateSerializer,
            "partial_update": CategoryUpdateSerializer,
            "reorder": CategoryReorderSerializer,
        }.get(self.action, CategorySerializer)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        """POST categories/{id}/deactivate/ → services.set_category_active(False)."""
        category = services.set_category_active(request.user, self.get_object(), False)
        return Response(CategorySerializer(category).data)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        """POST categories/{id}/activate/ → services.set_category_active(True)."""
        category = services.set_category_active(request.user, self.get_object(), True)
        return Response(CategorySerializer(category).data)

    @action(detail=False, methods=["post"])
    def reorder(self, request):
        """POST categories/reorder/ {ids} → services.reorder_categories."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        categories = serializer.save()
        return Response(CategorySerializer(categories, many=True).data)


@docs.PRODUCTS
class ProductViewSet(_CatalogViewSet):
    """Products with their retail and wholesale prices."""

    pagination_class = ProductPagination
    required_permissions = PRODUCT_PERMISSIONS
    filterset_class = ProductFilter
    search_fields = ["name", "code"]
    ordering_fields = ["name", "code", "category__name", "retail_price", "wholesale_price",
                       "updated_at"]  # fmt: skip
    ordering = ["name"]

    def get_queryset(self):
        """Products with category, unit and weighed product loaded (and packs for details)."""
        queryset = Product.objects.select_related("category", "unit", "pack_of")
        if self.action != "list":
            queryset = queryset.prefetch_related("packs")
        return queryset

    def get_serializer_class(self):
        """Input serializers for writes; list rows are shorter than details."""
        return {
            "list": ProductListSerializer,
            "create": ProductCreateSerializer,
            "partial_update": ProductUpdateSerializer,
            "bulk_price_update": BulkPriceUpdateSerializer,
            "import_csv": CsvImportSerializer,
        }.get(self.action, ProductDetailSerializer)

    def _activation_reply(self, product, warnings):
        """The product in full plus `warnings`."""
        reply = ProductActivationReplySerializer(product, context=self.get_serializer_context())
        reply.warnings = warnings
        return Response(reply.data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        """POST products/{id}/deactivate/ → services.set_product_active(False)."""
        product, warnings = services.set_product_active(request.user, self.get_object(), False)
        return self._activation_reply(product, warnings)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        """POST products/{id}/activate/ → services.set_product_active(True)."""
        product, warnings = services.set_product_active(request.user, self.get_object(), True)
        return self._activation_reply(product, warnings)

    @action(detail=False, methods=["get"])
    def screen(self, request):
        """GET products/screen/?channel=retail|wholesale → services.screen_products."""
        query = ScreenQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        channel = query.validated_data["channel"]
        groups = services.screen_products(channel)
        data = ScreenSerializer(
            {"channel": channel, "categories": groups}, context={"channel": channel}
        ).data
        return Response(data)

    @action(detail=False, methods=["post"], url_path="bulk-price-update")
    def bulk_price_update(self, request):
        """POST products/bulk-price-update/ → services.bulk_update_prices."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @action(detail=False, methods=["get"])
    def export(self, request):
        """GET products/export/ (list filters apply) → csv_io.export_products."""
        return csv_io.export_products(self.filter_queryset(self.get_queryset()))

    @action(detail=False, methods=["get"], url_path="import-template")
    def import_template(self, request):
        """GET products/import-template/ → csv_io.import_template."""
        return csv_io.import_template()

    @action(
        detail=False,
        methods=["post"],
        url_path="import",
        url_name="import",
        parser_classes=[MultiPartParser, FormParser],
    )
    def import_csv(self, request):
        """POST products/import/ (multipart: file, dry_run) → csv_io.import_products."""
        upload = self.get_serializer(data=request.data)
        upload.is_valid(raise_exception=True)
        report = csv_io.import_products(
            request.user, upload.validated_data["file"], dry_run=upload.validated_data["dry_run"]
        )
        return Response(report)
