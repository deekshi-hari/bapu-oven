"""Seed the two units the bakery sells in: pieces and kilograms."""

from django.db import migrations

UNITS = [
    # code, name, symbol, allow_decimal, decimal_places
    ("PCS", "Pieces", "pcs", False, 0),
    ("KG", "Kilogram", "kg", True, 3),
]


def seed(apps, schema_editor):
    Unit = apps.get_model("catalog", "Unit")
    for code, name, symbol, allow_decimal, decimal_places in UNITS:
        Unit.objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "symbol": symbol,
                "allow_decimal": allow_decimal,
                "decimal_places": decimal_places,
            },
        )


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial")]

    # Reverse is a no-op: units are never deleted (products may point at them).
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
