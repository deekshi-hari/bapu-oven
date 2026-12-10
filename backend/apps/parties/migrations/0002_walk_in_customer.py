"""Create the one built-in anonymous walk-in customer (code C0000)."""

from django.db import migrations


def create_walk_in(apps, schema_editor):
    Customer = apps.get_model("parties", "Customer")
    if not Customer.objects.filter(is_walk_in=True).exists():
        Customer.objects.create(code="C0000", name="Walk-in Customer", is_walk_in=True)


class Migration(migrations.Migration):
    dependencies = [("parties", "0001_initial")]

    # Reverse is a no-op: bills will point at the walk-in customer.
    operations = [migrations.RunPython(create_walk_in, migrations.RunPython.noop)]
