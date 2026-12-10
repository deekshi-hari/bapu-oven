"""apps/catalog/admin.py: read-only admin pages for Owners."""

import pytest

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client(client, owner_user):
    client.force_login(owner_user)
    return client


@pytest.mark.parametrize("model", ["unit", "category", "product"])
def test_owner_can_view_but_not_change(admin_client, egg_puff, model):
    obj_id = {"unit": egg_puff.unit_id, "category": egg_puff.category_id, "product": egg_puff.pk}[
        model
    ]
    assert admin_client.get(f"/admin/catalog/{model}/").status_code == 200
    assert admin_client.get(f"/admin/catalog/{model}/{obj_id}/change/").status_code == 200
    assert admin_client.get(f"/admin/catalog/{model}/add/").status_code == 403
    assert admin_client.get(f"/admin/catalog/{model}/{obj_id}/delete/").status_code == 403
