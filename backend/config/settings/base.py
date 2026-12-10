"""
Settings shared by every environment.

Environment-specific values are read from environment variables or from a
`.env` file in the backend folder (see `.env.example`).
"""

from datetime import timedelta
from pathlib import Path

import environ

# backend/
BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

# --------------------------------------------------------------------------
# Core
# --------------------------------------------------------------------------
SECRET_KEY = env("DJANGO_SECRET_KEY", default="")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "drf_spectacular",
    "drf_spectacular_sidecar",  # Swagger UI / ReDoc files, served locally
    "corsheaders",
    # Local apps
    "apps.core",
    "apps.accounts",
    "apps.audit",
    "apps.catalog",
    "apps.parties",
    "apps.sales",
    "apps.reports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --------------------------------------------------------------------------
# Database: SQLite, tuned for a few concurrent users in one shop.
#   * transaction_mode=IMMEDIATE (Django >= 5.1) takes the write lock when a
#     transaction starts, so invoice numbering / stock updates never collide
#     and never fail with "database is locked" half-way through.
#   * WAL lets readers (reports) keep working while someone is billing.
# --------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": Path(env("SQLITE_PATH", default=str(BASE_DIR / "data" / "bakery.sqlite3"))),
        "OPTIONS": {
            "transaction_mode": "IMMEDIATE",
            "timeout": 20,
            "init_command": (
                "PRAGMA journal_mode=WAL;PRAGMA synchronous=NORMAL;PRAGMA busy_timeout=20000;"
            ),
        },
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------------------
# Auth
# --------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"

# Account lockout (Feature1): after this many failed logins in a row the
# account is locked for LOGIN_LOCKOUT_MINUTES. The Owner can unlock it earlier.
LOGIN_MAX_FAILED_ATTEMPTS = env.int("LOGIN_MAX_FAILED_ATTEMPTS", default=10)
LOGIN_LOCKOUT_MINUTES = env.int("LOGIN_LOCKOUT_MINUTES", default=15)

# Products & customers (Feature 2, BACKEND_PLAN.md → PRODUCTS)
# A credit bill is due this many days after its date ("pay the next day").
CREDIT_DAYS = env.int("CREDIT_DAYS", default=1)
# Warn when a customer's unpaid amount reaches this % of their credit limit.
CREDIT_NEAR_LIMIT_PCT = env.int("CREDIT_NEAR_LIMIT_PCT", default=80)
# Billing (Feature 3, BACKEND_PLAN.md → BILLING)
# The financial year starts in this month (4 = April); bill numbers restart every year.
FY_START_MONTH = env.int("FY_START_MONTH", default=4)
# Bill numbers: prefix + 2-digit financial year + 7-digit number, e.g. CB260000001.
DOCUMENT_PREFIXES = {"COUNTER_BILL": "CB", "WHOLESALE_BILL": "WS", "CREDIT_NOTE": "CN"}
# Highest total discount (% of the bill) without `sales.discount_above_limit`.
MAX_DISCOUNT_PCT = env.int("MAX_DISCOUNT_PCT", default=2)
# CSV import limits.
CSV_IMPORT_MAX_BYTES = env.int("CSV_IMPORT_MAX_BYTES", default=2 * 1024 * 1024)
CSV_IMPORT_MAX_ROWS = env.int("CSV_IMPORT_MAX_ROWS", default=5000)

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --------------------------------------------------------------------------
# Internationalisation
# --------------------------------------------------------------------------
LANGUAGE_CODE = "en-in"
TIME_ZONE = env("DJANGO_TIME_ZONE", default="Asia/Kolkata")
USE_I18N = True
USE_TZ = True

# --------------------------------------------------------------------------
# Static & media files
# --------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATIC_ROOT.mkdir(exist_ok=True)  # WhiteNoise warns if it is missing
MEDIA_URL = "media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", default=str(BASE_DIR / "media")))

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# --------------------------------------------------------------------------
# Cache: holds throttle counters and the "permission denied" log limiter.
# In-process memory is right for the planned single-process server (waitress).
# If the app is ever run with several worker processes, switch to a shared
# cache (e.g. FileBasedCache or Redis) so the limits are counted together.
# --------------------------------------------------------------------------
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "bakery-default",
    }
}

# --------------------------------------------------------------------------
# Django REST Framework
# --------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    # Every endpoint requires an active, logged-in user who has no pending
    # password change, unless the view says otherwise (see accounts/permissions.py).
    "DEFAULT_PERMISSION_CLASSES": [
        "apps.accounts.permissions.IsActiveUser",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    # Rate limiting (throttling). Counts are kept in the cache (see CACHES).
    #   anon      - any request without a login, per IP address
    #   user      - any request with a login, per user (generous: POS screens poll)
    #   login     - POST auth/login/, per IP address (plan §8 / F1.8)
    #   password  - change-password and forgot-password, per user (plan F1.8)
    # On top of this, an account locks after LOGIN_MAX_FAILED_ATTEMPTS wrong
    # passwords in a row (accounts/services.py), whatever IP they come from.
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("ANON_THROTTLE_RATE", default="60/min"),
        "user": env("USER_THROTTLE_RATE", default="600/min"),
        "login": env("LOGIN_THROTTLE_RATE", default="5/min"),
        "password": env("PASSWORD_THROTTLE_RATE", default="10/hour"),
    },
    # Identify clients by the connection's own IP (REMOTE_ADDR). DRF's default
    # (None) trusts the X-Forwarded-For header, which any client can fake to get
    # a fresh login allowance on every attempt. Set to the number of reverse
    # proxies in front of the app if one is added later (e.g. 1 for Caddy).
    "NUM_PROXIES": env.int("NUM_PROXIES", default=0),
    # Money is sent as strings ("1250.50") so no precision is lost in JSON.
    "COERCE_DECIMAL_TO_STRING": True,
    "DATETIME_FORMAT": "iso-8601",
    "DATE_FORMAT": "iso-8601",
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("JWT_ACCESS_MINUTES", default=30)),
    "REFRESH_TOKEN_LIFETIME": timedelta(hours=env.int("JWT_REFRESH_HOURS", default=12)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    # Tokens issued before a password change stop working.
    "CHECK_REVOKE_TOKEN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# The introduction shown at the top of Swagger UI / ReDoc (Markdown).
API_DESCRIPTION = (BASE_DIR / "docs" / "api_intro.md").read_text(encoding="utf-8")

SPECTACULAR_SETTINGS = {
    "TITLE": "Bakery Management API",
    "DESCRIPTION": API_DESCRIPTION,
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    # Operation ids without the version prefix: "auth_login_create", not "v1_auth_login_create".
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    # Only JWT appears under "Authorize" (the dev-only session login is left out).
    "AUTHENTICATION_WHITELIST": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
    "TAGS": [
        {"name": "system", "description": "Health check."},
        {
            "name": "auth",
            "description": "Log in and out, tokens, your own profile and password. "
            "`signup` and `forgot-password` are for the Owner.",
        },
        {"name": "users", "description": "The Owner's staff screen (`users.manage`)."},
        {
            "name": "roles",
            "description": "Roles and the Owner's permission switches (`roles.manage`).",
        },
        {"name": "audit", "description": "Who did what, and when (`audit.view`). Read-only."},
        {
            "name": "units",
            "description": "Units of sale: PCS (whole pieces) and KG (to the gram).",
        },
        {"name": "categories", "description": "Product categories (tabs on the billing screens)."},
        {
            "name": "products",
            "description": "Products with a retail and a wholesale price, fixed-weight packs, "
            "billing-screen data, bulk price changes and CSV import/export.",
        },
        {
            "name": "carts",
            "description": "Bills being made: items, discounts (max 2 % for cashiers), hold, "
            "checkout into a numbered bill.",
        },
        {
            "name": "invoices",
            "description": "Finalized bills (CB / WS numbers, never changed): mark paid, "
            "undo paid, "
            "cancel with a credit note.",
        },
        {"name": "credit notes", "description": "Cancelled bills (CN numbers). Read only."},
        {"name": "outstanding", "description": "Who owes money, and each customer's unpaid bills."},
        {"name": "numbering", "description": "Bill numbers per financial year."},
        {
            "name": "customers",
            "description": "The walk-in customer and wholesale customers with one-day credit "
            "(warnings only: credit never blocks a bill), each with an address and a map location.",
        },
        {
            "name": "reports",
            "description": "Dashboard figures: today's sales and money, sales per day.",
        },
        {
            "name": "customer account",
            "description": "A wholesale customer's money owed, items bought and day-by-day "
            "purchases (Owner and Manager: `customers.view` + `sales.view_history`).",
        },
    ],
    # Serve Swagger UI / ReDoc from our own static files (drf-spectacular-sidecar),
    # not from a public CDN: the docs keep working when the shop PC is offline and
    # don't change when the CDN publishes a new version.
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
    "SWAGGER_UI_SETTINGS": {
        "persistAuthorization": True,  # keep the token across page reloads
        "displayRequestDuration": True,
        "filter": True,  # search box for operations
        "docExpansion": "list",
        "defaultModelsExpandDepth": 0,  # hide the long "Schemas" list by default
        "tryItOutEnabled": True,
    },
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "apps.core.openapi.add_common_error_responses",
    ],
    "ENUM_NAME_OVERRIDES": {
        "RoleEnum": "apps.accounts.models.Role",
        "AuditStatusEnum": "apps.audit.models.AuditLog.Status",
        "CartStatusEnum": "apps.sales.models.CartStatus",
        "CartHoldStatusEnum": "apps.sales.models.HoldStatus",
        "InvoiceStatusEnum": "apps.sales.models.InvoiceStatus",
        "DiscountTypeEnum": "apps.sales.models.DiscountType",
        "PaymentStatusEnum": "apps.sales.models.PaymentStatus",
        "PaymentModeEnum": "apps.sales.models.PaymentMode",
        "RefundModeEnum": "apps.sales.models.RefundMode",
        "ChannelEnum": "apps.sales.models.Channel",
        "SeriesEnum": "apps.sales.models.Series",
    },
}
# Interactive API docs at /api/docs/ (turned off by default in production).
API_DOCS_ENABLED = env.bool("API_DOCS_ENABLED", default=True)

# --------------------------------------------------------------------------
# CORS (only needed when the frontend is served from a different origin)
# --------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])

# --------------------------------------------------------------------------
# Logging
# --------------------------------------------------------------------------
LOG_DIR = BASE_DIR / "logs"
LOG_LEVEL = env("LOG_LEVEL", default="INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
    },
}
