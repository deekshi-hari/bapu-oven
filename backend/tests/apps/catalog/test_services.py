"""apps/catalog/services.py: every rule for units, categories, products, packs,
bulk price changes, billing-screen data and prices (BACKEND_PLAN.md → PRODUCTS P.13)."""

from decimal import Decimal as D

import pytest

from apps.accounts.services import PermissionDeniedError
from apps.audit import actions
from apps.audit.models import AuditLog
from apps.catalog import services
from apps.catalog.models import Category, Product, Unit
from apps.core.errors import DomainError
from apps.parties.services import get_walk_in_customer

pytestmark = pytest.mark.django_db


def audit(action):
    return AuditLog.objects.filter(action=action)


def code_of(excinfo):
    return excinfo.value.code


# ===========================================================================
# Units
# ===========================================================================
class TestUnits:
    def test_create(self, owner_user):
        unit = services.create_unit(owner_user, code=" box ", name="Box", symbol="box")
        assert (unit.code, unit.allow_decimal, unit.decimal_places) == ("BOX", False, 0)
        assert audit(actions.UNIT_CREATED).get().actor == owner_user

    @pytest.mark.parametrize(
        "kwargs,code",
        [
            ({"code": "kg"}, "DUPLICATE_CODE"),
            ({"code": "BAD CODE"}, "VALIDATION_ERROR"),
            ({"code": "TRAY", "decimal_places": 2}, "VALIDATION_ERROR"),  # whole unit, decimals
            ({"code": "LTR", "allow_decimal": True, "decimal_places": 0}, "VALIDATION_ERROR"),
        ],
    )
    def test_create_rules(self, owner_user, kwargs, code):
        with pytest.raises(DomainError) as exc:
            services.create_unit(owner_user, name="N", symbol="s", **kwargs)
        assert code_of(exc) == code

    def test_needs_catalog_manage(self, cashier_user):
        with pytest.raises(PermissionDeniedError):
            services.create_unit(cashier_user, code="BOX", name="Box", symbol="box")

    def test_update_name_and_symbol(self, owner_user, pcs):
        unit = services.update_unit(owner_user, pcs, name="Pieces (each)", symbol="pc")
        assert (unit.name, unit.symbol) == ("Pieces (each)", "pc")
        assert audit(actions.UNIT_UPDATED).get().changes == {
            "name": ["Pieces", "Pieces (each)"],
            "symbol": ["pcs", "pc"],
        }

    def test_code_cannot_change(self, owner_user, pcs):
        with pytest.raises(DomainError) as exc:
            services.update_unit(owner_user, pcs, code="PC")
        assert code_of(exc) == "UNKNOWN_FIELD"

    def test_decimal_rules_locked_once_used(self, owner_user, kg, tea_cake):
        with pytest.raises(DomainError) as exc:
            services.update_unit(owner_user, kg, decimal_places=2)
        assert code_of(exc) == "UNIT_RULES_LOCKED"

    def test_decimal_rules_change_while_unused(self, owner_user, kg):
        assert services.update_unit(owner_user, kg, decimal_places=2).decimal_places == 2

    def test_cannot_deactivate_while_active_products_use_it(self, owner_user, pcs, egg_puff):
        with pytest.raises(DomainError) as exc:
            services.set_unit_active(owner_user, pcs, False)
        assert code_of(exc) == "UNIT_IN_USE" and exc.value.details == {"active_products": 1}
        services.set_product_active(owner_user, egg_puff, False)
        assert services.set_unit_active(owner_user, pcs, False).is_active is False
        assert services.set_unit_active(owner_user, pcs, True).is_active is True
        assert audit(actions.UNIT_DEACTIVATED).count() == audit(actions.UNIT_ACTIVATED).count() == 1


# ===========================================================================
# Categories
# ===========================================================================
class TestCategories:
    def test_new_categories_go_last(self, owner_user):
        a = services.create_category(owner_user, name="Puffs")
        b = services.create_category(owner_user, name="Cakes")
        assert (a.sort_order, b.sort_order) == (10, 20)

    def test_duplicate_name_ignoring_case(self, owner_user, puffs):
        with pytest.raises(DomainError) as exc:
            services.create_category(owner_user, name="PUFFS")
        assert code_of(exc) == "DUPLICATE_NAME" and "name" in exc.value.details

    def test_update(self, owner_user, puffs):
        category = services.update_category(owner_user, puffs, name="Hot Puffs", sort_order=5)
        assert (category.name, category.sort_order) == ("Hot Puffs", 5)
        services.update_category(owner_user, category, name="Hot Puffs")  # no change
        assert audit(actions.CATEGORY_UPDATED).count() == 1

    def test_cannot_deactivate_with_active_products(self, owner_user, puffs, egg_puff):
        with pytest.raises(DomainError) as exc:
            services.set_category_active(owner_user, puffs, False)
        assert code_of(exc) == "CATEGORY_IN_USE"

    def test_deactivate_empty_category(self, owner_user, puffs):
        assert services.set_category_active(owner_user, puffs, False).is_active is False

    def test_reorder(self, owner_user, puffs, cakes):
        ordered = services.reorder_categories(owner_user, [cakes.pk, puffs.pk])
        assert [(c.name, c.sort_order) for c in ordered] == [("Cakes", 10), ("Puffs", 20)]
        assert audit(actions.CATEGORY_REORDERED).get().changes == {
            "order": [["Puffs", "Cakes"], ["Cakes", "Puffs"]]
        }

    @pytest.mark.parametrize("ids_of", ["missing", "repeated", "unknown"])
    def test_reorder_needs_every_id_once(self, owner_user, puffs, cakes, ids_of):
        ids = {
            "missing": [puffs.pk],
            "repeated": [puffs.pk, puffs.pk, cakes.pk],
            "unknown": [puffs.pk, cakes.pk, 999],
        }[ids_of]
        with pytest.raises(DomainError) as exc:
            services.reorder_categories(owner_user, ids)
        assert ids_of in exc.value.details


# ===========================================================================
# Products
# ===========================================================================
class TestProducts:
    def test_codes_are_automatic_and_sequential(self, shop):
        assert [p.code for p in Product.objects.order_by("code")] == [
            "P0001",
            "P0002",
            "P0003",
            "P0004",
        ]

    def test_failed_create_leaves_no_gap_in_codes(self, owner_user, puffs, pcs, egg_puff):
        with pytest.raises(DomainError):
            services.create_product(
                owner_user,
                name="egg puff",
                category=puffs,
                unit=pcs,
                retail_price=D("1"),
                wholesale_price=D("1"),
            )
        veg, _ = services.create_product(
            owner_user,
            name="Veg Puff",
            category=puffs,
            unit=pcs,
            retail_price=D("12"),
            wholesale_price=D("10"),
        )
        assert veg.code == "P0002"

    def test_create_writes_audit(self, owner_user, egg_puff):
        entry = audit(actions.PRODUCT_CREATED).get()
        assert entry.changes["name"] == [None, "Egg Puff"]
        assert entry.changes["retail_price"] == [None, "15.00"]
        assert entry.metadata == {"code": "P0001"}

    @pytest.mark.parametrize(
        "overrides,code,field",
        [
            ({"name": "EGG PUFF"}, "DUPLICATE_NAME", "name"),
            ({"retail_price": None}, "PRICE_REQUIRED", "retail_price"),
            ({"wholesale_price": None}, "PRICE_REQUIRED", "wholesale_price"),
            ({"sold_retail": False, "sold_wholesale": False}, "VALIDATION_ERROR", "sold_retail"),
            ({"retail_price": D("-1")}, "VALIDATION_ERROR", "retail_price"),
            ({"retail_price": D("1.234")}, "VALIDATION_ERROR", "retail_price"),
        ],
    )
    def test_rules(self, owner_user, puffs, pcs, egg_puff, overrides, code, field):
        fields = dict(
            name="Veg Puff", category=puffs, unit=pcs, retail_price=D("12"), wholesale_price=D("10")
        )
        fields.update(overrides)
        with pytest.raises(DomainError) as exc:
            services.create_product(owner_user, **fields)
        assert code_of(exc) == code and field in exc.value.details

    def test_wholesale_only_and_retail_only_products(self, owner_user, puffs, pcs):
        counter_only, _ = services.create_product(
            owner_user,
            name="Cream Roll",
            category=puffs,
            unit=pcs,
            retail_price=D("20"),
            sold_wholesale=False,
        )
        bulk_only, _ = services.create_product(
            owner_user,
            name="Bun Tray",
            category=puffs,
            unit=pcs,
            wholesale_price=D("90"),
            sold_retail=False,
        )
        assert counter_only.wholesale_price is None and bulk_only.retail_price is None

    def test_inactive_category_or_unit_refused(self, owner_user, puffs, pcs):
        services.set_category_active(owner_user, puffs, False)
        with pytest.raises(DomainError) as exc:
            services.create_product(
                owner_user,
                name="X",
                category=puffs,
                unit=pcs,
                retail_price=D("1"),
                wholesale_price=D("1"),
            )
        assert "category" in exc.value.details

    def test_wholesale_above_retail_warning(self, owner_user, puffs, pcs):
        _, warnings = services.create_product(
            owner_user,
            name="X",
            category=puffs,
            unit=pcs,
            retail_price=D("10"),
            wholesale_price=D("11"),
        )
        assert [w["code"] for w in warnings] == ["WHOLESALE_ABOVE_RETAIL"]

    def test_price_changes_are_audited_separately(self, owner_user, egg_puff, cakes):
        product, _ = services.update_product(
            owner_user, egg_puff, retail_price=D("16.00"), category=cakes
        )
        assert product.retail_price == D("16.00")
        assert audit(actions.PRODUCT_PRICE_CHANGED).get().changes == {
            "retail_price": ["15.00", "16.00"]
        }
        assert audit(actions.PRODUCT_UPDATED).get().changes == {"category": ["Puffs", "Cakes"]}

    def test_no_change_no_audit(self, owner_user, egg_puff):
        services.update_product(owner_user, egg_puff, retail_price=D("15.00"), name="Egg Puff")
        assert not audit(actions.PRODUCT_UPDATED).exists()
        assert not audit(actions.PRODUCT_PRICE_CHANGED).exists()

    @pytest.mark.parametrize("field", ["code", "is_active"])
    def test_code_and_active_flag_not_editable_here(self, owner_user, egg_puff, field):
        with pytest.raises(DomainError) as exc:
            services.update_product(owner_user, egg_puff, **{field: "X"})
        assert code_of(exc) == "UNKNOWN_FIELD"

    def test_needs_catalog_manage(self, cashier_user, egg_puff):
        with pytest.raises(PermissionDeniedError):
            services.update_product(cashier_user, egg_puff, retail_price=D("1"))

    def test_activation_needs_active_category(self, owner_user, egg_puff, puffs):
        services.set_product_active(owner_user, egg_puff, False)
        services.set_category_active(owner_user, puffs, False)
        with pytest.raises(DomainError) as exc:
            services.set_product_active(owner_user, egg_puff, True)
        assert "category" in exc.value.details


# ===========================================================================
# Fixed-weight packs
# ===========================================================================
class TestPacks:
    def test_valid_pack(self, plum_500, plum_cake):
        assert plum_500.is_pack and plum_500.pack_of == plum_cake
        assert list(plum_cake.packs.all()) == [plum_500]

    @pytest.mark.parametrize(
        "case",
        [
            "pack of a PCS product",
            "pack of a pack",
            "KG pack",
            "no weight",
            "zero weight",
            "weight with 4 decimals",
            "weight without product",
        ],
    )
    def test_invalid_packs(self, owner_user, cakes, pcs, kg, egg_puff, plum_cake, plum_500, case):
        fields = dict(
            name="New Pack",
            category=cakes,
            unit=pcs,
            retail_price=D("100"),
            wholesale_price=D("90"),
            pack_of=plum_cake,
            pack_weight=D("0.250"),
        )
        fields.update(
            {
                "pack of a PCS product": {"pack_of": egg_puff},
                "pack of a pack": {"pack_of": plum_500},
                "KG pack": {"unit": kg},
                "no weight": {"pack_weight": None},
                "zero weight": {"pack_weight": D("0")},
                "weight with 4 decimals": {"pack_weight": D("0.2505")},
                "weight without product": {"pack_of": None},
            }[case]
        )
        with pytest.raises(DomainError) as exc:
            services.create_product(owner_user, **fields)
        assert code_of(exc) == "INVALID_PACK"

    def test_pack_of_itself(self, owner_user, plum_cake, pcs):
        with pytest.raises(DomainError) as exc:
            services.update_product(owner_user, plum_cake, pack_of=plum_cake, pack_weight=D("1"))
        assert code_of(exc) == "INVALID_PACK"

    def test_weighed_product_with_packs_keeps_its_weight_unit(
        self, owner_user, plum_500, plum_cake, pcs
    ):
        with pytest.raises(DomainError) as exc:
            services.update_product(owner_user, plum_cake, unit=pcs)
        assert code_of(exc) == "INVALID_PACK" and "unit" in exc.value.details

    def test_stop_being_a_pack(self, owner_user, plum_500):
        product, _ = services.update_product(owner_user, plum_500, pack_of=None, pack_weight=None)
        assert not product.is_pack

    def test_deactivating_weighed_product_warns_about_active_packs(
        self, owner_user, plum_cake, plum_500
    ):
        _, warnings = services.set_product_active(owner_user, plum_cake, False)
        assert warnings[0]["code"] == "PACKS_STILL_ACTIVE"
        assert warnings[0]["details"] == {"packs": ["Plum Cake 500 g"]}


# ===========================================================================
# Bulk price changes
# ===========================================================================
class TestBulkPrices:
    def run(self, actor, **kwargs):
        return services.bulk_update_prices(actor, **kwargs)

    def test_preview_saves_nothing(self, owner_user, shop):
        result = self.run(owner_user, target="wholesale", mode="percent", value="5", rounding="1")
        assert result["dry_run"] and not result["applied"]
        assert [(c.product.name, c.old, c.new) for c in result["changes"]] == [
            ("Egg Puff", D("12.00"), D("13.00")),
            ("Plum Cake", D("420.00"), D("441.00")),
            ("Plum Cake 500 g", D("220.00"), D("231.00")),
            ("Tea Cake", D("320.00"), D("336.00")),
        ]
        assert Product.objects.get(name="Egg Puff").wholesale_price == D("12.00")
        assert not audit(actions.PRODUCT_PRICES_BULK_CHANGED).exists()

    def test_apply_writes_one_audit_entry(self, owner_user, shop):
        result = self.run(
            owner_user, target="retail", mode="amount", value="2", rounding="0.01", dry_run=False
        )
        assert result["applied"] and result["count"] == 4
        assert Product.objects.get(name="Egg Puff").retail_price == D("17.00")
        entry = audit(actions.PRODUCT_PRICES_BULK_CHANGED).get()
        assert entry.changes["P0001 Egg Puff retail_price"] == ["15.00", "17.00"]
        assert entry.metadata["mode"] == "amount"

    def test_both_prices_one_category_round_to_ten(self, owner_user, shop, cakes):
        result = self.run(
            owner_user, target="both", mode="percent", value="10", rounding="10", category=cakes
        )
        names = {c.product.name for c in result["changes"]}
        assert "Egg Puff" not in names
        tea = {c.field: c.new for c in result["changes"] if c.product.name == "Tea Cake"}
        assert tea == {"retail_price": D("400.00"), "wholesale_price": D("350.00")}

    def test_chosen_products_only(self, owner_user, shop, egg_puff):
        result = self.run(
            owner_user, target="retail", mode="amount", value="1", product_ids=[egg_puff.pk]
        )
        assert [c.product for c in result["changes"]] == [egg_puff]

    def test_skips_channels_a_product_isnt_sold_on(self, owner_user, puffs, pcs):
        services.create_product(
            owner_user,
            name="Cream Roll",
            category=puffs,
            unit=pcs,
            retail_price=D("20"),
            sold_wholesale=False,
        )
        result = self.run(owner_user, target="wholesale", mode="amount", value="1")
        assert result["count"] == 0

    def test_inactive_products_only_when_asked(self, owner_user, egg_puff):
        services.set_product_active(owner_user, egg_puff, False)
        assert self.run(owner_user, target="retail", mode="amount", value="1")["count"] == 0
        assert (
            self.run(owner_user, target="retail", mode="amount", value="1", include_inactive=True)[
                "count"
            ]
            == 1
        )

    def test_price_cannot_drop_below_one_paisa(self, owner_user, egg_puff):
        with pytest.raises(DomainError) as exc:
            self.run(owner_user, target="retail", mode="amount", value="-15")
        assert code_of(exc) == "INVALID_PRICE_CHANGE"

    @pytest.mark.parametrize(
        "kwargs,field",
        [
            ({"target": "all"}, "target"),
            ({"mode": "double"}, "mode"),
            ({"rounding": "2"}, "rounding"),
            ({"product_ids": [999]}, "product_ids"),
        ],
    )
    def test_bad_input(self, owner_user, egg_puff, kwargs, field):
        args = {"target": "retail", "mode": "percent", "value": "5", **kwargs}
        with pytest.raises(DomainError) as exc:
            self.run(owner_user, **args)
        assert field in exc.value.details

    def test_needs_catalog_manage(self, cashier_user):
        with pytest.raises(PermissionDeniedError):
            self.run(cashier_user, target="retail", mode="percent", value="5")


# ===========================================================================
# Billing-screen data and prices
# ===========================================================================
class TestScreenAndPrices:
    def names(self, groups):
        return [(g["category"].name, [p.name for p in g["products"]]) for g in groups]

    def test_retail_screen_groups_and_orders_packs_after_their_product(
        self, owner_user, shop, cakes, puffs
    ):
        services.reorder_categories(owner_user, [cakes.pk, puffs.pk])
        assert self.names(services.screen_products("retail")) == [
            ("Cakes", ["Plum Cake", "Plum Cake 500 g", "Tea Cake"]),
            ("Puffs", ["Egg Puff"]),
        ]

    def test_lighter_packs_first(self, owner_user, shop, cakes, pcs, plum_cake):
        for name, weight in (("Plum Cake 1 kg", "1.000"), ("Plum Cake 250 g", "0.250")):
            services.create_product(
                owner_user,
                name=name,
                category=cakes,
                unit=pcs,
                retail_price=D("100"),
                wholesale_price=D("90"),
                pack_of=plum_cake,
                pack_weight=D(weight),
            )
        cake_names = self.names(services.screen_products("retail"))[1][1]
        assert cake_names[:4] == [
            "Plum Cake",
            "Plum Cake 250 g",
            "Plum Cake 500 g",
            "Plum Cake 1 kg",
        ]

    def test_wholesale_screen_leaves_out_counter_only_and_inactive(
        self, owner_user, shop, puffs, pcs
    ):
        services.create_product(
            owner_user,
            name="Cream Roll",
            category=puffs,
            unit=pcs,
            retail_price=D("20"),
            sold_wholesale=False,
        )
        services.set_product_active(owner_user, shop["tea_cake"], False)
        screen = dict(self.names(services.screen_products("wholesale")))
        assert screen == {"Puffs": ["Egg Puff"], "Cakes": ["Plum Cake", "Plum Cake 500 g"]}

    def test_empty_categories_left_out(self, owner_user, egg_puff):
        services.create_category(owner_user, name="Breads")
        assert [g["category"].name for g in services.screen_products("retail")] == ["Puffs"]

    def test_unknown_channel(self):
        with pytest.raises(DomainError):
            services.screen_products("online")

    def test_walk_in_pays_retail_and_wholesale_pays_wholesale(self, tea_cake, plum_500):
        walk_in = get_walk_in_customer()
        wholesale = type("Customer", (), {"is_walk_in": False})()
        assert services.resolve_price(walk_in, tea_cake).price == D("360.00")  # per kg
        assert services.resolve_price(None, plum_500).price == D("250.00")  # per piece
        quote = services.resolve_price(wholesale, tea_cake)
        assert (quote.channel, quote.price) == ("wholesale", D("320.00"))

    def test_products_not_sold_to_that_customer(self, owner_user, puffs, pcs):
        counter_only, _ = services.create_product(
            owner_user,
            name="Cream Roll",
            category=puffs,
            unit=pcs,
            retail_price=D("20"),
            sold_wholesale=False,
        )
        wholesale = type("Customer", (), {"is_walk_in": False})()
        with pytest.raises(DomainError) as exc:
            services.resolve_price(wholesale, counter_only)
        assert code_of(exc) == "NOT_SOLD_WHOLESALE"

    def test_inactive_product_not_priced(self, owner_user, egg_puff):
        services.set_product_active(owner_user, egg_puff, False)
        egg_puff.refresh_from_db()
        with pytest.raises(DomainError) as exc:
            services.resolve_price(None, egg_puff)
        assert code_of(exc) == "PRODUCT_INACTIVE"


def test_counts_helpers(shop, owner_user):
    units = {u.code: u.product_count for u in services.units_with_counts()}
    assert units == {"KG": 2, "PCS": 2}
    cakes = services.categories_with_counts().get(name="Cakes")
    assert (cakes.product_count, cakes.active_product_count) == (3, 3)
    assert Category.objects.count() == 2 and Unit.objects.count() == 2


# ===========================================================================
# Feature 3 hook: a product's unit is locked once it is on a bill
# ===========================================================================
def test_unit_locked_once_billed(owner_user, egg_puff, kg):
    from tests.apps.sales.conftest import make_bill

    services.update_product(owner_user, egg_puff, unit=kg)  # not billed yet: allowed
    services.update_product(owner_user, egg_puff, unit=Unit.objects.get(code="PCS"))
    make_bill(owner_user, [(egg_puff, 1)])
    with pytest.raises(DomainError) as exc:
        services.update_product(owner_user, egg_puff, unit=kg)
    assert exc.value.code == "UNIT_LOCKED_BY_INVOICES"
    services.update_product(owner_user, egg_puff, retail_price=D("16"))  # other changes still fine
