"""
Who may call which customer API (BACKEND_PLAN.md → PRODUCTS P.8).

Action name → permission code (Feature 1 catalogue), used by
ActionPermissionMixin in views.py; unmapped actions fail loudly. The services
check the same codes again for every change.

Defaults (the Owner can adjust them per role in roles/):
  customers.view   - Owner, Manager, Cashier
  customers.manage - Owner, Manager (includes credit limit and credit hold)
"""

VIEW = "customers.view"
MANAGE = "customers.manage"

# customers/
CUSTOMER_PERMISSIONS = {
    "list": VIEW,
    "retrieve": VIEW,
    "create": MANAGE,
    "partial_update": MANAGE,
    "deactivate": MANAGE,
    "activate": MANAGE,
    "credit": VIEW,  # GET customers/{id}/credit/
    "update_credit": MANAGE,  # PATCH customers/{id}/credit/
    "walk_in": VIEW,
    "export": VIEW,
    "import_template": MANAGE,
    "import_csv": MANAGE,
}
