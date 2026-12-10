"""
Customer serializers (BACKEND_PLAN.md → PRODUCTS P.11).

Serializers only check the *shape* of input and shape the output; every rule
(phone format, unique names, walk-in protection, credit) is in services.py,
which the write serializers call from save(). Each docstring lists the
writable and read-only fields. Write serializers need context={"request": ...}.
"""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.serializers import ActorMixin
from apps.core.serializers import WarningSerializer, WarningsReplyMixin

from . import services
from .models import Customer

MONEY = {"max_digits": 12, "decimal_places": 2}


class CreditStatusSerializer(serializers.Serializer):
    """A wholesale customer's credit picture (P.5). All statuses are information only.

    Writable fields: none.
    Read-only fields (all):
        status             - ON_HOLD / OVERDUE / OVER_LIMIT / NEAR_LIMIT / CASH_CUSTOMER / OK.
        credit_limit, outstanding, available (limit − outstanding, never < 0),
        utilisation_pct    - outstanding as % of the limit (null when the limit is 0),
        overdue, oldest_overdue_date, overdue_bills - unpaid past the due date,
        credit_hold, credit_hold_reason,
        due_days           - credit bills are due this many days after the bill (1).
    """

    status = serializers.ChoiceField(choices=list(services.CREDIT_STATUSES), read_only=True)
    credit_limit = serializers.DecimalField(**MONEY, read_only=True)
    outstanding = serializers.DecimalField(**MONEY, read_only=True)
    available = serializers.DecimalField(**MONEY, read_only=True)
    utilisation_pct = serializers.DecimalField(
        max_digits=7, decimal_places=1, read_only=True, allow_null=True
    )
    overdue = serializers.DecimalField(**MONEY, read_only=True)
    oldest_overdue_date = serializers.DateField(read_only=True, allow_null=True)
    overdue_bills = serializers.IntegerField(read_only=True)
    credit_hold = serializers.BooleanField(read_only=True)
    credit_hold_reason = serializers.CharField(read_only=True)
    due_days = serializers.IntegerField(read_only=True)


class CustomerListSerializer(serializers.ModelSerializer):
    """One row in the customer list (GET customers/).

    Writable fields: none (output only).
    Read-only fields (all): id, code, name, contact_person, phone, address,
        latitude, longitude, map_url (opens the location in Google Maps), credit_limit,
        credit_hold, outstanding_balance, credit_status (the status word; null for
        the walk-in customer), is_walk_in, is_active. The walk-in customer has no
        address or location (null latitude, longitude and map_url).
    """

    credit_status = serializers.SerializerMethodField()
    map_url = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = [
            "id",
            "code",
            "name",
            "contact_person",
            "phone",
            "address",
            "latitude",
            "longitude",
            "map_url",
            "credit_limit",
            "credit_hold",
            "outstanding_balance",
            "credit_status",
            "is_walk_in",
            "is_active",
        ]
        read_only_fields = fields

    def get_credit_status(self, obj) -> str | None:
        """The credit status word, or null for the walk-in customer."""
        return None if obj.is_walk_in else services.credit_status(obj)["status"]

    def get_map_url(self, obj) -> str | None:
        """Google Maps link for the customer's location (null without a location)."""
        return services.map_url(obj)


class CustomerDetailSerializer(CustomerListSerializer):
    """One customer in full (GET customers/{id}/ and the reply to customer changes).

    Writable fields: none (output only).
    Read-only fields (all): everything in CustomerListSerializer, plus alt_phone,
        notes, credit_hold_reason, credit (CreditStatusSerializer; null
        for the walk-in customer), created_at, updated_at.
    """

    credit = serializers.SerializerMethodField()

    class Meta(CustomerListSerializer.Meta):
        fields = [
            *CustomerListSerializer.Meta.fields,
            "alt_phone",
            "notes",
            "credit_hold_reason",
            "credit",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    @extend_schema_field(CreditStatusSerializer(allow_null=True))
    def get_credit(self, obj):
        """Full credit status, or null for the walk-in customer."""
        if obj.is_walk_in:
            return None
        return CreditStatusSerializer(services.credit_status(obj)).data


@extend_schema_field({"type": "number", "example": 12.975526})
class CoordinateField(serializers.DecimalField):
    """A latitude or longitude as typed or read from a phone's GPS: a JSON number
    or text, any number of decimals (the service checks the range and rounds to 6)."""

    def __init__(self, **kwargs):
        super().__init__(max_digits=None, decimal_places=None, **kwargs)


class LocationInputMixin(serializers.Serializer):
    """The map location inputs (CUSTOMER ACCOUNT A.5): send **either**
    `latitude` + `longitude` (e.g. the phone's GPS; any number of decimals,
    rounded to 6) **or** `map_link` (a pasted Google Maps link or "lat, lng" text).
    The service checks ranges and reads the link (services.parse_location)."""

    latitude = CoordinateField(
        required=False, allow_null=True,
        help_text="-90 to 90, e.g. 12.975526 (a number or text). Send with longitude, "
        "or send map_link instead.",
    )  # fmt: skip
    longitude = CoordinateField(
        required=False, allow_null=True, help_text="-180 to 180, e.g. 77.606934."
    )  # fmt: skip
    map_link = serializers.CharField(
        max_length=2000, required=False, allow_blank=True,
        help_text='A Google Maps link containing the coordinates (address bar link, "@lat,lng", '
        '"?q=lat,lng", "!3d…!4d…") or "12.975526, 77.606934". Short maps.app.goo.gl links '
        "don't contain them (400 MAP_LINK_NO_COORDINATES).",
    )  # fmt: skip


class CustomerCreateSerializer(
    WarningsReplyMixin, ActorMixin, LocationInputMixin, serializers.Serializer
):
    """POST customers/: create a wholesale customer.

    Writable fields: name (unique ignoring case), phone (required; 10 digits, +91
        and spaces removed), address (required text address), the **map location**
        (required: latitude + longitude, or map_link; see LocationInputMixin),
        contact_person, alt_phone, notes, credit_limit (default 0 = normally pays cash).
    Read-only fields: code (automatic), is_walk_in, outstanding_balance,
        credit_hold (use the credit endpoint), is_active, map_url, and everything else
        in the reply (CustomerDetailSerializer + `warnings`, e.g. POSSIBLE_DUPLICATE,
        LOCATION_OUTSIDE_INDIA).
    """

    reply_serializer_class = CustomerDetailSerializer

    name = serializers.CharField(max_length=120)
    phone = serializers.CharField(max_length=20)
    address = serializers.CharField(allow_blank=True)
    contact_person = serializers.CharField(max_length=80, allow_blank=True, default="")
    alt_phone = serializers.CharField(max_length=20, allow_blank=True, default="")
    notes = serializers.CharField(allow_blank=True, default="")
    credit_limit = serializers.DecimalField(**MONEY, min_value=0, default=0)

    def create(self, validated_data):
        """Create through the service and keep its warnings for the reply."""
        customer, self.warnings = services.create_customer(self.actor, **validated_data)
        return customer


class CustomerUpdateSerializer(
    WarningsReplyMixin, ActorMixin, LocationInputMixin, serializers.Serializer
):
    """PATCH customers/{id}/: edit a customer's details. Send only what changes.

    Writable fields (all optional): name, contact_person, phone, alt_phone,
        address, notes, and a new map location (latitude + longitude, or map_link).
        A wholesale customer's phone, address and location can't be cleared.
        For the walk-in customer only `name`.
    Read-only fields: code, is_walk_in, outstanding_balance, is_active, and the
        credit settings (credit_limit, credit_hold, credit_hold_reason: use
        PATCH customers/{id}/credit/), plus everything in the reply.
    """

    reply_serializer_class = CustomerDetailSerializer

    name = serializers.CharField(max_length=120, required=False)
    contact_person = serializers.CharField(max_length=80, allow_blank=True, required=False)
    phone = serializers.CharField(max_length=20, allow_blank=True, required=False)
    alt_phone = serializers.CharField(max_length=20, allow_blank=True, required=False)
    address = serializers.CharField(allow_blank=True, required=False)
    notes = serializers.CharField(allow_blank=True, required=False)

    def update(self, instance, validated_data):
        """Update through the service and keep its warnings for the reply."""
        customer, self.warnings = services.update_customer(self.actor, instance, **validated_data)
        return customer


class CustomerActivationReplySerializer(WarningsReplyMixin, serializers.Serializer):
    """Reply to POST customers/{id}/deactivate/ and activate/.

    Writable fields: none. Read-only fields: the customer (CustomerDetailSerializer)
    plus an empty `warnings` list.
    """

    reply_serializer_class = CustomerDetailSerializer


class CreditSettingsSerializer(ActorMixin, serializers.Serializer):
    """PATCH customers/{id}/credit/: change the credit limit and/or hold (Owner, Manager).

    Writable fields:
        reason             - required, 3-200 characters; kept in the audit log.
        credit_limit       - optional, ≥ 0 (0 = normally pays cash).
        credit_hold        - optional; true shows a warning on every credit bill.
        credit_hold_reason - required when switching the hold on (shown to the cashier).
    Read-only fields (reply): the credit status (CreditStatusSerializer) plus
        `warnings` (e.g. LIMIT_BELOW_OUTSTANDING).
    These settings only drive warnings; they never block a bill.
    """

    reason = serializers.CharField(max_length=200)
    credit_limit = serializers.DecimalField(**MONEY, min_value=0, required=False)
    credit_hold = serializers.BooleanField(required=False)
    credit_hold_reason = serializers.CharField(max_length=200, allow_blank=True, required=False)

    def update(self, instance, validated_data):
        """Change the settings through the service; keep its warnings for the reply."""
        customer, self.warnings = services.update_credit_settings(
            self.actor, instance, **validated_data
        )
        return customer

    def to_representation(self, instance):
        """The customer's credit status after the change, plus `warnings`."""
        data = CreditStatusSerializer(services.credit_status(instance)).data
        data["warnings"] = WarningSerializer(getattr(self, "warnings", []), many=True).data
        return data
