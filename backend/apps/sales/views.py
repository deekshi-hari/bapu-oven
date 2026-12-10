"""
Billing API (BACKEND_PLAN.md → BILLING B.11), under /api/v1/sales/:

  carts/                         list, create · {id}/ get, patch
  carts/{id}/items/              POST add a product
  carts/{id}/items/{item_id}/    PATCH change, DELETE remove
  carts/{id}/clear/  discard/  checkout/
  invoices/                      list · {id}/ get
  invoices/{id}/mark-paid/  undo-paid/  cancel/ · invoices/mark-paid/ (several)
  credit-notes/                  list · {id}/
  outstanding/                   list · {customer_id}/
  sequences/                     list · documents/ (the numbers used, filtered)

and, at the top level (CUSTOMER ACCOUNT A.7):

  customers/{id}/account/        a wholesale customer's money, totals and items bought
  customers/{id}/purchases/      their day-by-day purchases (paged by days)

Views stay thin: serializers check input; services/ hold the rules and
write the audit log; permissions.py says who may call what.
"""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from apps.accounts.permissions import ActionPermissionMixin
from apps.core.pagination import StandardPagination
from apps.parties.models import Customer

from . import api_docs as docs
from .filters import CartFilter, CreditNoteFilter, InvoiceFilter
from .models import Cart, CartItem, CartStatus, CreditNote, DocumentSequence, Invoice
from .permissions import (
    CART_PERMISSIONS,
    CREDIT_NOTE_PERMISSIONS,
    CUSTOMER_HISTORY_PERMISSIONS,
    INVOICE_PERMISSIONS,
    OUTSTANDING_PERMISSIONS,
    SEQUENCE_PERMISSIONS,
)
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
from .services import carts as cart_services
from .services import checkout as checkout_services
from .services import history, numbering, outstanding
from .services import invoices as invoice_services


def _valid(serializer_class, data):
    """Validate request data with `serializer_class`; return the clean data."""
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


# ===========================================================================
# Carts
# ===========================================================================
@docs.CARTS
class CartViewSet(ActionPermissionMixin, viewsets.GenericViewSet):
    """Bills being made. Every reply is the whole cart with live prices."""

    required_permissions = CART_PERMISSIONS
    filterset_class = CartFilter
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    serializer_class = CartSerializer

    def get_queryset(self):
        """Carts of the kinds of customer the user may bill (services.carts.visible_carts)."""
        if getattr(self, "swagger_fake_view", False):  # schema generation: no user
            return Cart.objects.none()
        return cart_services.visible_carts(self.request.user)

    def _reply(self, cart, code=status.HTTP_200_OK):
        """The whole cart, freshly priced (services.carts.cart_view)."""
        cart.refresh_from_db()
        return Response(CartSerializer(cart_services.cart_view(cart)).data, status=code)

    def list(self, request):
        """GET carts/ → open and held carts (or ?status=...), newest first."""
        carts = self.filter_queryset(self.get_queryset())
        if "status" not in request.query_params:
            carts = carts.filter(status__in=[CartStatus.OPEN, CartStatus.HELD])
        page = self.paginate_queryset(carts.order_by("-updated_at"))
        views = [cart_services.cart_view(cart) for cart in page]
        return self.get_paginated_response(CartBriefSerializer(views, many=True).data)

    def create(self, request):
        """POST carts/ → services.carts.create_cart."""
        data = _valid(CartCreateSerializer, request.data)
        cart = cart_services.create_cart(request.user, **data)
        return self._reply(cart, status.HTTP_201_CREATED)

    def retrieve(self, request, pk=None):
        """GET carts/{id}/ → services.carts.cart_view."""
        return self._reply(self.get_object())

    def partial_update(self, request, pk=None):
        """PATCH carts/{id}/ → services.carts.update_cart."""
        data = _valid(CartUpdateSerializer, request.data)
        cart = cart_services.update_cart(request.user, self.get_object(), **data)
        return self._reply(cart)

    @action(detail=True, methods=["post"], url_path="items", url_name="items")
    def add_item(self, request, pk=None):
        """POST carts/{id}/items/ → services.carts.add_item."""
        cart = self.get_object()
        data = _valid(CartItemAddSerializer, request.data)
        cart_services.add_item(request.user, cart, **data)
        return self._reply(cart, status.HTTP_201_CREATED)

    def _item(self, cart, item_id):
        """The cart line `item_id` of `cart` (404 if it isn't in this cart)."""
        return get_object_or_404(CartItem, pk=item_id, cart=cart)

    @action(detail=True, methods=["patch"], url_path=r"items/(?P<item_id>\d+)", url_name="item")
    def update_item(self, request, pk=None, item_id=None):
        """PATCH carts/{id}/items/{item_id}/ → services.carts.update_item."""
        cart = self.get_object()
        data = _valid(CartItemUpdateSerializer, request.data)
        cart_services.update_item(request.user, cart, self._item(cart, item_id), **data)
        return self._reply(cart)

    @docs.REMOVE_ITEM
    @update_item.mapping.delete
    def remove_item(self, request, pk=None, item_id=None):
        """DELETE carts/{id}/items/{item_id}/ → services.carts.remove_item."""
        cart = self.get_object()
        cart_services.remove_item(request.user, cart, self._item(cart, item_id))
        return self._reply(cart)

    @action(detail=True, methods=["post"])
    def clear(self, request, pk=None):
        """POST carts/{id}/clear/ → services.carts.clear_cart."""
        return self._reply(cart_services.clear_cart(request.user, self.get_object()))

    @action(detail=True, methods=["post"])
    def discard(self, request, pk=None):
        """POST carts/{id}/discard/ → services.carts.discard_cart."""
        return self._reply(cart_services.discard_cart(request.user, self.get_object()))

    @action(detail=True, methods=["post"])
    def checkout(self, request, pk=None):
        """POST carts/{id}/checkout/ → services.checkout.checkout (201 new bill, 200 retry)."""
        data = _valid(CheckoutSerializer, request.data)
        invoice, created = checkout_services.checkout(request.user, self.get_object(), **data)
        return Response(
            InvoiceDetailSerializer(invoice).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


# ===========================================================================
# Bills
# ===========================================================================
@docs.INVOICES
class InvoiceViewSet(ActionPermissionMixin, viewsets.ReadOnlyModelViewSet):
    """Finalized bills: read, mark paid, undo paid, cancel."""

    required_permissions = INVOICE_PERMISSIONS
    filterset_class = InvoiceFilter
    search_fields = ["number", "customer_name", "customer_code"]
    ordering_fields = ["invoice_date", "number", "grand_total", "created_at"]
    ordering = ["-invoice_date", "-created_at"]

    def get_queryset(self):
        """Bills the user may see (services.invoices.visible_invoices)."""
        if getattr(self, "swagger_fake_view", False):  # schema generation: no user
            return Invoice.objects.none()
        bills = invoice_services.visible_invoices(self.request.user)
        if self.action != "list":
            bills = bills.prefetch_related("lines").select_related("credit_note")
        return bills

    def get_serializer_class(self):
        """Short rows for the list, full bills elsewhere."""
        return (
            InvoiceListSerializer
            if self.action in ("list", "mark_paid_bulk")
            else InvoiceDetailSerializer
        )

    def _reply(self, invoice, code=status.HTTP_200_OK):
        """The bill in full, re-read from the database."""
        return Response(
            InvoiceDetailSerializer(self.get_queryset().get(pk=invoice.pk)).data, status=code
        )

    @action(detail=True, methods=["post"], url_path="mark-paid", url_name="mark-paid")
    def mark_paid(self, request, pk=None):
        """POST invoices/{id}/mark-paid/ → services.invoices.mark_paid."""
        data = _valid(MarkPaidSerializer, request.data)
        return self._reply(invoice_services.mark_paid(request.user, self.get_object(), **data))

    @action(detail=False, methods=["post"], url_path="mark-paid", url_name="mark-paid-bulk")
    def mark_paid_bulk(self, request):
        """POST invoices/mark-paid/ → services.invoices.mark_paid_bulk."""
        data = _valid(BulkMarkPaidSerializer, request.data)
        bills = invoice_services.mark_paid_bulk(request.user, data.pop("invoice_ids"), **data)
        return Response(InvoiceListSerializer(bills, many=True).data)

    @action(detail=True, methods=["post"], url_path="undo-paid", url_name="undo-paid")
    def undo_paid(self, request, pk=None):
        """POST invoices/{id}/undo-paid/ → services.invoices.undo_paid."""
        data = _valid(UndoPaidSerializer, request.data)
        return self._reply(invoice_services.undo_paid(request.user, self.get_object(), **data))

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """POST invoices/{id}/cancel/ → services.invoices.cancel_invoice (201 credit note)."""
        data = _valid(CancelInvoiceSerializer, request.data)
        note = invoice_services.cancel_invoice(request.user, self.get_object(), **data)
        return Response(CreditNoteDetailSerializer(note).data, status=status.HTTP_201_CREATED)


# ===========================================================================
# Credit notes, outstanding, numbering
# ===========================================================================
@docs.CREDIT_NOTES
class CreditNoteViewSet(ActionPermissionMixin, viewsets.ReadOnlyModelViewSet):
    """Credit notes (cancelled bills). Read only."""

    required_permissions = CREDIT_NOTE_PERMISSIONS
    filterset_class = CreditNoteFilter
    search_fields = ["number", "invoice__number", "customer_name"]
    ordering_fields = ["note_date", "number", "amount"]
    ordering = ["-note_date", "-created_at"]

    def get_queryset(self):
        """Credit notes the user may see (services.invoices.visible_credit_notes)."""
        if getattr(self, "swagger_fake_view", False):  # schema generation: no user
            return CreditNote.objects.none()
        notes = invoice_services.visible_credit_notes(self.request.user)
        return notes if self.action == "list" else notes.prefetch_related("lines")

    def get_serializer_class(self):
        """Short rows for the list, full credit notes for one."""
        return CreditNoteListSerializer if self.action == "list" else CreditNoteDetailSerializer


@docs.OUTSTANDING
class OutstandingViewSet(ActionPermissionMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """Who owes money, and one customer's unpaid bills."""

    required_permissions = OUTSTANDING_PERMISSIONS
    serializer_class = OutstandingSummarySerializer
    pagination_class = None

    def get_queryset(self):
        """Wholesale customers (the walk-in customer never owes anything)."""
        return Customer.objects.filter(is_walk_in=False)

    def list(self, request):
        """GET outstanding/ → services.outstanding.outstanding_summary."""
        return Response(OutstandingSummarySerializer(outstanding.outstanding_summary()).data)

    def retrieve(self, request, pk=None):
        """GET outstanding/{customer_id}/ → services.outstanding.customer_outstanding."""
        customer = get_object_or_404(self.get_queryset(), pk=pk)
        return Response(
            CustomerOutstandingSerializer(outstanding.customer_outstanding(customer)).data
        )


@docs.SEQUENCES
class SequenceViewSet(ActionPermissionMixin, viewsets.GenericViewSet):
    """The CB / WS / CN numbering for the current financial year."""

    required_permissions = SEQUENCE_PERMISSIONS
    serializer_class = SequenceSerializer
    pagination_class = None
    filter_backends = []  # documents/ reads its filters in services.numbering
    queryset = DocumentSequence.objects.none()  # only used by the schema generator

    def list(self, request):
        """GET sequences/ → services.numbering.sequence_overview."""
        return Response(
            SequenceSerializer(numbering.sequence_overview(timezone.localdate()), many=True).data
        )

    @action(detail=False, methods=["get"], serializer_class=DocumentRegisterSerializer)
    def documents(self, request):
        """GET sequences/documents/ → services.numbering.document_register (one page)
        and register_summary (the whole filter)."""
        params = request.query_params
        filters = {
            "series": params.get("series") or None,
            "date_from": params.get("date_from"),
            "date_to": params.get("date_to"),
        }
        rows = numbering.document_register(
            **filters, search=params.get("search", ""), ordering=params.get("ordering", "")
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        checked = numbering.register_filters(**filters)
        data = {
            "count": paginator.page.paginator.count,
            "next": paginator.get_next_link(),
            "previous": paginator.get_previous_link(),
            "period": {"date_from": checked["date_from"], "date_to": checked["date_to"]},
            "summary": numbering.register_summary(**filters),
            "results": page,
        }
        return Response(DocumentRegisterSerializer(data).data)


# ===========================================================================
# Customer account and purchase history
# ===========================================================================
class PurchaseDaysPagination(PageNumberPagination):
    """Pages of **days** (not bills): `?page=2&page_size=7`; 31 days by default, at most 366."""

    page_size = 31
    page_size_query_param = "page_size"
    max_page_size = 366


@docs.CUSTOMER_HISTORY
class CustomerHistoryViewSet(ActionPermissionMixin, viewsets.GenericViewSet):
    """A wholesale customer's account and day-by-day purchases (read only).
    Routed at customers/{id}/account/ and customers/{id}/purchases/."""

    required_permissions = CUSTOMER_HISTORY_PERMISSIONS
    queryset = Customer.objects.all()
    pagination_class = PurchaseDaysPagination
    filter_backends = []  # the date filter is read by the services, not django-filter

    def get_serializer_class(self):
        """Reply shapes (used by the schema; the replies are built below)."""
        return CustomerAccountSerializer if self.action == "account" else PurchaseHistorySerializer

    @action(detail=True, methods=["get"])
    def account(self, request, pk=None):
        """GET customers/{id}/account/ → services.history.customer_account."""
        params = request.query_params
        data = history.customer_account(
            self.get_object(),
            params.get("date_from"),
            params.get("date_to"),
            ordering=params.get("ordering") or history.DEFAULT_ITEM_ORDERING,
        )
        return Response(CustomerAccountSerializer(data).data)

    @action(detail=True, methods=["get"])
    def purchases(self, request, pk=None):
        """GET customers/{id}/purchases/ → services.history.purchase_history, then
        one page of purchase_days → services.history.day_details."""
        params = request.query_params
        customer = self.get_object()
        frame = history.purchase_history(
            customer, params.get("date_from"), params.get("date_to"), on=params.get("date")
        )
        page = self.paginate_queryset(frame["days"])
        data = {
            "count": self.paginator.page.paginator.count,
            "next": self.paginator.get_next_link(),
            "previous": self.paginator.get_previous_link(),
            "period": frame["period"],
            "totals": frame["totals"],
            "results": history.day_details(customer, page),
        }
        return Response(PurchaseHistorySerializer(data).data)
