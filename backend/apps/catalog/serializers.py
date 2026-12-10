"""
Catalogue serializers (BACKEND_PLAN.md → PRODUCTS P.11).

Serializers only check the *shape* of input (types, lengths, decimals) and
shape the output; every business rule is in services.py, which the write
serializers call from save(). Each docstring lists:
  * Writable fields  - accepted in the request body;
  * Read-only fields - only in the response (ignored if a client sends them).
Write serializers need context={"request": request}: the actor is request.user.
"""

from rest_framework import serializers

from apps.accounts.serializers import ActorMixin
from apps.core.serializers import WarningsReplyMixin

from . import services
from .models import Category, Product, Unit

PRICE = {"max_digits": 12, "decimal_places": 2, "min_value": 0}
WEIGHT = {"max_digits": 14, "decimal_places": 3}


# ===========================================================================
# Units
# ===========================================================================
class UnitSerializer(serializers.ModelSerializer):
    """A unit of sale (GET catalog/units/, and the reply to unit changes).

    Writable fields: none (output only).
    Read-only fields (all): id, code, name, symbol, allow_decimal, decimal_places,
        is_active, product_count (products using it), created_at, updated_at.
    """

    product_count = serializers.SerializerMethodField()

    class Meta:
        model = Unit
        fields = [
            "id",
            "code",
            "name",
            "symbol",
            "allow_decimal",
            "decimal_places",
            "is_active",
            "product_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_product_count(self, obj) -> int:
        """Number of products (active or not) using the unit."""
        count = getattr(obj, "product_count", None)
        return count if count is not None else obj.products.count()


class UnitCreateSerializer(ActorMixin, serializers.Serializer):
    """POST catalog/units/: create a unit.

    Writable fields: code (1-10 of A-Z 0-9 _, upper-cased, unique), name, symbol,
        allow_decimal (default false), decimal_places (0-3; 0 for whole units).
    Read-only fields: everything in the reply (UnitSerializer), e.g. id, is_active.
    """

    code = serializers.CharField(max_length=10)
    name = serializers.CharField(max_length=40)
    symbol = serializers.CharField(max_length=10)
    allow_decimal = serializers.BooleanField(default=False)
    decimal_places = serializers.IntegerField(min_value=0, max_value=3, default=0)

    def create(self, validated_data):
        """Create through the service."""
        return services.create_unit(self.actor, **validated_data)

    def to_representation(self, instance):
        """Reply with the unit (UnitSerializer)."""
        return UnitSerializer(instance, context=self.context).data


class UnitUpdateSerializer(ActorMixin, serializers.Serializer):
    """PATCH catalog/units/{id}/: edit a unit. Send only what changes.

    Writable fields (all optional): name, symbol, allow_decimal, decimal_places
        (the decimal rules are locked once products use the unit).
    Read-only fields: code (fixed once created), is_active (use deactivate/activate),
        and everything else in the reply (UnitSerializer).
    """

    name = serializers.CharField(max_length=40, required=False)
    symbol = serializers.CharField(max_length=10, required=False)
    allow_decimal = serializers.BooleanField(required=False)
    decimal_places = serializers.IntegerField(min_value=0, max_value=3, required=False)

    def update(self, instance, validated_data):
        """Update through the service."""
        return services.update_unit(self.actor, instance, **validated_data)

    def to_representation(self, instance):
        """Reply with the unit (UnitSerializer)."""
        return UnitSerializer(instance, context=self.context).data


# ===========================================================================
# Categories
# ===========================================================================
class CategorySerializer(serializers.ModelSerializer):
    """A category (GET catalog/categories/, and the reply to category changes).

    Writable fields: none (output only).
    Read-only fields (all): id, name, sort_order, is_active, product_count,
        active_product_count, created_at, updated_at.
    """

    product_count = serializers.SerializerMethodField()
    active_product_count = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "sort_order",
            "is_active",
            "product_count",
            "active_product_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_product_count(self, obj) -> int:
        """All products in the category."""
        count = getattr(obj, "product_count", None)
        return count if count is not None else obj.products.count()

    def get_active_product_count(self, obj) -> int:
        """Active products in the category (it can't be deactivated while > 0)."""
        count = getattr(obj, "active_product_count", None)
        return count if count is not None else obj.products.filter(is_active=True).count()


class CategoryCreateSerializer(ActorMixin, serializers.Serializer):
    """POST catalog/categories/: create a category.

    Writable fields: name (unique ignoring case), sort_order (optional; default:
        after the existing categories).
    Read-only fields: everything in the reply (CategorySerializer).
    """

    name = serializers.CharField(max_length=80)
    sort_order = serializers.IntegerField(min_value=0, required=False, allow_null=True)

    def create(self, validated_data):
        """Create through the service."""
        return services.create_category(self.actor, **validated_data)

    def to_representation(self, instance):
        """Reply with the category (CategorySerializer)."""
        return CategorySerializer(instance, context=self.context).data


class CategoryUpdateSerializer(ActorMixin, serializers.Serializer):
    """PATCH catalog/categories/{id}/: rename or move a category.

    Writable fields (optional): name, sort_order.
    Read-only fields: is_active (use deactivate/activate) and everything in the reply.
    """

    name = serializers.CharField(max_length=80, required=False)
    sort_order = serializers.IntegerField(min_value=0, required=False)

    def update(self, instance, validated_data):
        """Update through the service."""
        return services.update_category(self.actor, instance, **validated_data)

    def to_representation(self, instance):
        """Reply with the category (CategorySerializer)."""
        return CategorySerializer(instance, context=self.context).data


class CategoryReorderSerializer(ActorMixin, serializers.Serializer):
    """POST catalog/categories/reorder/: set the tab order.

    Writable fields: ids - every category id exactly once, in the new order.
    Read-only fields: the reply is the categories in their new order (CategorySerializer).
    """

    ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)

    def save(self, **kwargs):
        """Reorder through the service; returns the categories in their new order
        (the view renders them with CategorySerializer(many=True))."""
        return services.reorder_categories(self.actor, self.validated_data["ids"])


# ===========================================================================
# Products
# ===========================================================================
class UnitBriefSerializer(serializers.ModelSerializer):
    """A product's unit inside product replies.

    Read-only fields (all): id, code, symbol, allow_decimal, decimal_places
    (the billing screen uses them to ask for pieces or a weight).
    """

    class Meta:
        model = Unit
        fields = ["id", "code", "symbol", "allow_decimal", "decimal_places"]
        read_only_fields = fields


class PackBriefSerializer(serializers.ModelSerializer):
    """A fixed-weight pack inside its weighed product's reply.

    Read-only fields (all): id, code, name, pack_weight, retail_price,
    wholesale_price, is_active.
    """

    class Meta:
        model = Product
        fields = [
            "id",
            "code",
            "name",
            "pack_weight",
            "retail_price",
            "wholesale_price",
            "is_active",
        ]
        read_only_fields = fields


class ProductListSerializer(serializers.ModelSerializer):
    """One row in the product list (GET catalog/products/).

    Writable fields: none (output only).
    Read-only fields (all): id, code, name, category (id), category_name,
        unit (id), unit_code, retail_price, wholesale_price, sold_retail,
        sold_wholesale, is_pack, pack_of (id), pack_weight, is_active.
    """

    category_name = serializers.CharField(source="category.name", read_only=True)
    unit_code = serializers.CharField(source="unit.code", read_only=True)
    is_pack = serializers.BooleanField(read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "code",
            "name",
            "category",
            "category_name",
            "unit",
            "unit_code",
            "retail_price",
            "wholesale_price",
            "sold_retail",
            "sold_wholesale",
            "is_pack",
            "pack_of",
            "pack_weight",
            "is_active",
        ]
        read_only_fields = fields


class ProductDetailSerializer(ProductListSerializer):
    """One product in full (GET catalog/products/{id}/ and the reply to product changes).

    Writable fields: none (output only).
    Read-only fields (all): everything in ProductListSerializer, plus
        unit_detail (UnitBriefSerializer), pack_of_name, packs (its fixed-weight
        packs, if it is a weighed product), is_manufactured, track_stock,
        description, created_at, updated_at.
    """

    unit_detail = UnitBriefSerializer(source="unit", read_only=True)
    pack_of_name = serializers.CharField(source="pack_of.name", read_only=True, default=None)
    packs = PackBriefSerializer(many=True, read_only=True)

    class Meta(ProductListSerializer.Meta):
        fields = [
            *ProductListSerializer.Meta.fields,
            "unit_detail",
            "pack_of_name",
            "packs",
            "is_manufactured",
            "track_stock",
            "description",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ProductCreateSerializer(WarningsReplyMixin, ActorMixin, serializers.Serializer):
    """POST catalog/products/: create a product.

    Writable fields:
        name (unique ignoring case), category (id), unit (id),
        retail_price (required if sold_retail), wholesale_price (required if sold_wholesale),
        sold_retail (default true), sold_wholesale (default true),
        pack_of (id of a KG product, only for fixed-weight packs), pack_weight (kg),
        is_manufactured (default true), track_stock (default true), description.
    Read-only fields: code (automatic), is_active, and everything else in the reply
        (ProductDetailSerializer + `warnings`).
    """

    reply_serializer_class = ProductDetailSerializer

    name = serializers.CharField(max_length=120)
    category = serializers.PrimaryKeyRelatedField(queryset=Category.objects.all())
    unit = serializers.PrimaryKeyRelatedField(queryset=Unit.objects.all())
    retail_price = serializers.DecimalField(**PRICE, required=False, allow_null=True)
    wholesale_price = serializers.DecimalField(**PRICE, required=False, allow_null=True)
    sold_retail = serializers.BooleanField(default=True)
    sold_wholesale = serializers.BooleanField(default=True)
    pack_of = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(), required=False, allow_null=True
    )
    pack_weight = serializers.DecimalField(**WEIGHT, required=False, allow_null=True)
    is_manufactured = serializers.BooleanField(default=True)
    track_stock = serializers.BooleanField(default=True)
    description = serializers.CharField(allow_blank=True, required=False, default="")

    def create(self, validated_data):
        """Create through the service and keep its warnings for the reply."""
        product, self.warnings = services.create_product(self.actor, **validated_data)
        return product


class ProductUpdateSerializer(WarningsReplyMixin, ActorMixin, serializers.Serializer):
    """PATCH catalog/products/{id}/: edit a product. Send only what changes.

    Writable fields (all optional): name, category, unit, retail_price,
        wholesale_price, sold_retail, sold_wholesale, pack_of, pack_weight,
        is_manufactured, track_stock, description. Send pack_of and pack_weight
        as null to stop a product being a pack.
    Read-only fields: code (fixed), is_active (use deactivate/activate), and
        everything else in the reply (ProductDetailSerializer + `warnings`).
    """

    reply_serializer_class = ProductDetailSerializer

    name = serializers.CharField(max_length=120, required=False)
    category = serializers.PrimaryKeyRelatedField(queryset=Category.objects.all(), required=False)
    unit = serializers.PrimaryKeyRelatedField(queryset=Unit.objects.all(), required=False)
    retail_price = serializers.DecimalField(**PRICE, required=False, allow_null=True)
    wholesale_price = serializers.DecimalField(**PRICE, required=False, allow_null=True)
    sold_retail = serializers.BooleanField(required=False)
    sold_wholesale = serializers.BooleanField(required=False)
    pack_of = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(), required=False, allow_null=True
    )
    pack_weight = serializers.DecimalField(**WEIGHT, required=False, allow_null=True)
    is_manufactured = serializers.BooleanField(required=False)
    track_stock = serializers.BooleanField(required=False)
    description = serializers.CharField(allow_blank=True, required=False)

    def update(self, instance, validated_data):
        """Update through the service and keep its warnings for the reply."""
        product, self.warnings = services.update_product(self.actor, instance, **validated_data)
        return product


class ProductActivationReplySerializer(WarningsReplyMixin, serializers.Serializer):
    """Reply to POST catalog/products/{id}/deactivate/ and activate/.

    Writable fields: none. Read-only fields: the product (ProductDetailSerializer)
    plus `warnings` (e.g. PACKS_STILL_ACTIVE).
    """

    reply_serializer_class = ProductDetailSerializer


class BulkPriceUpdateSerializer(ActorMixin, serializers.Serializer):
    """POST catalog/products/bulk-price-update/: raise or lower many prices.

    Writable fields:
        target   - "retail", "wholesale" or "both".
        mode     - "percent" (value 5 = +5 %) or "amount" (value 2.00 = +₹2; negative lowers).
        value    - the % or ₹ amount.
        rounding - "0.01", "0.50", "1" (default), "5" or "10": new prices are rounded to it.
        category - optional category id; product_ids - optional list of ids.
        include_inactive (default false), dry_run (default **true**: preview only).
    Read-only fields (reply): dry_run, applied, count, changes [{product_id, code,
        name, field, old, new}].
    """

    target = serializers.ChoiceField(choices=["retail", "wholesale", "both"])
    mode = serializers.ChoiceField(choices=["percent", "amount"])
    value = serializers.DecimalField(max_digits=10, decimal_places=2)
    rounding = serializers.ChoiceField(choices=["0.01", "0.50", "1", "5", "10"], default="1")
    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(), required=False, allow_null=True
    )
    product_ids = serializers.ListField(
        child=serializers.IntegerField(), required=False, allow_empty=True
    )
    include_inactive = serializers.BooleanField(default=False)
    dry_run = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        """Run the bulk change through the service; keeps the result for the reply."""
        self.instance = services.bulk_update_prices(self.actor, **self.validated_data)
        return self.instance

    def to_representation(self, instance):
        """The result with every change as plain values."""
        return BulkPriceResultSerializer(instance).data


class PriceChangeSerializer(serializers.Serializer):
    """One price change in a bulk result. Read-only fields (all): product_id,
    code, name, field ("retail_price"/"wholesale_price"), old, new."""

    product_id = serializers.IntegerField(source="product.id", read_only=True)
    code = serializers.CharField(source="product.code", read_only=True)
    name = serializers.CharField(source="product.name", read_only=True)
    field = serializers.CharField(read_only=True)
    old = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    new = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)


class BulkPriceResultSerializer(serializers.Serializer):
    """Result of a bulk price change. Read-only fields (all): dry_run, applied
    (true only if prices were saved), count, changes."""

    dry_run = serializers.BooleanField(read_only=True)
    applied = serializers.BooleanField(read_only=True)
    count = serializers.IntegerField(read_only=True)
    changes = PriceChangeSerializer(many=True, read_only=True)


# ===========================================================================
# Billing-screen data
# ===========================================================================
class ScreenQuerySerializer(serializers.Serializer):
    """Query for GET catalog/products/screen/. Writable (query) fields:
    channel - "retail" (counter, walk-in prices) or "wholesale"."""

    channel = serializers.ChoiceField(choices=list(services.CHANNELS))


class ScreenProductSerializer(serializers.ModelSerializer):
    """One product on a billing screen.

    Read-only fields (all): id, code, name, price (for the screen's channel, per
    piece or per kg), unit (UnitBriefSerializer), is_pack, pack_of (id), pack_weight.
    """

    price = serializers.SerializerMethodField()
    unit = UnitBriefSerializer(read_only=True)
    is_pack = serializers.BooleanField(read_only=True)

    class Meta:
        model = Product
        fields = ["id", "code", "name", "price", "unit", "is_pack", "pack_of", "pack_weight"]
        read_only_fields = fields

    def get_price(self, obj) -> str:
        """The retail or wholesale price, depending on the screen's channel."""
        value = obj.price_for(self.context["channel"])
        return f"{value:.2f}" if value is not None else None


class ScreenCategorySerializer(serializers.Serializer):
    """A category tab on a billing screen. Read-only fields (all): id, name, products."""

    id = serializers.IntegerField(source="category.id", read_only=True)
    name = serializers.CharField(source="category.name", read_only=True)
    products = ScreenProductSerializer(many=True, read_only=True)


class ScreenSerializer(serializers.Serializer):
    """GET catalog/products/screen/ reply. Read-only fields (all): channel, categories."""

    channel = serializers.CharField(read_only=True)
    categories = ScreenCategorySerializer(many=True, read_only=True)
