"""apps/sales/admin.py: read-only billing pages for Owners."""

import pytest

from tests.apps.sales.conftest import make_bill

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("model", ["invoice", "creditnote", "cart", "documentsequence"])
def test_owner_can_view_but_not_change(client, owner_user, egg_puff, model):
    from apps.sales.models import Cart, CreditNote, DocumentSequence, Invoice
    from apps.sales.services import invoices

    bill = make_bill(owner_user, [(egg_puff, 1)])
    invoices.cancel_invoice(owner_user, bill, reason="Wrong")
    obj = {
        "invoice": Invoice,
        "creditnote": CreditNote,
        "cart": Cart,
        "documentsequence": DocumentSequence,
    }[model].objects.first()
    client.force_login(owner_user)
    assert client.get(f"/admin/sales/{model}/").status_code == 200
    assert client.get(f"/admin/sales/{model}/{obj.pk}/change/").status_code == 200
    assert client.get(f"/admin/sales/{model}/add/").status_code == 403
    assert client.get(f"/admin/sales/{model}/{obj.pk}/delete/").status_code == 403
