"""Settings for the automated test suite (pytest)."""

from .base import *  # noqa: F403
from .base import DATABASES

DEBUG = False
SECRET_KEY = "test-secret-key-not-used-anywhere-else-000000"
ALLOWED_HOSTS = ["testserver", "localhost"]

# Tests run against a throwaway in-memory SQLite database.
DATABASES["default"]["NAME"] = ":memory:"

# Much faster than the real password hashers.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
