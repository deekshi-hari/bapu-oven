"""apps/reports/views.py: the report endpoints over HTTP, and who may use them."""

import pytest
from django.utils import timezone

from apps.accounts.models import Role
from tests.apps.sales.conftest import make_bill

pytestmark = pytest.mark.django_db
BASE = "/api/v1/reports"
OWN, MGR, CSH, EMP = Role.OWNER, Role.MANAGER, Role.CASHIER, Role.EMPLOYEE


def test_today(client_as, owner_user, cashier_user, egg_puff):
    make_bill(cashier_user, [(egg_puff, 2)])
    res = client_as(owner_user).get(f"{BASE}/today/")
    assert res.status_code == 200
    data = res.data
    assert data["date"] == timezone.localdate().isoformat()
    assert (data["sales_total"], data["bills"]) == ("30.00", 1)
    assert data["drawer"] == {"cash": "30.00", "upi": "0.00"}
    assert data["by_hour"][0]["total"] == "30.00"


def test_sales_by_day(client_as, owner_user, cashier_user, egg_puff):
    make_bill(cashier_user, [(egg_puff, 2)])
    res = client_as(owner_user).get(f"{BASE}/sales-by-day/")
    assert res.status_code == 200
    assert len(res.data["days"]) == 7 and res.data["days"][-1]["total"] == "30.00"
    assert res.data["total"] == "30.00"
    res = client_as(owner_user).get(f"{BASE}/sales-by-day/", {"date_from": "2020-01-01"})
    assert res.status_code == 400 and res.data["error"]["code"] == "INVALID_DATE_RANGE"


@pytest.mark.parametrize(
    "url,allowed",
    [("today/", {OWN, MGR, CSH}), ("sales-by-day/", {OWN, MGR})],
)
@pytest.mark.parametrize("role", [OWN, MGR, CSH, EMP])
def test_who_may_see_reports(make_user, client_as, role, url, allowed):
    res = client_as(make_user("someone", role=role)).get(f"{BASE}/{url}")
    if role in allowed:
        assert res.status_code == 200
    else:
        assert res.status_code == 403 and res.data["error"]["code"] == "PERMISSION_DENIED"


def test_login_required(api_client):
    assert api_client.get(f"{BASE}/today/").status_code == 401
