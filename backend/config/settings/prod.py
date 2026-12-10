"""Production settings used by the shop server (see README: Deployment)."""

from .base import *  # noqa: F403
from .base import LOG_DIR, LOGGING, env

DEBUG = False
SECRET_KEY = env("DJANGO_SECRET_KEY")  # required: fails loudly if missing
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

API_DOCS_ENABLED = env.bool("API_DOCS_ENABLED", default=False)

# Turn these on once the app is served over HTTPS.
USE_HTTPS = env.bool("USE_HTTPS", default=False)
SESSION_COOKIE_SECURE = USE_HTTPS
CSRF_COOKIE_SECURE = USE_HTTPS
SECURE_SSL_REDIRECT = USE_HTTPS
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if USE_HTTPS else None
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30 if USE_HTTPS else 0
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Rotating log file in backend/logs/ in addition to the console.
LOG_DIR.mkdir(exist_ok=True)
LOGGING["handlers"]["file"] = {
    "class": "logging.handlers.RotatingFileHandler",
    "filename": LOG_DIR / "app.log",
    "maxBytes": 5 * 1024 * 1024,
    "backupCount": 10,
    "formatter": "simple",
    "encoding": "utf-8",
}
LOGGING["root"]["handlers"] = ["console", "file"]
