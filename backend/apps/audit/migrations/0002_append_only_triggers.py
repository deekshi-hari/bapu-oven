"""Database-level guard: the audit log can't be changed or deleted, even with raw SQL.

Only installed on SQLite (the current database). When moving to PostgreSQL,
add an equivalent trigger function in a new migration.
"""

from django.db import migrations

TRIGGERS = {
    "audit_auditlog_no_update": "UPDATE",
    "audit_auditlog_no_delete": "DELETE",
}


def create_triggers(apps, schema_editor):
    if schema_editor.connection.vendor != "sqlite":
        return
    for name, event in TRIGGERS.items():
        schema_editor.execute(
            f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE {event} ON audit_auditlog "
            "BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;"
        )


def drop_triggers(apps, schema_editor):
    if schema_editor.connection.vendor != "sqlite":
        return
    for name in TRIGGERS:
        schema_editor.execute(f"DROP TRIGGER IF EXISTS {name};")


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]

    operations = [migrations.RunPython(create_triggers, drop_triggers)]
