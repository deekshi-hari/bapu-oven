"""
Report reply shapes (output only: every field is read-only). Money is text with
exactly 2 decimals ("18420.50"), like the rest of the API.
"""

from rest_framework import serializers

MONEY = {"max_digits": 14, "decimal_places": 2, "read_only": True}


def money():
    return serializers.DecimalField(**MONEY)


class AmountAndBillsSerializer(serializers.Serializer):
    """total, bills."""

    total = money()
    bills = serializers.IntegerField(read_only=True)


class ByModeSerializer(serializers.Serializer):
    """cash, upi."""

    cash = money()
    upi = money()


class ByModeTotalSerializer(ByModeSerializer):
    """cash, upi, total."""

    total = money()


class CollectedSerializer(ByModeTotalSerializer):
    """cash, upi, total, bills: earlier days' credit bills paid on this day."""

    bills = serializers.IntegerField(read_only=True)


class RefundsSerializer(ByModeTotalSerializer):
    """cash, upi, total, cancelled_bills: money given back on this day."""

    cancelled_bills = serializers.IntegerField(read_only=True)


class HourSerializer(serializers.Serializer):
    """hour (0-23, shop time), total, bills."""

    hour = serializers.IntegerField(read_only=True)
    total = money()
    bills = serializers.IntegerField(read_only=True)


class TodaySummarySerializer(serializers.Serializer):
    """GET reports/today/. Read-only fields (all):
    date; sales_total, bills; counter, wholesale {total, bills}; paid {cash, upi}
    (the day's sales now paid); credit_given {total, bills} (the day's sales still
    on credit); received {cash, upi, total} (money taken, any bill); collected
    {cash, upi, total, bills} (of which from earlier credit bills); refunds {cash,
    upi, total, cancelled_bills}; drawer {cash, upi} (received − refunds);
    by_hour [{hour, total, bills}]."""

    date = serializers.DateField(read_only=True)
    sales_total = money()
    bills = serializers.IntegerField(read_only=True)
    counter = AmountAndBillsSerializer(read_only=True)
    wholesale = AmountAndBillsSerializer(read_only=True)
    paid = ByModeSerializer(read_only=True)
    credit_given = AmountAndBillsSerializer(read_only=True)
    received = ByModeTotalSerializer(read_only=True)
    collected = CollectedSerializer(read_only=True)
    refunds = RefundsSerializer(read_only=True)
    drawer = ByModeSerializer(read_only=True)
    by_hour = HourSerializer(many=True, read_only=True)


class SalesDaySerializer(serializers.Serializer):
    """date, total, bills."""

    date = serializers.DateField(read_only=True)
    total = money()
    bills = serializers.IntegerField(read_only=True)


class SalesByDaySerializer(serializers.Serializer):
    """GET reports/sales-by-day/. Read-only fields (all): date_from, date_to,
    total, bills, days [{date, total, bills}] (every day, empty days as 0)."""

    date_from = serializers.DateField(read_only=True)
    date_to = serializers.DateField(read_only=True)
    total = money()
    bills = serializers.IntegerField(read_only=True)
    days = SalesDaySerializer(many=True, read_only=True)
