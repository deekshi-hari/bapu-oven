"""
Who may call which catalogue API (BACKEND_PLAN.md → PRODUCTS P.8).

One table per ViewSet: action name → permission code (Feature 1 catalogue).
Used by ActionPermissionMixin in views.py; an action missing from its table
fails loudly (ImproperlyConfigured), so no endpoint can go live unprotected.
The services check the same codes again for every change.

Defaults (the Owner can adjust them per role in roles/):
  catalog.view   - Owner, Manager, Cashier, Employee (everyone sees retail AND
                   wholesale prices, as decided for this shop)
  catalog.manage - Owner, Manager
No fields are hidden by role in this feature.
"""

VIEW = "catalog.view"
MANAGE = "catalog.manage"

# catalog/units/
UNIT_PERMISSIONS = {
    "list": VIEW,
    "retrieve": VIEW,
    "create": MANAGE,
    "partial_update": MANAGE,
    "deactivate": MANAGE,
    "activate": MANAGE,
}

# catalog/categories/
CATEGORY_PERMISSIONS = {
    **UNIT_PERMISSIONS,
    "reorder": MANAGE,
}

# catalog/products/
PRODUCT_PERMISSIONS = {
    **UNIT_PERMISSIONS,
    "screen": VIEW,
    "bulk_price_update": MANAGE,
    "export": VIEW,
    "import_template": MANAGE,
    "import_csv": MANAGE,
}
