"""apps/catalog/pagination.py: page sizes of the catalogue lists
(products 15, categories 10, units 5; ?page_size= overrides up to 200)."""

from decimal import Decimal

import pytest

from apps.catalog import services
from apps.catalog.models import Unit

pytestmark = pytest.mark.django_db
BASE = "/api/v1/catalog"


@pytest.fixture
def api(client_as, owner_user):
    return client_as(owner_user)


@pytest.fixture
def many(owner_user):
    """12 categories (and 17 products in the first), 7 units (PCS, KG + 5 more)."""
    categories = [services.create_category(owner_user, name=f"Category {i:02d}") for i in range(12)]
    pcs = Unit.objects.get(code="PCS")
    for i in range(17):
        services.create_product(
            owner_user,
            name=f"Product {i:02d}",
            category=categories[0],
            unit=pcs,
            retail_price=Decimal("10.00"),
            wholesale_price=Decimal("8.00"),
        )
    for code in ("BOX", "TRAY", "DOZEN", "PACKET", "JAR"):
        services.create_unit(owner_user, code=code, name=code.title(), symbol=code.lower())


@pytest.mark.parametrize(
    "url,page_size,total",
    [("products/", 15, 17), ("categories/", 10, 12), ("units/", 5, 7)],
)
def test_default_page_sizes(api, many, url, page_size, total):
    first = api.get(f"{BASE}/{url}").data
    assert (first["count"], len(first["results"]), first["previous"]) == (total, page_size, None)
    assert "page=2" in first["next"]
    second = api.get(first["next"]).data
    assert len(second["results"]) == total - page_size and second["next"] is None


@pytest.mark.parametrize("url", ["products/", "categories/", "units/"])
def test_page_size_can_be_chosen_up_to_200(api, many, url):
    assert len(api.get(f"{BASE}/{url}", {"page_size": 3}).data["results"]) == 3
    everything = api.get(f"{BASE}/{url}", {"page_size": 500}).data
    assert everything["next"] is None and len(everything["results"]) == everything["count"]


def test_a_page_past_the_end_is_404(api, many):
    assert api.get(f"{BASE}/units/", {"page": 9}).status_code == 404
