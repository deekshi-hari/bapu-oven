"""
Audit action codes (BACKEND_PLAN.md → Feature1 → F1.10).

Plain string constants, not database choices, so later features can add
actions (e.g. "invoice.finalized") without a migration.
Format: "<area>.<event>", lower case.
"""

# auth
AUTH_LOGIN = "auth.login"
AUTH_ACCOUNT_LOCKED = "auth.account_locked"
AUTH_LOGOUT = "auth.logout"
AUTH_PASSWORD_CHANGED = "auth.password_changed"

# user management (by the Owner)
USER_CREATED = "user.created"
USER_UPDATED = "user.updated"
USER_ROLE_CHANGED = "user.role_changed"
USER_DEACTIVATED = "user.deactivated"
USER_ACTIVATED = "user.activated"
USER_PASSWORD_RESET = "user.password_reset"
USER_UNLOCKED = "user.unlocked"

# roles & permissions
ROLE_PERMISSIONS_CHANGED = "role.permissions_changed"
PERMISSION_DENIED = "permission.denied"

# --- Feature 2: products (catalog) -------------------------------------------------
UNIT_CREATED = "unit.created"
UNIT_UPDATED = "unit.updated"
UNIT_DEACTIVATED = "unit.deactivated"
UNIT_ACTIVATED = "unit.activated"
CATEGORY_CREATED = "category.created"
CATEGORY_UPDATED = "category.updated"
CATEGORY_DEACTIVATED = "category.deactivated"
CATEGORY_ACTIVATED = "category.activated"
CATEGORY_REORDERED = "category.reordered"
PRODUCT_CREATED = "product.created"
PRODUCT_UPDATED = "product.updated"
PRODUCT_PRICE_CHANGED = "product.price_changed"
PRODUCT_PRICES_BULK_CHANGED = "product.prices_bulk_changed"
PRODUCT_DEACTIVATED = "product.deactivated"
PRODUCT_ACTIVATED = "product.activated"
IMPORT_PRODUCTS = "import.products"

# --- Feature 2: customers (parties) -----------------------------------------------
CUSTOMER_CREATED = "customer.created"
CUSTOMER_UPDATED = "customer.updated"
CUSTOMER_CREDIT_CHANGED = "customer.credit_changed"
CUSTOMER_DEACTIVATED = "customer.deactivated"
CUSTOMER_ACTIVATED = "customer.activated"
IMPORT_CUSTOMERS = "import.customers"

# --- Feature 3: billing (sales) -----------------------------------------------------
INVOICE_FINALIZED = "invoice.finalized"
CREDIT_WARNINGS_ACKNOWLEDGED = "credit.warnings_acknowledged"
INVOICE_PAYMENT_STATUS_CHANGED = "invoice.payment_status_changed"
INVOICE_BULK_MARKED_PAID = "invoice.bulk_marked_paid"
INVOICE_CANCELLED = "invoice.cancelled"
CREDIT_NOTE_CREATED = "credit_note.created"
CUSTOMER_OUTSTANDING_RECOMPUTED = "customer.outstanding_recomputed"
