"""apps/parties/admin.py: read-only admin pages for Owners."""

import pytest

pytestmark = pytest.mark.django_db


def test_owner_can_view_but_not_change(client, owner_user, hotel):
    client.force_login(owner_user)
    assert client.get("/admin/parties/customer/").status_code == 200
    assert client.get(f"/admin/parties/customer/{hotel.pk}/change/").status_code == 200
    assert client.get("/admin/parties/customer/add/").status_code == 403
    assert client.get(f"/admin/parties/customer/{hotel.pk}/delete/").status_code == 403
