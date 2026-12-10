"""`sales.override_credit_limit` was removed from the permission catalogue
(credit never blocks a bill, so there is nothing to override). Remove any
Owner switch that still mentions it."""

from django.db import migrations


def forwards(apps, schema_editor):
    RolePermission = apps.get_model("accounts", "RolePermission")
    RolePermission.objects.filter(permission="sales.override_credit_limit").delete()


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_roles_employee_and_security_fields")]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
