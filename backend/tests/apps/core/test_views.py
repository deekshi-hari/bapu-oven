"""apps/core/views.py: the health check."""

import pytest


@pytest.mark.django_db
def test_health_is_public(api_client):
    res = api_client.get("/api/v1/health/")
    assert res.status_code == 200
    assert res.data["status"] == "ok"
    assert res.data["database"] == "ok"
