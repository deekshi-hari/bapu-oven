"""Permission classes, exercised through small test-only views."""

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.urls import include, path
from rest_framework import serializers, viewsets
from rest_framework.response import Response
from rest_framework.routers import SimpleRouter
from rest_framework.views import APIView

from apps.accounts import services
from apps.accounts.models import Role, User
from apps.accounts.permissions import (
    ANY_ACTIVE_USER,
    ActionPermissionMixin,
    HasPermission,
    IsOwner,
    PermissionFieldsMixin,
)
from apps.audit import actions
from apps.audit.models import AuditLog
from tests.conftest import PASSWORD

pytestmark = [pytest.mark.django_db, pytest.mark.urls("tests.apps.accounts.test_permissions")]


# --- test-only views ---------------------------------------------------------
class DefaultView(APIView):
    """Uses the project default (IsActiveUser)."""

    def get(self, request):
        return Response({"ok": True})


class CancelInvoiceView(APIView):
    permission_classes = [HasPermission.for_codes("sales.cancel_invoice")]

    def get(self, request):
        return Response({"ok": True})


class OwnerOnlyView(APIView):
    permission_classes = [IsOwner]

    def get(self, request):
        return Response({"ok": True})


class ThingViewSet(ActionPermissionMixin, viewsets.ViewSet):
    required_permissions = {"list": "catalog.view", "retrieve": ANY_ACTIVE_USER}

    def list(self, request):
        return Response([])

    def retrieve(self, request, pk=None):
        return Response({"id": pk})

    def create(self, request):  # deliberately missing from required_permissions
        return Response({})


router = SimpleRouter()
router.register("things", ThingViewSet, basename="thing")

urlpatterns = [
    path("default/", DefaultView.as_view()),
    path("cancel/", CancelInvoiceView.as_view()),
    path("owner-only/", OwnerOnlyView.as_view()),
    path("api/v1/", include("apps.accounts.urls")),
    path("", include(router.urls)),
]


# --- helpers -------------------------------------------------------------------
def client_for(api_client, user):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {services.issue_tokens(user)['access']}")
    return api_client


# --- IsActiveUser (default) ------------------------------------------------------
def test_default_requires_login(api_client):
    res = api_client.get("/default/")
    assert res.status_code == 401 and res.data["error"]["code"] == "NOT_AUTHENTICATED"


def test_default_allows_active_user(api_client, make_user):
    assert client_for(api_client, make_user()).get("/default/").status_code == 200


def test_pending_password_change_blocks_everything_but_own_account(api_client, make_user):
    user = make_user(must_change_password=True)
    client = client_for(api_client, user)
    res = client.get("/default/")
    assert res.status_code == 403 and res.data["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"
    assert client.get("/owner-only/").status_code == 403
    # ...but "me" and "change-password" still work:
    assert client.get("/api/v1/auth/profile/").status_code == 200
    res = client.post(
        "/api/v1/auth/change-password/",
        {"old_password": PASSWORD, "new_password": "Brand-New-Pass-1"},
    )
    assert res.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
    assert client.get("/default/").status_code == 200


# --- HasPermission -----------------------------------------------------------------
def test_has_permission_denies_and_audits(api_client, make_user):
    cashier = make_user(role=Role.CASHIER)
    res = client_for(api_client, cashier).get("/cancel/")
    assert res.status_code == 403
    assert res.data["error"] == {
        "code": "PERMISSION_DENIED",
        "message": "You don't have permission to do this.",
        "details": {"required": "sales.cancel_invoice"},
    }
    entry = AuditLog.objects.get(action=actions.PERMISSION_DENIED)
    assert entry.actor == cashier and entry.metadata["path"] == "/cancel/"


def test_has_permission_allows_role_with_code(api_client, make_user):
    assert client_for(api_client, make_user(role=Role.MANAGER)).get("/cancel/").status_code == 200


def test_owner_switch_applies_on_next_request(api_client, make_user):
    owner = make_user("owner", role=Role.OWNER)
    client = client_for(api_client, make_user(role=Role.CASHIER))
    assert client.get("/cancel/").status_code == 403
    services.set_role_permissions(owner, Role.CASHIER, {"sales.cancel_invoice": True})
    assert client.get("/cancel/").status_code == 200  # same token, no re-login


@pytest.mark.parametrize("codes", [(), ("sales.cancel_invoic",)])
def test_for_codes_rejects_bad_definitions(codes):
    with pytest.raises(ImproperlyConfigured):
        HasPermission.for_codes(*codes)


# --- ActionPermissionMixin -----------------------------------------------------------
def test_action_mapping(api_client, make_user):
    employee = client_for(api_client, make_user(role=Role.EMPLOYEE))
    assert employee.get("/things/").status_code == 200  # catalog.view
    assert employee.get("/things/7/").status_code == 200  # ANY_ACTIVE_USER


def test_unmapped_action_fails_loudly(api_client, make_user):
    client = client_for(api_client, make_user(role=Role.OWNER))
    with pytest.raises(ImproperlyConfigured, match="'create'"):
        client.post("/things/", {})


# --- HasRole ------------------------------------------------------------------------------
def test_is_owner(api_client, make_user):
    assert (
        client_for(api_client, make_user(role=Role.MANAGER)).get("/owner-only/").status_code == 403
    )
    api_client.credentials()
    assert (
        client_for(api_client, make_user("o", role=Role.OWNER)).get("/owner-only/").status_code
        == 200
    )


# --- PermissionFieldsMixin ------------------------------------------------------------------
class ProductOut(PermissionFieldsMixin, serializers.Serializer):
    name = serializers.CharField()
    unit_cost = serializers.DecimalField(max_digits=10, decimal_places=2)
    permission_fields = {"costs.view": ["unit_cost"]}


class FakeRequest:
    def __init__(self, user):
        self.user = user


PRODUCT = {"name": "Bun", "unit_cost": "4.25"}


def test_fields_visible_with_permission(make_user):
    owner = make_user("owner", role=Role.OWNER)
    data = ProductOut(PRODUCT, context={"request": FakeRequest(owner)}).data
    assert data == {"name": "Bun", "unit_cost": "4.25"}


def test_fields_hidden_without_permission_also_for_lists(make_user):
    ctx = {"request": FakeRequest(make_user(role=Role.CASHIER))}
    assert ProductOut(PRODUCT, context=ctx).data == {"name": "Bun"}
    assert ProductOut([PRODUCT, PRODUCT], many=True, context=ctx).data == [{"name": "Bun"}] * 2


def test_fields_hidden_without_request():
    assert ProductOut(PRODUCT).data == {"name": "Bun"}


def test_switch_makes_fields_visible(make_user):
    owner = make_user("owner", role=Role.OWNER)
    services.set_role_permissions(owner, Role.MANAGER, {"costs.view": True})
    manager = User.objects.get(pk=make_user("m", role=Role.MANAGER).pk)
    assert "unit_cost" in ProductOut(PRODUCT, context={"request": FakeRequest(manager)}).data


def test_unknown_code_in_permission_fields_fails_at_definition():
    with pytest.raises(ImproperlyConfigured):

        class Bad(PermissionFieldsMixin, serializers.Serializer):
            permission_fields = {"costs.veiw": ["x"]}


# --- "any of" permissions (added for billing) ------------------------------------------
def test_any_of_needs_at_least_two_known_codes():
    from apps.accounts.permissions import HasAnyPermission

    with pytest.raises(ImproperlyConfigured):
        HasAnyPermission.for_codes("sales.counter_bill")
    with pytest.raises(ImproperlyConfigured):
        HasAnyPermission.for_codes("sales.counter_bill", "sales.made_up")


def test_require_any_permission(make_user):
    from apps.accounts.services import PermissionDeniedError, require_any_permission

    cashier = make_user("c", role=Role.CASHIER)
    require_any_permission(cashier, "sales.view_history", "sales.counter_bill")  # has the second
    with pytest.raises(PermissionDeniedError) as exc:
        require_any_permission(cashier, "sales.view_history", "sales.cancel_invoice")
    assert exc.value.details == {"required_any": ["sales.view_history", "sales.cancel_invoice"]}
