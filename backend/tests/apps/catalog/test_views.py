"""apps/catalog/views.py: every catalogue endpoint over HTTP."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.audit import actions
from apps.audit.models import AuditLog
from apps.catalog.models import Category, Product

pytestmark = pytest.mark.django_db
BASE = "/api/v1/catalog"


@pytest.fixture
def api(client_as, owner_user):
    return client_as(owner_user)


def err(res):
    return res.data["error"]["code"]


# ===========================================================================
# Units (6)
# ===========================================================================
class TestUnits:
    def test_list_and_filter(self, api, tea_cake):
        res = api.get(f"{BASE}/units/")
        assert res.status_code == 200
        assert [(u["code"], u["product_count"]) for u in res.data["results"]] == [
            ("KG", 1),
            ("PCS", 0),
        ]
        assert [
            u["code"] for u in api.get(f"{BASE}/units/?allow_decimal=false").data["results"]
        ] == ["PCS"]

    def test_create_retrieve_update(self, api):
        res = api.post(f"{BASE}/units/", {"code": "box", "name": "Box", "symbol": "box"})
        assert res.status_code == 201 and res.data["code"] == "BOX"
        unit_id = res.data["id"]
        assert api.get(f"{BASE}/units/{unit_id}/").data["name"] == "Box"
        res = api.patch(f"{BASE}/units/{unit_id}/", {"name": "Box of 6"})
        assert res.status_code == 200 and res.data["name"] == "Box of 6"

    def test_duplicate_code(self, api):
        res = api.post(f"{BASE}/units/", {"code": "KG", "name": "x", "symbol": "x"})
        assert res.status_code == 400 and err(res) == "DUPLICATE_CODE"

    def test_deactivate_in_use_then_activate(self, api, pcs, egg_puff):
        res = api.post(f"{BASE}/units/{pcs.pk}/deactivate/")
        assert res.status_code == 409 and err(res) == "UNIT_IN_USE"
        api.post(f"{BASE}/products/{egg_puff.pk}/deactivate/")
        assert api.post(f"{BASE}/units/{pcs.pk}/deactivate/").data["is_active"] is False
        assert api.post(f"{BASE}/units/{pcs.pk}/activate/").data["is_active"] is True


# ===========================================================================
# Categories (7)
# ===========================================================================
class TestCategories:
    def test_crud_and_reorder(self, api, egg_puff, puffs):
        res = api.post(f"{BASE}/categories/", {"name": "Cakes"})
        assert res.status_code == 201 and res.data["sort_order"] == 20
        cakes_id = res.data["id"]
        assert api.get(f"{BASE}/categories/{cakes_id}/").data["name"] == "Cakes"
        assert (
            api.patch(f"{BASE}/categories/{cakes_id}/", {"name": "Cakes & Buns"}).status_code == 200
        )
        res = api.post(f"{BASE}/categories/reorder/", {"ids": [cakes_id, puffs.pk]}, format="json")
        assert [c["name"] for c in res.data] == ["Cakes & Buns", "Puffs"]
        listed = api.get(f"{BASE}/categories/").data["results"]
        assert [(c["name"], c["active_product_count"]) for c in listed] == [
            ("Cakes & Buns", 0),
            ("Puffs", 1),
        ]

    def test_deactivate_and_activate(self, api, puffs, egg_puff):
        assert err(api.post(f"{BASE}/categories/{puffs.pk}/deactivate/")) == "CATEGORY_IN_USE"
        empty = Category.objects.create(name="Breads", sort_order=30)
        assert api.post(f"{BASE}/categories/{empty.pk}/deactivate/").data["is_active"] is False
        assert api.post(f"{BASE}/categories/{empty.pk}/activate/").data["is_active"] is True

    def test_reorder_must_list_every_category(self, api, puffs, cakes):
        res = api.post(f"{BASE}/categories/reorder/", {"ids": [puffs.pk]}, format="json")
        assert res.status_code == 400 and res.data["error"]["details"]["missing"] == [cakes.pk]


# ===========================================================================
# Products (11)
# ===========================================================================
class TestProducts:
    def test_create_with_warnings(self, api, puffs, pcs):
        res = api.post(
            f"{BASE}/products/",
            {
                "name": "Veg Puff",
                "category": puffs.pk,
                "unit": pcs.pk,
                "retail_price": "12.00",
                "wholesale_price": "13.00",
            },
        )
        assert res.status_code == 201
        assert (res.data["code"], res.data["category_name"], res.data["unit_code"]) == (
            "P0001",
            "Puffs",
            "PCS",
        )
        assert [w["code"] for w in res.data["warnings"]] == ["WHOLESALE_ABOVE_RETAIL"]

    def test_create_pack(self, api, cakes, pcs, plum_cake):
        res = api.post(
            f"{BASE}/products/",
            {
                "name": "Plum Cake 1 kg",
                "category": cakes.pk,
                "unit": pcs.pk,
                "retail_price": "480.00",
                "wholesale_price": "420.00",
                "pack_of": plum_cake.pk,
                "pack_weight": "1.000",
            },
        )
        assert res.status_code == 201 and res.data["pack_of_name"] == "Plum Cake"

    @pytest.mark.parametrize(
        "payload,code",
        [
            ({"wholesale_price": None}, "PRICE_REQUIRED"),
            ({"name": "egg puff"}, "DUPLICATE_NAME"),
            ({"unit": "KG-ID", "pack_of": "PLUM", "pack_weight": "0.5"}, "INVALID_PACK"),
            ({"retail_price": "abc"}, "VALIDATION_ERROR"),
        ],
    )
    def test_create_errors(self, api, puffs, pcs, kg, egg_puff, plum_cake, payload, code):
        data = {
            "name": "New",
            "category": puffs.pk,
            "unit": pcs.pk,
            "retail_price": "10",
            "wholesale_price": "8",
        }
        data.update(payload)
        data = {
            k: (kg.pk if v == "KG-ID" else plum_cake.pk if v == "PLUM" else v)
            for k, v in data.items()
        }
        res = api.post(f"{BASE}/products/", data, format="json")
        assert res.status_code == 400 and err(res) == code

    def test_list_search_filter_order(self, api, shop):
        res = api.get(f"{BASE}/products/?search=plum&ordering=-retail_price")
        assert [p["name"] for p in res.data["results"]] == ["Plum Cake", "Plum Cake 500 g"]
        res = api.get(f"{BASE}/products/?unit_code=KG&ordering=name")
        assert [p["name"] for p in res.data["results"]] == ["Plum Cake", "Tea Cake"]
        assert "packs" not in res.data["results"][0]  # short rows in lists

    def test_retrieve_and_patch(self, api, plum_cake, plum_500):
        res = api.get(f"{BASE}/products/{plum_cake.pk}/")
        assert [p["name"] for p in res.data["packs"]] == ["Plum Cake 500 g"]
        res = api.patch(f"{BASE}/products/{plum_cake.pk}/", {"retail_price": "500.00", "code": "X"})
        assert res.status_code == 200
        assert (res.data["retail_price"], res.data["code"], res.data["warnings"]) == (
            "500.00",
            plum_cake.code,  # unchanged: the code is read-only
            [],
        )
        assert AuditLog.objects.filter(action=actions.PRODUCT_PRICE_CHANGED).exists()

    def test_deactivate_warns_about_packs_then_activate(self, api, plum_cake, plum_500):
        res = api.post(f"{BASE}/products/{plum_cake.pk}/deactivate/")
        assert res.data["is_active"] is False
        assert [w["code"] for w in res.data["warnings"]] == ["PACKS_STILL_ACTIVE"]
        assert api.post(f"{BASE}/products/{plum_cake.pk}/activate/").data["is_active"] is True

    def test_screen(self, api, shop):
        res = api.get(f"{BASE}/products/screen/?channel=wholesale")
        assert res.status_code == 200 and res.data["channel"] == "wholesale"
        cakes = res.data["categories"][1]
        assert [(p["name"], p["price"]) for p in cakes["products"]] == [
            ("Plum Cake", "420.00"),
            ("Plum Cake 500 g", "220.00"),
            ("Tea Cake", "320.00"),
        ]
        assert cakes["products"][1]["pack_weight"] == "0.500"

    def test_screen_needs_a_channel(self, api):
        res = api.get(f"{BASE}/products/screen/?channel=online")
        assert res.status_code == 400 and "channel" in res.data["error"]["details"]

    def test_bulk_price_update_preview_then_apply(self, api, shop):
        body = {"target": "retail", "mode": "percent", "value": "10", "rounding": "5"}
        res = api.post(f"{BASE}/products/bulk-price-update/", body, format="json")
        # Egg Puff ₹15 +10% = ₹16.50 → rounded to ₹5 = ₹15 (no change), so 3 prices change.
        assert res.data["dry_run"] and res.data["count"] == 3
        assert Product.objects.get(name="Tea Cake").retail_price == 360
        res = api.post(
            f"{BASE}/products/bulk-price-update/", {**body, "dry_run": False}, format="json"
        )
        assert res.data["applied"] is True
        assert Product.objects.get(name="Tea Cake").retail_price == 395  # 396 rounded to ₹5

    def test_export_and_template(self, api, shop):
        res = api.get(f"{BASE}/products/export/?sold_wholesale=true&search=cake")
        assert res.status_code == 200 and res["Content-Type"].startswith("text/csv")
        lines = res.content.decode("utf-8").lstrip("\ufeff").splitlines()
        assert [line.split(",")[1] for line in lines[1:]] == [
            "Plum Cake",
            "Plum Cake 500 g",
            "Tea Cake",
        ]
        template = api.get(f"{BASE}/products/import-template/")
        assert "products-template" in template["Content-Disposition"]

    def test_import_dry_run_then_apply(self, api, puffs):
        csv = b"name,category,unit,retail_price,wholesale_price\nVeg Puff,Puffs,PCS,12,10\n"
        res = api.post(
            f"{BASE}/products/import/",
            {"file": SimpleUploadedFile("p.csv", csv)},
            format="multipart",
        )
        assert res.status_code == 200 and res.data["dry_run"] and res.data["summary"]["create"] == 1
        assert not Product.objects.exists()
        res = api.post(
            f"{BASE}/products/import/",
            {"file": SimpleUploadedFile("p.csv", csv), "dry_run": "false"},
            format="multipart",
        )
        assert res.status_code == 200 and Product.objects.get().name == "Veg Puff"

    def test_import_with_errors_returns_the_report(self, api):
        csv = b"name,category,unit\nVeg Puff,Puffs,BOX\n"
        res = api.post(
            f"{BASE}/products/import/",
            {"file": SimpleUploadedFile("p.csv", csv), "dry_run": "false"},
            format="multipart",
        )
        assert res.status_code == 400 and err(res) == "IMPORT_INVALID"
        assert res.data["error"]["details"]["rows"][0]["errors"]["unit"]

    def test_import_needs_a_file(self, api):
        res = api.post(f"{BASE}/products/import/", {}, format="multipart")
        assert res.status_code == 400 and "file" in res.data["error"]["details"]


# ===========================================================================
# Nothing is deleted; no PUT
# ===========================================================================
@pytest.mark.parametrize("kind", ["units", "categories", "products"])
def test_no_delete_and_no_put(api, egg_puff, kind):
    obj_id = {
        "units": egg_puff.unit_id,
        "categories": egg_puff.category_id,
        "products": egg_puff.pk,
    }[kind]
    assert api.delete(f"{BASE}/{kind}/{obj_id}/").status_code == 405
    assert api.put(f"{BASE}/{kind}/{obj_id}/", {}).status_code == 405


def test_unknown_id_is_404(api):
    res = api.get(f"{BASE}/products/999/")
    assert res.status_code == 404 and err(res) == "NOT_FOUND"


def test_login_required(api_client):
    assert api_client.get(f"{BASE}/products/").status_code == 401
