"""
Database-level locks for billing documents (BACKEND_PLAN.md → BILLING B.5).

SQLite triggers make these refusals hold even for raw SQL:
  * invoice lines, credit notes, credit-note lines: no UPDATE, no DELETE;
  * invoices: no DELETE, and no UPDATE of any column except the payment fields
    and `status` (the list of locked columns is taken from the model as it is
    in this migration).
Only installed on SQLite (the current database); add equivalents when moving
to PostgreSQL.
"""

from django.db import migrations

MUTABLE_INVOICE_COLUMNS = {
    "payment_status",
    "payment_mode",
    "paid_on",
    "payment_updated_by_id",
    "payment_updated_at",
    "status",
    "updated_at",
}
FULLY_LOCKED_TABLES = ["sales_invoiceline", "sales_creditnote", "sales_creditnoteline"]
MESSAGE = "finalized bills and credit notes are locked"


def _statements(apps):
    invoice = apps.get_model("sales", "Invoice")
    locked_columns = [
        f.column for f in invoice._meta.concrete_fields if f.column not in MUTABLE_INVOICE_COLUMNS
    ]
    yield (
        "sales_invoice_locked_columns",
        f"CREATE TRIGGER IF NOT EXISTS sales_invoice_locked_columns "
        f"BEFORE UPDATE OF {', '.join(locked_columns)} ON sales_invoice "
        f"BEGIN SELECT RAISE(ABORT, '{MESSAGE}'); END;",
    )
    yield (
        "sales_invoice_no_delete",
        f"CREATE TRIGGER IF NOT EXISTS sales_invoice_no_delete BEFORE DELETE ON sales_invoice "
        f"BEGIN SELECT RAISE(ABORT, '{MESSAGE}'); END;",
    )
    for table in FULLY_LOCKED_TABLES:
        for event in ("UPDATE", "DELETE"):
            name = f"{table}_no_{event.lower()}"
            yield (
                name,
                f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE {event} ON {table} "
                f"BEGIN SELECT RAISE(ABORT, '{MESSAGE}'); END;",
            )


def create_triggers(apps, schema_editor):
    if schema_editor.connection.vendor != "sqlite":
        return
    for _name, sql in _statements(apps):
        schema_editor.execute(sql)


def drop_triggers(apps, schema_editor):
    if schema_editor.connection.vendor != "sqlite":
        return
    for name, _sql in _statements(apps):
        schema_editor.execute(f"DROP TRIGGER IF EXISTS {name};")


class Migration(migrations.Migration):
    dependencies = [("sales", "0001_initial")]

    operations = [migrations.RunPython(create_triggers, drop_triggers)]
