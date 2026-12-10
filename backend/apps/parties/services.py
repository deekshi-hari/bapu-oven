"""
Customer business rules (BACKEND_PLAN.md → PRODUCTS P.4, P.5, P.7).

* One built-in walk-in customer; every other customer is wholesale.
* Credit is "pay the next day" and **never blocks billing**: the credit limit,
  the credit hold and overdue bills only produce warnings (`check_credit`).
  Billing shows them, the cashier acknowledges them, and Billing audits that.

Conventions (same as the other apps): changes run in `transaction.atomic()`
with their audit entry; the actor's permission is checked here
(`customers.manage` for changes); rule violations raise DomainError; soft
problems come back as warnings: `(customer, warnings)`.
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from urllib.parse import unquote

from django.conf import settings
from django.db import transaction
from django.db.models import Q

from apps.accounts.services import require_permission
from apps.audit import actions
from apps.audit.services import diff, log_event, snapshot
from apps.core.errors import DomainError, bad_request, field_errors, full_clean_or_400, make_warning
from apps.core.models import Counter
from apps.core.money import q2, to_decimal

from .models import Customer

MANAGE = "customers.manage"
PROFILE_FIELDS = ("name", "contact_person", "phone", "alt_phone", "address", "notes")
LOCATION_FIELDS = ("latitude", "longitude")
# Accepted on create/update for the map location (CUSTOMER ACCOUNT A.5).
LOCATION_INPUTS = ("latitude", "longitude", "map_link")
CREDIT_FIELDS = ("credit_limit", "credit_hold", "credit_hold_reason")
REASON_MIN, REASON_MAX = 3, 200

# Credit statuses, in priority order (the first that applies is shown).
ON_HOLD, OVERDUE, OVER_LIMIT = "ON_HOLD", "OVERDUE", "OVER_LIMIT"
NEAR_LIMIT, CASH_CUSTOMER, OK = "NEAR_LIMIT", "CASH_CUSTOMER", "OK"
CREDIT_STATUSES = (ON_HOLD, OVERDUE, OVER_LIMIT, NEAR_LIMIT, CASH_CUSTOMER, OK)


# ===========================================================================
# Errors and small helpers
# ===========================================================================
class WalkInCustomer(DomainError):
    """The built-in walk-in customer can't be changed this way."""

    code = "WALK_IN_CUSTOMER"
    status_code = 409
    default_message = "The walk-in customer can't be changed like this."


def _clean_text(value) -> str:
    """Trim text input; None becomes ""."""
    return (value or "").strip()


def normalise_phone(value: str, field_name: str = "phone") -> str:
    """Turn a typed phone number into 10 digits, or "" if empty.

    Spaces, dashes, brackets, a leading +91 / 91 and a leading 0 are removed:
    "+91 98450-12345" → "9845012345", "080 1234 5678" → "8012345678".
    Anything that isn't then exactly 10 digits → 400 INVALID_PHONE.
    """
    digits = re.sub(r"[\s\-().]", "", value or "")
    if not digits:
        return ""
    if digits.startswith("+"):
        digits = digits[1:]
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not (len(digits) == 10 and digits.isdigit()):
        raise bad_request(
            "INVALID_PHONE",
            "Enter a 10-digit phone number.",
            {field_name: ["Enter a 10-digit phone number, e.g. 9845012345."]},
        )
    return digits


# ===========================================================================
# Map location (CUSTOMER ACCOUNT A.5)
# ===========================================================================
LOCATION_STEP = Decimal("0.000001")  # 6 decimals ≈ 10 cm
INDIA_LATITUDE, INDIA_LONGITUDE = (Decimal(6), Decimal(38)), (Decimal(68), Decimal(98))
_NUMBER = r"(-?\d{1,3}(?:\.\d+)?)"
_COMMA = r"[\s+]*,[\s+]*"
# Most precise first: a place pin (!3d…!4d…), then query parameters, then the map
# centre (@lat,lng), then plain "lat, lng" text (what a long-press in Google Maps shows).
_LINK_PATTERNS = [
    re.compile(r"!3d" + _NUMBER + r"!4d" + _NUMBER),
    re.compile(
        r"[?&](?:q|query|ll|center|destination|daddr)=(?:loc:)?" + _NUMBER + _COMMA + _NUMBER
    ),
    re.compile(r"@" + _NUMBER + r"," + _NUMBER),
    re.compile(r"^\s*\(?\s*" + _NUMBER + _COMMA + _NUMBER + r"\s*\)?\s*$"),
]


def _coordinates_from_link(text: str) -> tuple[Decimal, Decimal]:
    """Read latitude and longitude from a pasted Google Maps link or "lat, lng" text.

    Understands links with !3d…!4d…, ?q= / query= / ll= / center= / destination=,
    @lat,lng, and plain "12.971599, 77.594566". Short share links
    (maps.app.goo.gl/…, goo.gl/maps/…) don't contain the coordinates and are
    never opened by the server (the shop PC may be offline): 400
    MAP_LINK_NO_COORDINATES with how to get them.
    """
    decoded = unquote(text or "").strip()
    for pattern in _LINK_PATTERNS:
        match = pattern.search(decoded)
        if match:
            return Decimal(match.group(1)), Decimal(match.group(2))
    raise bad_request(
        "MAP_LINK_NO_COORDINATES",
        "This link doesn't contain the coordinates (short share links like maps.app.goo.gl "
        "don't). In Google Maps, long-press the place and copy the numbers shown "
        "(e.g. 12.971599, 77.594566), or paste the full link from the browser's address bar.",
        {"map_link": ["No coordinates found in this link."]},
    )


def parse_location(*, latitude=None, longitude=None, map_link=None):
    """The map location as (latitude, longitude), rounded to 6 decimals, or
    (None, None) when nothing was given.

    Give **either** `latitude` + `longitude` (e.g. from the phone's "use my
    current location") **or** `map_link` (a pasted Google Maps link or
    "lat, lng" text), not both.
    Errors (400): VALIDATION_ERROR (only one of the two numbers, both kinds of
    input, not a number); INVALID_LOCATION (out of range, or exactly 0, 0: a
    typical "not set" mistake); MAP_LINK_NO_COORDINATES (see above).
    """
    link = (map_link or "").strip()
    if link and (latitude is not None or longitude is not None):
        raise field_errors({"location": ["Send either latitude and longitude, or map_link."]})
    if link:
        lat, lng = _coordinates_from_link(link)
    elif latitude is None and longitude is None:
        return None, None
    elif latitude is None or longitude is None:
        raise field_errors({"location": ["Give both latitude and longitude."]})
    else:
        try:
            lat, lng = Decimal(str(latitude)), Decimal(str(longitude))
        except (InvalidOperation, ValueError) as exc:
            raise field_errors({"location": ["Latitude and longitude must be numbers."]}) from exc
    if not (lat.is_finite() and lng.is_finite()) or not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise bad_request(
            "INVALID_LOCATION",
            "Latitude must be between -90 and 90 and longitude between -180 and 180.",
            {"location": ["Out of range."]},
        )
    if lat == 0 and lng == 0:
        raise bad_request(
            "INVALID_LOCATION",
            "0, 0 is not the customer's location. Pick the place on the map again.",
            {"location": ["0, 0 is not a real location."]},
        )
    return (
        lat.quantize(LOCATION_STEP, rounding=ROUND_HALF_UP),
        lng.quantize(LOCATION_STEP, rounding=ROUND_HALF_UP),
    )


def location_warnings(latitude, longitude) -> list:
    """LOCATION_OUTSIDE_INDIA when the point isn't in India (usually latitude and
    longitude typed the wrong way round). Saved anyway: only a warning."""
    if latitude is None or longitude is None:
        return []
    inside = (
        INDIA_LATITUDE[0] <= latitude <= INDIA_LATITUDE[1]
        and INDIA_LONGITUDE[0] <= longitude <= INDIA_LONGITUDE[1]
    )
    if inside:
        return []
    return [
        make_warning(
            "LOCATION_OUTSIDE_INDIA",
            "This location is outside India. Check that latitude and longitude aren't swapped.",
            latitude=str(latitude),
            longitude=str(longitude),
        )
    ]


def map_url(customer: Customer) -> str | None:
    """Google's official link that opens the customer's location in the Google Maps
    app on a phone or the website on a PC (None without a location)."""
    if customer.latitude is None or customer.longitude is None:
        return None
    return (
        "https://www.google.com/maps/search/?api=1&query="
        f"{customer.latitude:f},{customer.longitude:f}"
    )


def _lock(customer: Customer) -> Customer:
    """Re-read the customer with a row lock inside the current transaction."""
    return Customer.objects.select_for_update().get(pk=customer.pk)


def _ensure_not_walk_in(customer: Customer, message: str | None = None) -> None:
    """409 WALK_IN_CUSTOMER for the built-in walk-in customer."""
    if customer.is_walk_in:
        raise WalkInCustomer(message)


def _ensure_unique_name(name: str, exclude_pk=None) -> None:
    """400 DUPLICATE_NAME if another wholesale customer has this name (ignoring case)."""
    clash = Customer.objects.filter(is_walk_in=False, name__iexact=name)
    if exclude_pk is not None:
        clash = clash.exclude(pk=exclude_pk)
    if clash.exists():
        raise bad_request(
            "DUPLICATE_NAME",
            "A customer with this name already exists.",
            {"name": [f'"{name}" is already used.']},
        )


def _duplicate_phone_warnings(customer: Customer) -> list:
    """POSSIBLE_DUPLICATE warning if another customer has the same phone number.

    Never blocks: family members or staff of the same business may share a phone.
    """
    numbers = {n for n in (customer.phone, customer.alt_phone) if n}
    if not numbers:
        return []
    matches = (
        Customer.objects.filter(is_walk_in=False)
        .exclude(pk=customer.pk)
        .filter(Q(phone__in=numbers) | Q(alt_phone__in=numbers))
    )
    found = [{"id": c.pk, "code": c.code, "name": c.name} for c in matches]
    if not found:
        return []
    return [
        make_warning(
            "POSSIBLE_DUPLICATE",
            "Another customer has the same phone number. Check it isn't the same customer.",
            matches=sorted(found, key=lambda m: m["code"]),
        )
    ]


def _check_reason(reason: str) -> str:
    """A reason for a credit change: required, 3-200 characters."""
    reason = _clean_text(reason)
    if not REASON_MIN <= len(reason) <= REASON_MAX:
        raise field_errors({"reason": [f"Give a reason of {REASON_MIN}-{REASON_MAX} characters."]})
    return reason


# ===========================================================================
# Walk-in customer
# ===========================================================================
def get_walk_in_customer() -> Customer:
    """The built-in anonymous walk-in customer (created by migration, code C0000)."""
    return Customer.objects.get(is_walk_in=True)


# ===========================================================================
# Wholesale customers
# ===========================================================================
@transaction.atomic
def create_customer(
    actor,
    *,
    name: str,
    phone: str,
    contact_person: str = "",
    alt_phone: str = "",
    address: str = "",
    notes: str = "",
    credit_limit=0,
    latitude=None,
    longitude=None,
    map_link=None,
) -> tuple[Customer, list]:
    """Create a wholesale customer; returns (customer, warnings).

    The code (C0001 ...) is given automatically.
    Rules: needs `customers.manage`; name required and unique among wholesale
    customers ignoring case (DUPLICATE_NAME); phone required and normalised to
    10 digits (INVALID_PHONE); **text address required**; **map location
    required**: `latitude` + `longitude` or `map_link` (see `parse_location`);
    credit limit ≥ 0 (0 = normally pays cash).
    Warnings: POSSIBLE_DUPLICATE (same phone as another customer),
    LOCATION_OUTSIDE_INDIA.
    Audit: customer.created (with all values, including the location).
    """
    require_permission(actor, MANAGE)
    lat, lng = parse_location(latitude=latitude, longitude=longitude, map_link=map_link)
    customer = Customer(
        name=_clean_text(name),
        contact_person=_clean_text(contact_person),
        phone=normalise_phone(phone),
        alt_phone=normalise_phone(alt_phone, "alt_phone"),
        address=_clean_text(address),
        notes=_clean_text(notes),
        credit_limit=credit_limit if credit_limit is not None else 0,
        latitude=lat,
        longitude=lng,
        created_by=actor,
    )
    errors = {}
    if not customer.phone:
        errors["phone"] = ["A wholesale customer needs a phone number."]
    if not customer.address:
        errors["address"] = ["A wholesale customer needs an address."]
    if lat is None:
        errors["location"] = [
            "A wholesale customer needs a map location: latitude and longitude, or a "
            "Google Maps link."
        ]
    if customer.credit_limit is not None and to_decimal(customer.credit_limit) < 0:
        errors["credit_limit"] = ["The credit limit can't be negative."]
    if errors:
        raise field_errors(errors)
    if customer.name:
        _ensure_unique_name(customer.name)
    # Taken before validation (it needs a code); rolled back with any failure.
    customer.code = f"C{Counter.next_number('customer'):04d}"
    full_clean_or_400(customer)
    customer.save()
    log_event(
        actions.CUSTOMER_CREATED,
        actor=actor,
        target=customer,
        changes=diff({}, snapshot(customer, (*PROFILE_FIELDS, *LOCATION_FIELDS, "credit_limit"))),
        metadata={"code": customer.code},
    )
    return customer, _duplicate_phone_warnings(customer) + location_warnings(lat, lng)


@transaction.atomic
def update_customer(actor, customer: Customer, **fields) -> tuple[Customer, list]:
    """Edit a customer's name, contact, phones, address, map location or notes;
    returns (customer, warnings).

    The location is changed by sending `latitude` + `longitude` or `map_link`
    (see `parse_location`). Credit settings have their own function.
    Rules: needs `customers.manage`; only PROFILE_FIELDS and LOCATION_INPUTS;
    for the walk-in customer only the display name can change (409
    WALK_IN_CUSTOMER); a wholesale customer's phone, **address and map
    location can't be cleared**; name unique.
    Warnings: POSSIBLE_DUPLICATE when a phone number changed to one already used;
    LOCATION_OUTSIDE_INDIA when the location changed to a point outside India.
    Audit: customer.updated (only if something changed; includes old → new location).
    """
    require_permission(actor, MANAGE)
    unknown = sorted(set(fields) - set(PROFILE_FIELDS) - set(LOCATION_INPUTS))
    if unknown:
        raise bad_request(
            "UNKNOWN_FIELD", "These fields can't be changed here.", {"fields": unknown}
        )
    customer = _lock(customer)
    if customer.is_walk_in and set(fields) - {"name"}:
        raise WalkInCustomer("Only the walk-in customer's display name can be changed.")

    tracked = (*PROFILE_FIELDS, *LOCATION_FIELDS)
    before = snapshot(customer, tracked)
    location_given = set(LOCATION_INPUTS) & set(fields)
    if location_given:
        lat, lng = parse_location(
            latitude=fields.pop("latitude", None),
            longitude=fields.pop("longitude", None),
            map_link=fields.pop("map_link", None),
        )
        if lat is None:
            raise field_errors(
                {"location": ["A wholesale customer's map location can't be removed."]}
            )
        customer.latitude, customer.longitude = lat, lng
    for name, value in fields.items():
        if name == "phone":
            value = normalise_phone(value)
        elif name == "alt_phone":
            value = normalise_phone(value, "alt_phone")
        else:
            value = _clean_text(value)
        setattr(customer, name, value)
    if not customer.is_walk_in:
        errors = {}
        if not customer.phone:
            errors["phone"] = ["A wholesale customer needs a phone number."]
        if not customer.address:
            errors["address"] = ["A wholesale customer needs an address."]
        if errors:
            raise field_errors(errors)
    if customer.name and not customer.is_walk_in:
        _ensure_unique_name(customer.name, exclude_pk=customer.pk)
    full_clean_or_400(customer)

    changes = diff(before, snapshot(customer, tracked))
    warnings = []
    if changes:
        customer.save()
        log_event(actions.CUSTOMER_UPDATED, actor=actor, target=customer, changes=changes)
        if {"phone", "alt_phone"} & set(changes):
            warnings = _duplicate_phone_warnings(customer)
        if set(LOCATION_FIELDS) & set(changes):
            warnings += location_warnings(customer.latitude, customer.longitude)
    return customer, warnings


@transaction.atomic
def update_credit_settings(
    actor,
    customer: Customer,
    *,
    reason: str,
    credit_limit=None,
    credit_hold: bool | None = None,
    credit_hold_reason: str | None = None,
) -> tuple[Customer, list]:
    """Change a wholesale customer's credit limit and/or credit hold; returns
    (customer, warnings). Owner and Manager (`customers.manage`).

    Rules: a `reason` (3-200 characters) is required and kept in the audit log;
    credit limit ≥ 0 with at most 2 decimals; switching the hold **on** needs
    a `credit_hold_reason` (shown to the cashier); switching it off clears it;
    not for the walk-in customer (409 WALK_IN_CUSTOMER).
    These settings only drive warnings; they never block a bill.
    Warnings: LIMIT_BELOW_OUTSTANDING when the new limit is below what the
    customer already owes (allowed).
    Audit: customer.credit_changed (old → new, with the reason), only if
    something changed.
    """
    require_permission(actor, MANAGE)
    reason = _check_reason(reason)
    customer = _lock(customer)
    _ensure_not_walk_in(customer, "The walk-in customer pays at the counter and has no credit.")
    before = snapshot(customer, CREDIT_FIELDS)

    errors = {}
    if credit_limit is not None:
        try:
            limit = to_decimal(credit_limit)
        except Exception:  # noqa: BLE001
            errors["credit_limit"] = ["Enter an amount."]
        else:
            if limit < 0:
                errors["credit_limit"] = ["The credit limit can't be negative."]
            elif limit != q2(limit):
                errors["credit_limit"] = ["Use at most 2 decimals."]
            else:
                customer.credit_limit = limit
    if credit_hold is not None:
        customer.credit_hold = bool(credit_hold)
    if credit_hold_reason is not None:
        customer.credit_hold_reason = _clean_text(credit_hold_reason)
    if customer.credit_hold:
        if not REASON_MIN <= len(customer.credit_hold_reason) <= REASON_MAX:
            errors["credit_hold_reason"] = [
                "Say why the customer is on hold (3-200 characters); the cashier will see it."
            ]
    else:
        customer.credit_hold_reason = ""
    if errors:
        raise field_errors(errors)
    full_clean_or_400(customer)

    changes = diff(before, snapshot(customer, CREDIT_FIELDS))
    warnings = []
    if changes:
        customer.save()
        log_event(
            actions.CUSTOMER_CREDIT_CHANGED,
            actor=actor,
            target=customer,
            changes=changes,
            metadata={"reason": reason},
        )
        if "credit_limit" in changes and customer.credit_limit < customer.outstanding_balance:
            warnings.append(
                make_warning(
                    "LIMIT_BELOW_OUTSTANDING",
                    "The customer already owes more than the new limit.",
                    credit_limit=str(customer.credit_limit),
                    outstanding=str(customer.outstanding_balance),
                )
            )
    return customer, warnings


@transaction.atomic
def set_customer_active(actor, customer: Customer, active: bool) -> Customer:
    """Deactivate or activate a wholesale customer.

    Rules: needs `customers.manage`; never the walk-in customer (409
    WALK_IN_CUSTOMER); a customer who still owes money can't be deactivated
    (409 CUSTOMER_HAS_DUES), so no dues disappear from view. This is an admin
    action, not billing. No change → no audit.
    Audit: customer.deactivated / customer.activated.
    """
    require_permission(actor, MANAGE)
    customer = _lock(customer)
    _ensure_not_walk_in(customer, "The walk-in customer can't be deactivated.")
    if customer.is_active == active:
        return customer
    if not active and customer.outstanding_balance > 0:
        raise DomainError(
            f"This customer still owes ₹{customer.outstanding_balance}. "
            "Collect it before deactivating.",
            code="CUSTOMER_HAS_DUES",
            details={"outstanding": str(customer.outstanding_balance)},
        )
    customer.is_active = active
    customer.save(update_fields=["is_active", "updated_at"])
    log_event(
        actions.CUSTOMER_ACTIVATED if active else actions.CUSTOMER_DEACTIVATED,
        actor=actor,
        target=customer,
        changes={"is_active": [not active, active]},
    )
    return customer


# ===========================================================================
# Credit (warnings only)
# ===========================================================================
@dataclass
class CreditFigures:
    """What a customer owes, as the Billing feature will work it out.

    Until Billing exists there are no bills: outstanding is the cached
    balance (₹0) and nothing is overdue. Tests pass their own figures.
    """

    outstanding: Decimal = Decimal("0.00")
    overdue: Decimal = Decimal("0.00")
    oldest_overdue_date: date | None = None
    overdue_bills: int = 0
    extra: dict = field(default_factory=dict)


def due_date_for(bill_date: date) -> date:
    """When a credit bill must be paid: the next calendar day (CREDIT_DAYS = 1).
    The shop is open every day, so there is no holiday calendar."""
    return bill_date + timedelta(days=settings.CREDIT_DAYS)


def get_credit_figures(customer: Customer) -> CreditFigures:
    """Outstanding and overdue amounts for a customer, from their bills
    (Feature 3): outstanding = the cached `outstanding_balance` (kept in step
    with the bills), overdue = unpaid bills past their due date.
    """
    from apps.sales.services.outstanding import credit_figures_for  # avoids an import loop

    return credit_figures_for(customer)


def credit_status(customer: Customer, figures: CreditFigures | None = None) -> dict:
    """A wholesale customer's credit picture (shown in the API and on the bill screen).

    Returns credit_limit, outstanding, overdue, oldest_overdue_date,
    overdue_bills, available (limit − outstanding, never below 0),
    utilisation_pct, credit_hold, credit_hold_reason, due_days and `status`:
    the first that applies of ON_HOLD, OVERDUE, OVER_LIMIT, NEAR_LIMIT (≥ 80 %),
    CASH_CUSTOMER (limit 0), OK. All statuses are information only.
    The walk-in customer has no credit (409 WALK_IN_CUSTOMER).
    """
    _ensure_not_walk_in(customer, "The walk-in customer has no credit.")
    figures = figures or get_credit_figures(customer)
    limit = q2(customer.credit_limit)
    outstanding = q2(figures.outstanding)
    overdue = q2(figures.overdue)
    near_pct = Decimal(settings.CREDIT_NEAR_LIMIT_PCT)
    utilisation = (outstanding * 100 / limit).quantize(Decimal("0.1")) if limit > 0 else None

    if customer.credit_hold:
        status = ON_HOLD
    elif overdue > 0:
        status = OVERDUE
    elif limit > 0 and outstanding > limit:
        status = OVER_LIMIT
    elif limit > 0 and outstanding * 100 >= limit * near_pct:  # exact, not the rounded %
        status = NEAR_LIMIT
    elif limit == 0:
        status = CASH_CUSTOMER
    else:
        status = OK
    return {
        "status": status,
        "credit_limit": limit,
        "outstanding": outstanding,
        "available": max(Decimal("0.00"), limit - outstanding),
        "utilisation_pct": utilisation,
        "overdue": overdue,
        "oldest_overdue_date": figures.oldest_overdue_date,
        "overdue_bills": figures.overdue_bills,
        "credit_hold": customer.credit_hold,
        "credit_hold_reason": customer.credit_hold_reason,
        "due_days": settings.CREDIT_DAYS,
    }


def _credit_warning(code: str, message: str, acknowledge: bool, **details) -> dict:
    """A credit warning; `requires_acknowledgement` tells Billing whether the
    cashier must tick "acknowledged" before the bill can be saved."""
    warning = make_warning(code, message, **details)
    warning["requires_acknowledgement"] = acknowledge
    return warning


def check_credit(
    customer: Customer, new_unpaid_amount, figures: CreditFigures | None = None
) -> list[dict]:
    """Warnings to show before a wholesale customer takes `new_unpaid_amount` on credit.

    **Never refuses a bill**: it only returns warnings (your rule: the cashier
    decides). Each has `code`, `message`, `details` and `requires_acknowledgement`:
      * CREDIT_ON_HOLD        (acknowledge) hold is on; shows the reason
      * CREDIT_OVERDUE        (acknowledge) earlier bills unpaid past their due date
      * CREDIT_CASH_CUSTOMER  (acknowledge) limit is 0: normally pays cash
      * CREDIT_LIMIT_EXCEEDED (acknowledge) outstanding + this bill > limit
      * CREDIT_NEAR_LIMIT     (information) this bill takes them to ≥ 80 % of the limit
    A fully paid bill (amount 0) gets no warnings. The walk-in customer has no
    credit at all (409 WALK_IN_CUSTOMER): walk-in bills are paid in full.
    """
    _ensure_not_walk_in(customer, "Walk-in bills are paid in full; there is no credit.")
    try:
        amount = q2(new_unpaid_amount)
    except Exception as exc:  # noqa: BLE001
        raise field_errors({"amount": ["Enter an amount."]}) from exc
    if amount < 0:
        raise field_errors({"amount": ["The unpaid amount can't be negative."]})
    if amount == 0:
        return []

    status = credit_status(customer, figures)
    limit, outstanding = status["credit_limit"], status["outstanding"]
    after = outstanding + amount
    warnings = []
    if customer.credit_hold:
        warnings.append(
            _credit_warning(
                "CREDIT_ON_HOLD",
                f"{customer.name} is on credit hold: {customer.credit_hold_reason}",
                True,
                reason=customer.credit_hold_reason,
            )
        )
    if status["overdue"] > 0:
        warnings.append(
            _credit_warning(
                "CREDIT_OVERDUE",
                f"{customer.name} has ₹{status['overdue']} unpaid past its due date "
                f"({status['overdue_bills']} bill(s), oldest {status['oldest_overdue_date']}).",
                True,
                overdue=str(status["overdue"]),
                overdue_bills=status["overdue_bills"],
                oldest_overdue_date=(
                    status["oldest_overdue_date"].isoformat()
                    if status["oldest_overdue_date"]
                    else None
                ),
            )
        )
    if limit == 0:
        warnings.append(
            _credit_warning(
                "CREDIT_CASH_CUSTOMER",
                f"{customer.name} normally pays cash (no credit limit set).",
                True,
                amount=str(amount),
            )
        )
    elif after > limit:
        warnings.append(
            _credit_warning(
                "CREDIT_LIMIT_EXCEEDED",
                f"This bill takes {customer.name} to ₹{after}, over the ₹{limit} limit.",
                True,
                credit_limit=str(limit),
                outstanding=str(outstanding),
                this_bill=str(amount),
                after_bill=str(after),
                over_by=str(after - limit),
            )
        )
    elif after * 100 >= limit * settings.CREDIT_NEAR_LIMIT_PCT:
        warnings.append(
            _credit_warning(
                "CREDIT_NEAR_LIMIT",
                f"After this bill {customer.name} will owe ₹{after} of the ₹{limit} limit.",
                False,
                credit_limit=str(limit),
                after_bill=str(after),
            )
        )
    return warnings
