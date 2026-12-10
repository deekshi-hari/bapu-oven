"""apps/sales/services/carts.py: cart rules, discounts and the 2 % limit."""

from decimal import Decimal as D

import pytest

from apps.accounts.services import PermissionDeniedError
from apps.core.errors import DomainError
from apps.sales.models import Cart, CartItem
from apps.sales.services import carts
from tests.apps.sales.conftest import make_cart

pytestmark = pytest.mark.django_db


def code_of(excinfo):
    return excinfo.value.code


class TestCreate:
    def test_walk_in_by_default(self, cashier_user, walk_in):
        cart = carts.create_cart(cashier_user, label=" Table 2 ")
        assert (cart.customer, cart.status, cart.label, cart.created_by) == (
            walk_in,
            "OPEN",
            "Table 2",
            cashier_user,
        )

    def test_cashier_can_start_a_wholesale_cart(self, cashier_user, hotel):
        assert carts.create_cart(cashier_user, customer=hotel).customer == hotel

    def test_employee_cannot_bill(self, employee_user):
        with pytest.raises(PermissionDeniedError):
            carts.create_cart(employee_user)

    def test_wholesale_needs_its_permission(self, owner_user, cashier_user, hotel):
        from apps.accounts.services import set_role_permissions

        set_role_permissions(owner_user, "CASHIER", {"sales.wholesale_invoice": False})
        fresh = type(cashier_user).objects.get(pk=cashier_user.pk)
        with pytest.raises(PermissionDeniedError) as exc:
            carts.create_cart(fresh, customer=hotel)
        assert exc.value.details == {"required": "sales.wholesale_invoice"}
        carts.create_cart(fresh)  # walk-in still fine

    def test_inactive_customer(self, owner_user, cashier_user, hotel):
        from apps.parties.services import set_customer_active

        set_customer_active(owner_user, hotel, False)
        hotel.refresh_from_db()
        with pytest.raises(DomainError) as exc:
            carts.create_cart(cashier_user, customer=hotel)
        assert code_of(exc) == "CUSTOMER_INACTIVE"


class TestItems:
    def test_add_merges_the_same_product(self, cashier_user, egg_puff, tea_cake):
        cart = make_cart(cashier_user, [(egg_puff, 2), (tea_cake, "0.350"), (egg_puff, 3)])
        assert [(i.product.name, i.quantity, i.position) for i in cart.items.all()] == [
            ("Egg Puff", D("5.000"), 1),
            ("Tea Cake", D("0.350"), 2),
        ]

    @pytest.mark.parametrize("qty", ["1.5", "0", "-1", "abc"])
    def test_pieces_must_be_whole_and_positive(self, cashier_user, egg_puff, qty):
        cart = carts.create_cart(cashier_user)
        with pytest.raises(DomainError) as exc:
            carts.add_item(cashier_user, cart, product=egg_puff, quantity=qty)
        assert code_of(exc) == "INVALID_QUANTITY"

    def test_kg_allows_three_decimals_only(self, cashier_user, tea_cake):
        cart = carts.create_cart(cashier_user)
        carts.add_item(cashier_user, cart, product=tea_cake, quantity="0.347")
        with pytest.raises(DomainError):
            carts.add_item(cashier_user, cart, product=tea_cake, quantity="0.3475")

    def test_merged_quantity_is_checked_too(self, cashier_user, tea_cake):
        cart = make_cart(cashier_user, [(tea_cake, "0.5")])
        carts.add_item(cashier_user, cart, product=tea_cake, quantity="0.25")
        assert cart.items.get().quantity == D("0.750")

    def test_product_not_sold_to_the_customer(self, owner_user, cashier_user, hotel, puffs, pcs):
        from apps.catalog.services import create_product

        counter_only, _ = create_product(
            owner_user,
            name="Cream Roll",
            category=puffs,
            unit=pcs,
            retail_price=D("20"),
            sold_wholesale=False,
        )
        cart = carts.create_cart(cashier_user, customer=hotel)
        with pytest.raises(DomainError) as exc:
            carts.add_item(cashier_user, cart, product=counter_only, quantity=1)
        assert code_of(exc) == "NOT_SOLD_WHOLESALE"

    def test_update_and_remove(self, cashier_user, egg_puff, tea_cake):
        cart = make_cart(cashier_user, [(egg_puff, 2), (tea_cake, "1")])
        item = cart.items.get(product=egg_puff)
        carts.update_item(cashier_user, cart, item, quantity=4)
        assert CartItem.objects.get(pk=item.pk).quantity == 4
        carts.remove_item(cashier_user, cart, item)
        assert list(cart.items.values_list("product__name", flat=True)) == ["Tea Cake"]
        carts.clear_cart(cashier_user, cart)
        assert not cart.items.exists()

    def test_update_rejects_other_fields(self, cashier_user, egg_puff):
        cart = make_cart(cashier_user, [(egg_puff, 2)])
        with pytest.raises(DomainError) as exc:
            carts.update_item(cashier_user, cart, cart.items.get(), product=egg_puff)
        assert code_of(exc) == "UNKNOWN_FIELD"


class TestDiscounts:
    def test_cashier_may_give_exactly_two_percent(self, cashier_user, egg_puff):
        cart = make_cart(
            cashier_user, [(egg_puff, 10)], bill_discount_type="PERCENT", bill_discount_value="2"
        )
        assert carts.cart_view(cart).pricing.grand_total == D("147.00")

    def test_cashier_cannot_give_more(self, cashier_user, egg_puff):
        cart = make_cart(cashier_user, [(egg_puff, 10)])
        with pytest.raises(carts.DiscountAboveLimit) as exc:
            carts.update_cart(
                cashier_user, cart, bill_discount_type="AMOUNT", bill_discount_value="3.01"
            )
        assert exc.value.details["required"] == "sales.discount_above_limit"
        cart.refresh_from_db()
        assert cart.bill_discount_type == "NONE"  # nothing saved

    def test_line_discount_counts_towards_the_limit(self, cashier_user, egg_puff):
        cart = carts.create_cart(cashier_user)
        with pytest.raises(carts.DiscountAboveLimit):
            carts.add_item(
                cashier_user,
                cart,
                product=egg_puff,
                quantity=2,
                discount_type="AMOUNT",
                discount_value="1",
            )
        assert not cart.items.exists()

    @pytest.mark.parametrize("role", ["owner_user", "manager_user"])
    def test_owner_and_manager_may_give_more(self, request, egg_puff, role):
        actor = request.getfixturevalue(role)
        cart = make_cart(actor, [(egg_puff, 10, "PERCENT", "50")])
        assert carts.cart_view(cart).pricing.grand_total == D("75.00")

    @pytest.mark.parametrize(
        "dtype,value,field",
        [
            ("PERCENT", "101", "bill_discount_value"),
            ("AMOUNT", "-1", "bill_discount_value"),
            ("AMOUNT", "1.001", "bill_discount_value"),
            ("HALF", "1", "bill_discount_type"),
        ],
    )
    def test_bad_discounts(self, owner_user, egg_puff, dtype, value, field):
        cart = make_cart(owner_user, [(egg_puff, 10)])
        with pytest.raises(DomainError) as exc:
            carts.update_cart(owner_user, cart, bill_discount_type=dtype, bill_discount_value=value)
        assert field in exc.value.details

    def test_amount_discount_larger_than_the_line(self, owner_user, egg_puff):
        cart = carts.create_cart(owner_user)
        with pytest.raises(DomainError) as exc:
            carts.add_item(
                owner_user,
                cart,
                product=egg_puff,
                quantity=1,
                discount_type="AMOUNT",
                discount_value="16",
            )
        assert code_of(exc) == "DISCOUNT_TOO_LARGE"

    def test_bill_discount_larger_than_the_bill(self, owner_user, egg_puff):
        cart = make_cart(owner_user, [(egg_puff, 1)])
        with pytest.raises(DomainError) as exc:
            carts.update_cart(
                owner_user, cart, bill_discount_type="AMOUNT", bill_discount_value="15.01"
            )
        assert code_of(exc) == "DISCOUNT_TOO_LARGE"

    def test_none_means_zero(self, owner_user, egg_puff):
        cart = make_cart(
            owner_user, [(egg_puff, 1)], bill_discount_type="NONE", bill_discount_value="5"
        )
        assert cart.bill_discount_value == 0


class TestCustomerChangeAndStatus:
    def test_switching_to_wholesale_reprices(self, cashier_user, hotel, egg_puff):
        cart = make_cart(cashier_user, [(egg_puff, 10)])
        assert carts.cart_view(cart).pricing.grand_total == D("150.00")
        carts.update_cart(cashier_user, cart, customer=hotel)
        cart.refresh_from_db()
        assert carts.cart_view(cart).pricing.grand_total == D("120.00")
        carts.update_cart(cashier_user, cart, customer=None)  # back to walk-in
        cart.refresh_from_db()
        assert cart.customer.is_walk_in

    def test_items_not_sold_to_the_new_customer(self, owner_user, cashier_user, hotel, puffs, pcs):
        from apps.catalog.services import create_product

        roll, _ = create_product(
            owner_user,
            name="Cream Roll",
            category=puffs,
            unit=pcs,
            retail_price=D("20"),
            sold_wholesale=False,
        )
        cart = make_cart(cashier_user, [(roll, 1)])
        with pytest.raises(DomainError) as exc:
            carts.update_cart(cashier_user, cart, customer=hotel)
        assert code_of(exc) == "CART_HAS_UNAVAILABLE_ITEMS"
        assert exc.value.details["items"][0]["code"] == "NOT_SOLD_WHOLESALE"
        cart.refresh_from_db()
        assert cart.customer.is_walk_in  # rolled back

    def test_hold_and_resume(self, cashier_user, egg_puff):
        cart = make_cart(cashier_user, [(egg_puff, 1)])
        carts.update_cart(cashier_user, cart, status="HELD", label="Blue shirt")
        assert Cart.objects.get(pk=cart.pk).status == "HELD"
        carts.add_item(cashier_user, cart, product=egg_puff, quantity=1)  # held carts can change
        carts.update_cart(cashier_user, cart, status="OPEN")
        assert Cart.objects.get(pk=cart.pk).status == "OPEN"

    @pytest.mark.parametrize("status", ["CHECKED_OUT", "DISCARDED"])
    def test_status_can_only_be_open_or_held_by_hand(self, cashier_user, status):
        cart = carts.create_cart(cashier_user)
        with pytest.raises(DomainError) as exc:
            carts.update_cart(cashier_user, cart, status=status)
        assert "status" in exc.value.details

    def test_discarded_cart_is_closed(self, cashier_user, egg_puff):
        cart = make_cart(cashier_user, [(egg_puff, 1)])
        carts.discard_cart(cashier_user, cart)
        for call in (
            lambda: carts.add_item(cashier_user, cart, product=egg_puff, quantity=1),
            lambda: carts.update_cart(cashier_user, cart, label="x"),
            lambda: carts.clear_cart(cashier_user, cart),
            lambda: carts.discard_cart(cashier_user, cart),
        ):
            with pytest.raises(carts.CartClosed):
                call()


class TestVisibilityAndView:
    def test_visible_carts_follow_channel_permissions(self, owner_user, cashier_user, hotel):
        from apps.accounts.services import set_role_permissions

        walk_cart = carts.create_cart(owner_user)
        hotel_cart = carts.create_cart(owner_user, customer=hotel)
        assert set(carts.visible_carts(cashier_user)) == {walk_cart, hotel_cart}
        set_role_permissions(owner_user, "CASHIER", {"sales.wholesale_invoice": False})
        fresh = type(cashier_user).objects.get(pk=cashier_user.pk)
        assert list(carts.visible_carts(fresh)) == [walk_cart]

    def test_view_previews_credit_warnings_for_wholesale_only(
        self, cashier_user, tea_stall, egg_puff
    ):
        wholesale = carts.cart_view(make_cart(cashier_user, [(egg_puff, 1)], customer=tea_stall))
        walk = carts.cart_view(make_cart(cashier_user, [(egg_puff, 1)]))
        assert [w["code"] for w in wholesale.credit_warnings] == ["CREDIT_CASH_CUSTOMER"]
        assert walk.credit_warnings == [] and walk.channel == "RETAIL"


# ===========================================================================
# More rules (edge cases found while checking coverage)
# ===========================================================================
class TestMoreRules:
    def test_adding_again_with_a_discount_updates_the_line_discount(self, owner_user, egg_puff):
        cart = make_cart(owner_user, [(egg_puff, 2)])
        carts.add_item(
            owner_user,
            cart,
            product=egg_puff,
            quantity=1,
            discount_type="PERCENT",
            discount_value="10",
        )
        item = cart.items.get()
        assert (item.quantity, item.discount_type, item.discount_value) == (
            D("3.000"),
            "PERCENT",
            D("10.00"),
        )

    def test_adding_again_without_a_discount_keeps_the_line_discount(self, owner_user, egg_puff):
        cart = make_cart(owner_user, [(egg_puff, 2, "AMOUNT", "1.00")])
        carts.add_item(owner_user, cart, product=egg_puff, quantity=1)
        assert cart.items.get().discount_value == D("1.00")

    def test_cashier_cannot_raise_a_line_discount_above_the_limit(self, cashier_user, egg_puff):
        cart = make_cart(cashier_user, [(egg_puff, 10)])
        item = cart.items.get()
        carts.update_item(
            cashier_user, cart, item, discount_type="AMOUNT", discount_value="3.00"
        )  # 2 %
        with pytest.raises(carts.DiscountAboveLimit):
            carts.update_item(cashier_user, cart, item, discount_value="3.01")
        assert CartItem.objects.get(pk=item.pk).discount_value == D("3.00")  # rolled back

    def test_changing_only_the_quantity_never_trips_the_limit(
        self, owner_user, cashier_user, egg_puff
    ):
        cart = make_cart(
            owner_user, [(egg_puff, 10)], bill_discount_type="AMOUNT", bill_discount_value="10"
        )
        carts.update_item(
            cashier_user, cart, cart.items.get(), quantity=9
        )  # discount % rises; allowed
        assert cart.items.get().quantity == 9

    def test_line_discount_must_be_a_number(self, owner_user, egg_puff):
        cart = make_cart(owner_user, [(egg_puff, 1)])
        with pytest.raises(DomainError) as exc:
            carts.update_item(
                owner_user, cart, cart.items.get(), discount_type="AMOUNT", discount_value="a lot"
            )
        assert "discount_value" in exc.value.details

    def test_switch_to_an_inactive_customer(self, owner_user, cashier_user, hotel, egg_puff):
        from apps.parties.services import set_customer_active

        cart = make_cart(cashier_user, [(egg_puff, 1)])
        set_customer_active(owner_user, hotel, False)
        hotel.refresh_from_db()
        with pytest.raises(DomainError) as exc:
            carts.update_cart(cashier_user, cart, customer=hotel)
        assert code_of(exc) == "CUSTOMER_INACTIVE"

    def test_update_cart_rejects_other_fields_and_saves_note(self, cashier_user):
        cart = carts.create_cart(cashier_user)
        with pytest.raises(DomainError) as exc:
            carts.update_cart(cashier_user, cart, created_by=None)
        assert code_of(exc) == "UNKNOWN_FIELD"
        assert (
            carts.update_cart(cashier_user, cart, note=" Deliver by 5 pm ").note
            == "Deliver by 5 pm"
        )

    def test_without_counter_bill_walk_in_carts_are_hidden(self, owner_user, cashier_user, hotel):
        from apps.accounts.services import set_role_permissions

        carts.create_cart(owner_user)
        hotel_cart = carts.create_cart(owner_user, customer=hotel)
        set_role_permissions(owner_user, "CASHIER", {"sales.counter_bill": False})
        fresh = type(cashier_user).objects.get(pk=cashier_user.pk)
        assert list(carts.visible_carts(fresh)) == [hotel_cart]
