"""apps/parties/services.py: customer rules and one-day credit that only ever warns
(BACKEND_PLAN.md → PRODUCTS P.5, P.13)."""

from datetime import date
from decimal import Decimal as D

import pytest

from apps.accounts.services import PermissionDeniedError
from apps.audit import actions
from apps.audit.models import AuditLog
from apps.core.errors import DomainError
from apps.parties import services
from apps.parties.models import Customer
from apps.parties.services import CreditFigures
from tests.apps.parties.conftest import PLACE, STALL_PLACE

pytestmark = pytest.mark.django_db


def audit(action):
    return AuditLog.objects.filter(action=action)


def codes(warnings):
    return [w["code"] for w in warnings]


# ===========================================================================
# Phone numbers
# ===========================================================================
@pytest.mark.parametrize(
    "typed,stored",
    [
        ("9845012345", "9845012345"),
        ("+91 98450 12345", "9845012345"),
        ("91-9845012345", "9845012345"),
        ("09845012345", "9845012345"),
        ("080 1234 5678", "8012345678"),
        ("(080) 12345678", "8012345678"),
        ("", ""),
    ],
)
def test_phone_normalisation(typed, stored):
    assert services.normalise_phone(typed) == stored


@pytest.mark.parametrize("typed", ["12345", "98450123456789", "98450abcde"])
def test_invalid_phones(typed):
    with pytest.raises(DomainError) as exc:
        services.normalise_phone(typed)
    assert exc.value.code == "INVALID_PHONE"


# ===========================================================================
# Create / update / activate
# ===========================================================================
class TestCustomers:
    def test_create(self, owner_user):
        customer, warnings = services.create_customer(
            owner_user,
            name=" Hotel Sagar ",
            phone="+91 98450 12345",
            credit_limit=D("5000"),
            address=" 12 MG Road, Bengaluru ",
            latitude="12.975526",
            longitude="77.606934",
        )
        assert (customer.code, customer.name, customer.phone, customer.address) == (
            "C0001",
            "Hotel Sagar",
            "9845012345",
            "12 MG Road, Bengaluru",
        )
        assert (customer.latitude, customer.longitude) == (D("12.975526"), D("77.606934"))
        assert warnings == []
        entry = audit(actions.CUSTOMER_CREATED).get()
        assert entry.changes["credit_limit"] == [None, "5000"] and entry.metadata == {
            "code": "C0001"
        }
        assert entry.changes["latitude"] == [None, "12.975526"]
        assert entry.changes["longitude"] == [None, "77.606934"]

    def test_codes_count_up_without_gaps(self, owner_user, hotel):
        with pytest.raises(DomainError):
            services.create_customer(owner_user, name="hotel sagar", phone="9000000000", **PLACE)
        second, _ = services.create_customer(
            owner_user, name="Tea Stall", phone="9000000000", **STALL_PLACE
        )
        assert second.code == "C0002"

    @pytest.mark.parametrize(
        "kwargs,code,field",
        [
            ({"phone": ""}, "VALIDATION_ERROR", "phone"),
            ({"phone": "123"}, "INVALID_PHONE", "phone"),
            ({"name": "HOTEL SAGAR"}, "DUPLICATE_NAME", "name"),
            ({"name": ""}, "VALIDATION_ERROR", "name"),
            ({"credit_limit": D("-1")}, "VALIDATION_ERROR", "credit_limit"),
            ({"address": ""}, "VALIDATION_ERROR", "address"),
            ({"address": "   "}, "VALIDATION_ERROR", "address"),
            ({"latitude": None, "longitude": None}, "VALIDATION_ERROR", "location"),
            ({"longitude": None}, "VALIDATION_ERROR", "location"),
            ({"latitude": "0", "longitude": "0"}, "INVALID_LOCATION", "location"),
        ],
    )
    def test_create_rules(self, owner_user, hotel, kwargs, code, field):
        args = {"name": "New Hotel", "phone": "9000000000", **PLACE, **kwargs}
        with pytest.raises(DomainError) as exc:
            services.create_customer(owner_user, **args)
        assert exc.value.code == code and field in exc.value.details

    def test_same_phone_is_only_a_warning(self, owner_user, hotel):
        customer, warnings = services.create_customer(
            owner_user, name="Sagar Bakery", phone="09845012345", **STALL_PLACE
        )
        assert codes(warnings) == ["POSSIBLE_DUPLICATE"]
        assert warnings[0]["details"]["matches"] == [
            {"id": hotel.pk, "code": "C0001", "name": "Hotel Sagar"}
        ]
        assert customer.pk

    def test_update(self, owner_user, hotel):
        customer, warnings = services.update_customer(
            owner_user, hotel, address=" 14 MG Road ", phone="9000000001"
        )
        assert (customer.address, customer.phone, warnings) == ("14 MG Road", "9000000001", [])
        assert audit(actions.CUSTOMER_UPDATED).get().changes == {
            "address": ["12 MG Road, Bengaluru", "14 MG Road"],
            "phone": ["9845012345", "9000000001"],
        }

    def test_update_without_changes_is_not_audited(self, owner_user, hotel):
        services.update_customer(owner_user, hotel, name="Hotel Sagar")
        assert not audit(actions.CUSTOMER_UPDATED).exists()

    def test_phone_change_to_a_used_number_warns(self, owner_user, hotel, tea_stall):
        _, warnings = services.update_customer(owner_user, tea_stall, alt_phone="9845012345")
        assert codes(warnings) == ["POSSIBLE_DUPLICATE"]

    @pytest.mark.parametrize(
        "fields,code",
        [
            ({"credit_limit": 1}, "UNKNOWN_FIELD"),
            ({"phone": ""}, "VALIDATION_ERROR"),
            ({"address": " "}, "VALIDATION_ERROR"),
            ({"latitude": None, "longitude": None}, "VALIDATION_ERROR"),
            ({"map_link": ""}, "VALIDATION_ERROR"),
        ],
    )
    def test_update_rules(self, owner_user, hotel, fields, code):
        with pytest.raises(DomainError) as exc:
            services.update_customer(owner_user, hotel, **fields)
        assert exc.value.code == code

    def test_walk_in_only_name_can_change(self, owner_user, walk_in):
        customer, _ = services.update_customer(owner_user, walk_in, name="Counter Customer")
        assert customer.name == "Counter Customer"
        with pytest.raises(DomainError) as exc:
            services.update_customer(owner_user, walk_in, phone="9845012345")
        assert exc.value.code == "WALK_IN_CUSTOMER"

    def test_deactivate_and_activate(self, owner_user, hotel):
        assert services.set_customer_active(owner_user, hotel, False).is_active is False
        assert services.set_customer_active(owner_user, hotel, True).is_active is True
        assert (
            audit(actions.CUSTOMER_DEACTIVATED).count()
            == audit(actions.CUSTOMER_ACTIVATED).count()
            == 1
        )

    def test_cannot_deactivate_with_dues(self, owner_user, hotel):
        Customer.objects.filter(pk=hotel.pk).update(outstanding_balance=D("1200"))
        with pytest.raises(DomainError) as exc:
            services.set_customer_active(owner_user, hotel, False)
        assert exc.value.code == "CUSTOMER_HAS_DUES" and exc.value.details == {
            "outstanding": "1200.00"
        }

    def test_walk_in_cannot_be_deactivated(self, owner_user, walk_in):
        with pytest.raises(DomainError) as exc:
            services.set_customer_active(owner_user, walk_in, False)
        assert exc.value.code == "WALK_IN_CUSTOMER"

    @pytest.mark.parametrize("role", ["cashier_user", "employee_user"])
    def test_needs_customers_manage(self, request, role):
        with pytest.raises(PermissionDeniedError):
            services.create_customer(
                request.getfixturevalue(role), name="X", phone="9000000000", **PLACE
            )


# ===========================================================================
# Credit settings (Owner and Manager)
# ===========================================================================
class TestCreditSettings:
    @pytest.mark.parametrize("role", ["owner_user", "manager_user"])
    def test_owner_and_manager_change_the_limit(self, request, hotel, role):
        actor = request.getfixturevalue(role)
        customer, warnings = services.update_credit_settings(
            actor, hotel, credit_limit=D("8000"), reason="Wedding season orders"
        )
        assert customer.credit_limit == D("8000") and warnings == []
        entry = audit(actions.CUSTOMER_CREDIT_CHANGED).get()
        assert entry.changes == {"credit_limit": ["5000.00", "8000"]}
        assert entry.metadata == {"reason": "Wedding season orders"} and entry.actor == actor

    def test_cashier_cannot(self, cashier_user, hotel):
        with pytest.raises(PermissionDeniedError):
            services.update_credit_settings(
                cashier_user, hotel, credit_limit=D("1"), reason="why not"
            )

    def test_hold_needs_a_reason_shown_to_the_cashier(self, owner_user, hotel):
        with pytest.raises(DomainError) as exc:
            services.update_credit_settings(
                owner_user, hotel, credit_hold=True, reason="late payer"
            )
        assert "credit_hold_reason" in exc.value.details
        customer, _ = services.update_credit_settings(
            owner_user,
            hotel,
            credit_hold=True,
            credit_hold_reason="Paid late twice",
            reason="late payer",
        )
        assert customer.credit_hold and customer.credit_hold_reason == "Paid late twice"

    def test_releasing_the_hold_clears_its_reason(self, owner_user, hotel):
        services.update_credit_settings(
            owner_user, hotel, credit_hold=True, credit_hold_reason="Late", reason="x x"
        )
        customer, _ = services.update_credit_settings(
            owner_user, hotel, credit_hold=False, reason="Paid up"
        )
        assert (customer.credit_hold, customer.credit_hold_reason) == (False, "")

    @pytest.mark.parametrize(
        "kwargs,field",
        [
            ({"reason": "", "credit_limit": D("1")}, "reason"),
            ({"reason": "fine", "credit_limit": D("-5")}, "credit_limit"),
            ({"reason": "fine", "credit_limit": D("1.005")}, "credit_limit"),
        ],
    )
    def test_rules(self, owner_user, hotel, kwargs, field):
        with pytest.raises(DomainError) as exc:
            services.update_credit_settings(owner_user, hotel, **kwargs)
        assert field in exc.value.details

    def test_limit_below_outstanding_only_warns(self, owner_user, hotel):
        Customer.objects.filter(pk=hotel.pk).update(outstanding_balance=D("3000"))
        customer, warnings = services.update_credit_settings(
            owner_user, hotel, credit_limit=D("2000"), reason="cut"
        )
        assert customer.credit_limit == D("2000") and codes(warnings) == ["LIMIT_BELOW_OUTSTANDING"]

    def test_no_change_no_audit(self, owner_user, hotel):
        services.update_credit_settings(owner_user, hotel, credit_limit=D("5000"), reason="same")
        assert not audit(actions.CUSTOMER_CREDIT_CHANGED).exists()

    def test_walk_in_has_no_credit(self, owner_user, walk_in):
        with pytest.raises(DomainError) as exc:
            services.update_credit_settings(
                owner_user, walk_in, credit_limit=D("100"), reason="why"
            )
        assert exc.value.code == "WALK_IN_CUSTOMER"


# ===========================================================================
# Credit status and the credit check (warnings only)
# ===========================================================================
def figures(outstanding="0", overdue="0", bills=0, oldest=None):
    return CreditFigures(
        outstanding=D(outstanding),
        overdue=D(overdue),
        overdue_bills=bills,
        oldest_overdue_date=oldest,
    )


class TestCreditStatus:
    @pytest.mark.parametrize(
        "limit,hold,fig,status",
        [
            ("5000", False, figures(), "OK"),
            ("5000", False, figures("3999"), "OK"),
            ("5000", False, figures("4000"), "NEAR_LIMIT"),
            ("5000", False, figures("5000.01"), "OVER_LIMIT"),
            ("5000", False, figures("100", "100", 1, date(2025, 6, 1)), "OVERDUE"),
            ("5000", True, figures("9000", "500", 1), "ON_HOLD"),
            ("0", False, figures(), "CASH_CUSTOMER"),
        ],
    )
    def test_statuses(self, hotel, limit, hold, fig, status):
        hotel.credit_limit, hotel.credit_hold = D(limit), hold
        assert services.credit_status(hotel, fig)["status"] == status

    def test_figures(self, hotel):
        result = services.credit_status(hotel, figures("4200"))
        assert (result["available"], result["utilisation_pct"], result["due_days"]) == (
            D("800.00"),
            D("84.0"),
            1,
        )
        hotel.credit_limit = D("0")
        assert services.credit_status(hotel)["utilisation_pct"] is None

    def test_until_billing_exists_nothing_is_owed(self, hotel):
        result = services.credit_status(hotel)
        assert (result["outstanding"], result["overdue"], result["status"]) == (
            D("0.00"),
            D("0.00"),
            "OK",
        )

    def test_due_next_day(self):
        assert services.due_date_for(date(2025, 6, 30)) == date(2025, 7, 1)


class TestCheckCredit:
    def test_within_limit_no_warnings(self, hotel):
        assert services.check_credit(hotel, D("1000")) == []

    def test_exactly_at_the_limit_is_near_limit_information_only(self, hotel):
        warnings = services.check_credit(hotel, D("5000.00"))
        assert codes(warnings) == ["CREDIT_NEAR_LIMIT"]
        assert warnings[0]["requires_acknowledgement"] is False

    def test_one_paisa_over_the_limit_warns(self, hotel):
        warnings = services.check_credit(hotel, D("5000.01"))
        assert codes(warnings) == ["CREDIT_LIMIT_EXCEEDED"]
        assert warnings[0]["requires_acknowledgement"] is True
        assert warnings[0]["details"]["over_by"] == "0.01"

    def test_outstanding_counts_towards_the_limit(self, hotel):
        warnings = services.check_credit(hotel, D("900"), figures("4200"))
        assert codes(warnings) == ["CREDIT_LIMIT_EXCEEDED"]
        assert warnings[0]["details"]["after_bill"] == "5100.00"

    def test_overdue_warns(self, hotel):
        warnings = services.check_credit(
            hotel, D("100"), figures("300", "300", 2, date(2025, 6, 1))
        )
        assert codes(warnings) == ["CREDIT_OVERDUE"]
        assert warnings[0]["details"] == {
            "overdue": "300.00",
            "overdue_bills": 2,
            "oldest_overdue_date": "2025-06-01",
        }

    def test_cash_customer_warns(self, tea_stall):
        assert codes(services.check_credit(tea_stall, D("50"))) == ["CREDIT_CASH_CUSTOMER"]

    def test_everything_at_once_still_only_warns(self, owner_user, hotel):
        services.update_credit_settings(
            owner_user, hotel, credit_hold=True, credit_hold_reason="Late", reason="late"
        )
        hotel.refresh_from_db()
        warnings = services.check_credit(
            hotel, D("9000"), figures("1000", "1000", 1, date(2025, 6, 1))
        )
        assert codes(warnings) == ["CREDIT_ON_HOLD", "CREDIT_OVERDUE", "CREDIT_LIMIT_EXCEEDED"]
        assert all(w["requires_acknowledgement"] for w in warnings)

    @pytest.mark.parametrize("amount", ["0", "0.00"])
    def test_fully_paid_bill_needs_no_check(self, hotel, amount):
        assert services.check_credit(hotel, D(amount), figures("99999", "99999", 5)) == []

    def test_negative_amount_is_a_mistake(self, hotel):
        with pytest.raises(DomainError):
            services.check_credit(hotel, D("-1"))

    def test_walk_in_has_no_credit(self, walk_in):
        with pytest.raises(DomainError) as exc:
            services.check_credit(walk_in, D("10"))
        assert exc.value.code == "WALK_IN_CUSTOMER"

    @pytest.mark.parametrize("hold", [True, False])
    @pytest.mark.parametrize("limit", ["0", "100", "5000"])
    @pytest.mark.parametrize("outstanding,overdue", [("0", "0"), ("6000", "6000"), ("90", "0")])
    def test_never_refuses_a_bill(self, hotel, hold, limit, outstanding, overdue):
        """The shop's rule: credit never blocks billing, whatever the situation."""
        hotel.credit_limit, hotel.credit_hold = D(limit), hold
        hotel.credit_hold_reason = "x" if hold else ""
        result = services.check_credit(hotel, D("1000"), figures(outstanding, overdue, 1))
        assert isinstance(result, list)


# ===========================================================================
# Map location (CUSTOMER ACCOUNT A.5)
# ===========================================================================
class TestParseLocation:
    @pytest.mark.parametrize(
        "link,expected",
        [
            # Address-bar link while looking at the map: @lat,lng,zoom.
            ("https://www.google.com/maps/@12.9715987,77.5945627,17z", ("12.971599", "77.594563")),
            # Place link: the pin's own coordinates (!3d…!4d…) win over the map centre (@…).
            (
                "https://www.google.com/maps/place/Hotel+Sagar/@12.97,77.59,17z/data="
                "!3m1!4b1!4m6!3m5!1s0x0:0x0!8m2!3d12.9755264!4d77.6069344",
                ("12.975526", "77.606934"),
            ),
            ("https://maps.google.com/?q=12.975526,77.606934", ("12.975526", "77.606934")),
            (
                "https://www.google.com/maps/search/?api=1&query=12.975526%2C77.606934",
                ("12.975526", "77.606934"),
            ),  # fmt: skip
            ("https://maps.google.com/maps?ll=12.3086,76.6531&z=16", ("12.308600", "76.653100")),
            ("https://www.google.com/maps/dir/?api=1&destination=12.30,76.65", ("12.3", "76.65")),
            ("https://maps.google.com/?q=loc:12.975526+77.606934", None),  # no comma: not read
            # What Google Maps shows on a long-press, pasted as text.
            ("12.975526, 77.606934", ("12.975526", "77.606934")),
            (" (12.975526,77.606934) ", ("12.975526", "77.606934")),
            ("-33.8688, 151.2093", ("-33.8688", "151.2093")),
        ],
    )
    def test_links_and_text(self, link, expected):
        if expected is None:
            with pytest.raises(DomainError) as exc:
                services.parse_location(map_link=link)
            assert exc.value.code == "MAP_LINK_NO_COORDINATES"
            return
        assert services.parse_location(map_link=link) == (D(expected[0]), D(expected[1]))

    @pytest.mark.parametrize(
        "link",
        [
            "https://maps.app.goo.gl/AbCdEf123",
            "https://goo.gl/maps/xyz",
            "https://www.google.com/maps/place/MG+Road,+Bengaluru",
            "Hotel Sagar, MG Road",
        ],
    )
    def test_links_without_coordinates(self, link):
        with pytest.raises(DomainError) as exc:
            services.parse_location(map_link=link)
        assert exc.value.code == "MAP_LINK_NO_COORDINATES" and "map_link" in exc.value.details
        assert "long-press" in exc.value.message

    def test_numbers_are_rounded_to_6_decimals(self):
        lat, lng = services.parse_location(latitude=12.97159876543, longitude="77.5945625")
        assert (lat, lng) == (D("12.971599"), D("77.594563"))
        assert lat.as_tuple().exponent == -6

    def test_nothing_given(self):
        assert services.parse_location() == (None, None)
        assert services.parse_location(map_link="  ") == (None, None)

    @pytest.mark.parametrize(
        "kwargs,code",
        [
            ({"latitude": "12.9"}, "VALIDATION_ERROR"),
            ({"longitude": "77.6"}, "VALIDATION_ERROR"),
            ({"latitude": "abc", "longitude": "77.6"}, "VALIDATION_ERROR"),
            (
                {"latitude": "12.9", "longitude": "77.6", "map_link": "12.9, 77.6"},
                "VALIDATION_ERROR",
            ),
            ({"latitude": "90.000001", "longitude": "77.6"}, "INVALID_LOCATION"),
            ({"latitude": "12.9", "longitude": "-180.5"}, "INVALID_LOCATION"),
            ({"latitude": "NaN", "longitude": "77.6"}, "INVALID_LOCATION"),
            ({"latitude": 0, "longitude": 0}, "INVALID_LOCATION"),
            ({"map_link": "https://www.google.com/maps/@0,0,3z"}, "INVALID_LOCATION"),
            ({"map_link": "95.1, 77.6"}, "INVALID_LOCATION"),
        ],
    )
    def test_refused(self, kwargs, code):
        with pytest.raises(DomainError) as exc:
            services.parse_location(**kwargs)
        assert exc.value.code == code and "location" in exc.value.details

    def test_edges_of_the_range_are_allowed(self):
        assert services.parse_location(latitude=-90, longitude=180) == (D(-90), D(180))

    @pytest.mark.parametrize(
        "lat,lng,warned",
        [
            ("12.975526", "77.606934", False),  # Bengaluru
            ("34.083656", "74.797371", False),  # Srinagar
            ("8.088306", "77.538451", False),  # Kanyakumari
            ("77.606934", "12.975526", True),  # swapped
            ("51.507351", "-0.127758", True),  # London
        ],
    )
    def test_outside_india_is_only_a_warning(self, lat, lng, warned):
        warnings = services.location_warnings(D(lat), D(lng))
        assert codes(warnings) == (["LOCATION_OUTSIDE_INDIA"] if warned else [])
        assert services.location_warnings(None, None) == []

    def test_map_url(self, hotel, walk_in):
        assert services.map_url(hotel) == (
            "https://www.google.com/maps/search/?api=1&query=12.975526,77.606934"
        )
        assert services.map_url(walk_in) is None


class TestCustomerLocation:
    def test_create_with_a_link(self, owner_user):
        customer, warnings = services.create_customer(
            owner_user,
            name="Tea Stall",
            phone="9900011122",
            address="Bus stand",
            map_link="https://www.google.com/maps/@12.308603,76.653155,17z",
        )
        assert (customer.latitude, customer.longitude, warnings) == (
            D("12.308603"),
            D("76.653155"),
            [],
        )

    def test_create_outside_india_saves_with_a_warning(self, owner_user):
        customer, warnings = services.create_customer(
            owner_user,
            name="Swapped",
            phone="9900011122",
            address="Bus stand",
            latitude="76.653155",
            longitude="12.308603",
        )
        assert customer.pk and codes(warnings) == ["LOCATION_OUTSIDE_INDIA"]

    def test_create_refuses_a_short_link(self, owner_user):
        with pytest.raises(DomainError) as exc:
            services.create_customer(
                owner_user,
                name="Tea Stall",
                phone="9900011122",
                address="Bus stand",
                map_link="https://maps.app.goo.gl/AbCdEf123",
            )
        assert exc.value.code == "MAP_LINK_NO_COORDINATES"
        assert not Customer.objects.filter(name="Tea Stall").exists()

    def test_move_the_location_is_audited(self, owner_user, hotel):
        customer, warnings = services.update_customer(
            owner_user, hotel, map_link="12.9760000, 77.6070004"
        )
        assert (customer.latitude, customer.longitude, warnings) == (
            D("12.976000"),
            D("77.607000"),
            [],
        )
        assert audit(actions.CUSTOMER_UPDATED).get().changes == {
            "latitude": ["12.975526", "12.976000"],
            "longitude": ["77.606934", "77.607000"],
        }

    def test_same_location_again_changes_nothing(self, owner_user, hotel):
        _, warnings = services.update_customer(
            owner_user, hotel, latitude=D("12.9755261"), longitude=D("77.6069339")
        )
        assert warnings == [] and not audit(actions.CUSTOMER_UPDATED).exists()

    def test_moving_outside_india_warns(self, owner_user, hotel):
        _, warnings = services.update_customer(
            owner_user, hotel, latitude="77.606934", longitude="12.975526"
        )
        assert codes(warnings) == ["LOCATION_OUTSIDE_INDIA"]

    def test_other_edits_keep_the_location_and_do_not_warn_about_it(self, owner_user):
        far, _ = services.create_customer(
            owner_user, name="Far", phone="9000000001", address="x", latitude=1, longitude=1
        )
        customer, warnings = services.update_customer(owner_user, far, notes="Calls first")
        assert warnings == [] and (customer.latitude, customer.longitude) == (D(1), D(1))

    def test_walk_in_has_no_location_and_cannot_get_one(self, owner_user, walk_in):
        assert (walk_in.address, walk_in.latitude, walk_in.longitude) == ("", None, None)
        with pytest.raises(DomainError) as exc:
            services.update_customer(owner_user, walk_in, **PLACE)
        assert exc.value.code == "WALK_IN_CUSTOMER"
