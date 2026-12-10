"""config/settings: the SQLite options from the plan (§10)."""

from django.conf import settings


def test_sqlite_options_match_plan():
    opts = settings.DATABASES["default"]["OPTIONS"]
    assert opts["transaction_mode"] == "IMMEDIATE"
    assert "journal_mode=WAL" in opts["init_command"]
