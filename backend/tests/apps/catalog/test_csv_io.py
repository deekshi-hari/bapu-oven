"""apps/catalog/csv_io.py: products CSV export, template and import (all or nothing)."""

from decimal import Decimal as D

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.services import PermissionDeniedError
from apps.audit import actions
from apps.audit.models import AuditLog
from apps.catalog import csv_io
from apps.catalog.models import Category, Product
from apps.core.errors import DomainError

pytestmark = pytest.mark.django_db


def csv_file(text: str) -> SimpleUploadedFile:
    return SimpleUploadedFile("products.csv", text.encode("utf-8"), content_type="text/csv")


def body(response) -> str:
    return response.content.decode("utf-8").lstrip("\ufeff")


NEW_PRODUCTS = (
    "name,category,unit,retail_price,wholesale_price,pack_of,pack_weight\n"
    "Plum Cake 500 g,Cakes,PCS,250,220,Plum Cake,0.500\n"  # pack before its weighed product
    "Veg Puff,Puffs,PCS,12,10,,\n"
    "Plum Cake,Cakes,KG,480,420,,\n"
)


class TestExport:
    def test_columns_and_values(self, shop):
        lines = body(csv_io.export_products(Product.objects.all())).splitlines()
        assert lines[0] == ",".join(csv_io.COLUMNS)
        assert [line.split(",")[1] for line in lines[1:]] == [
            "Egg Puff",
            "Plum Cake",
            "Plum Cake 500 g",
            "Tea Cake",
        ]
        assert (
            lines[3]
            == "P0004,Plum Cake 500 g,Cakes,PCS,250.00,220.00,yes,yes,Plum Cake,0.500,yes,yes"
        )

    def test_template_has_the_shop_examples(self):
        lines = body(csv_io.import_template()).splitlines()
        assert lines[0] == ",".join(csv_io.COLUMNS) and len(lines) == 5
        assert "Plum Cake 500 g" in lines[4] and "0.500" in lines[4]

    def test_export_then_import_changes_nothing(self, owner_user, shop):
        exported = body(csv_io.export_products(Product.objects.all()))
        report = csv_io.import_products(owner_user, csv_file(exported), dry_run=False)
        assert report["valid"] and report["summary"]["unchanged"] == 4


class TestImport:
    def test_dry_run_reports_and_saves_nothing(self, owner_user, puffs):
        report = csv_io.import_products(owner_user, csv_file(NEW_PRODUCTS))
        assert report["dry_run"] and report["valid"]
        assert report["summary"] == {
            "rows": 3,
            "create": 3,
            "update": 0,
            "unchanged": 0,
            "errors": 0,
        }
        assert [r["line"] for r in report["rows"]] == [2, 3, 4]
        # The weighed Plum Cake (line 4) is processed before its pack, so it creates "Cakes".
        assert report["rows"][2]["notes"] == ['Category "Cakes" will be created.']
        assert not Product.objects.exists() and not Category.objects.filter(name="Cakes").exists()

    def test_apply_creates_packs_after_their_weighed_product(self, owner_user, puffs):
        report = csv_io.import_products(owner_user, csv_file(NEW_PRODUCTS), dry_run=False)
        assert report["valid"] and not report["dry_run"]
        pack = Product.objects.get(name="Plum Cake 500 g")
        assert pack.pack_of.name == "Plum Cake" and pack.pack_weight == D("0.500")
        assert AuditLog.objects.get(action=actions.IMPORT_PRODUCTS).metadata["create"] == 3
        assert AuditLog.objects.filter(action=actions.PRODUCT_CREATED).count() == 3

    def test_any_error_means_nothing_is_saved(self, owner_user, puffs):
        text = NEW_PRODUCTS + "Bad Puff,Puffs,BOX,10,8,,\n"
        with pytest.raises(DomainError) as exc:
            csv_io.import_products(owner_user, csv_file(text), dry_run=False)
        report = exc.value.details
        assert exc.value.code == "IMPORT_INVALID" and report["summary"]["errors"] == 1
        bad = [r for r in report["rows"] if r["action"] == "error"][0]
        assert bad["line"] == 5 and "unit" in bad["errors"]
        assert not Product.objects.exists()
        assert not AuditLog.objects.filter(action=actions.PRODUCT_CREATED).exists()

    def test_updates_by_code_and_by_name(self, owner_user, shop):
        text = (
            "code,name,retail_price,is_active\n"
            "P0001,Egg Puff Special,16,\n"  # by code: rename + new price
            ",tea cake,,no\n"  # by name (ignoring case): deactivate
        )
        report = csv_io.import_products(owner_user, csv_file(text), dry_run=False)
        assert [r["action"] for r in report["rows"]] == ["update", "update"]
        egg = Product.objects.get(code="P0001")
        assert (egg.name, egg.retail_price, egg.wholesale_price) == (
            "Egg Puff Special",
            D("16.00"),
            D("12.00"),
        )
        tea = Product.objects.get(code="P0002")  # matched by name; the file's spelling is kept
        assert (tea.name, tea.is_active) == ("tea cake", False)

    @pytest.mark.parametrize(
        "row,column",
        [
            ("P9999,Ghost,,,,", "code"),
            (",New Thing,,PCS,10,8", "category"),
            (",New Thing,Puffs,,10,8", "unit"),
            (",New Thing,Puffs,PCS,ten,8", "retail_price"),
            (",New Thing,Puffs,PCS,10,", "wholesale_price"),  # PRICE_REQUIRED from the service
            (",egg puff new,Puffs,PCS,10,8,maybe", "sold_retail"),
        ],
    )
    def test_row_errors_name_the_column(self, owner_user, shop, row, column):
        text = "code,name,category,unit,retail_price,wholesale_price,sold_retail\n" + row + "\n"
        report = csv_io.import_products(owner_user, csv_file(text))
        assert not report["valid"] and column in report["rows"][0]["errors"]

    def test_needs_catalog_manage(self, cashier_user):
        with pytest.raises(PermissionDeniedError):
            csv_io.import_products(cashier_user, csv_file(NEW_PRODUCTS))
