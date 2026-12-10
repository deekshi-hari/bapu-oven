"""apps/core/exceptions.py: every error is rendered in the same format."""

import pytest
from django.urls import path
from rest_framework.views import APIView

from apps.core.exceptions import DomainError


class _BoomView(APIView):
    permission_classes = []

    def get(self, request):
        raise DomainError("Invoice is finalized.", code="INVOICE_LOCKED", details={"id": 7})


urlpatterns = [path("boom/", _BoomView.as_view())]


@pytest.mark.django_db
@pytest.mark.urls("tests.apps.core.test_exceptions")
def test_domain_error_is_rendered_consistently(api_client):
    res = api_client.get("/boom/")
    assert res.status_code == 409
    assert res.json() == {
        "error": {
            "code": "INVOICE_LOCKED",
            "message": "Invoice is finalized.",
            "details": {"id": 7},
        }
    }


class _FieldCalledCodeView(APIView):
    permission_classes = []

    def post(self, request):
        from rest_framework import serializers

        class UnitLike(serializers.Serializer):
            code = serializers.CharField()

        UnitLike(data={}).is_valid(raise_exception=True)


urlpatterns += [path("field-called-code/", _FieldCalledCodeView.as_view())]


@pytest.mark.django_db
@pytest.mark.urls("tests.apps.core.test_exceptions")
def test_validation_error_on_a_field_named_code(api_client):
    """Regression: a serializer field called "code" used to crash the error handler."""
    res = api_client.post("/field-called-code/", {}, format="json")
    assert res.status_code == 400
    assert res.json()["error"] == {
        "code": "VALIDATION_ERROR",
        "message": "Some fields are invalid.",
        "details": {"code": ["This field is required."]},
    }
