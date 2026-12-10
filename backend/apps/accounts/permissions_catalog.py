"""
The permission catalogue (BACKEND_PLAN.md → Feature1 → F1.3).

Permissions are *business actions* ("cancel an invoice", "see cost prices"),
defined here in code. Each role gets defaults from DEFAULT_ROLE_PERMISSIONS;
the Owner can switch non-locked permissions on/off per role, which is stored
as `RolePermission` rows. The Owner always has every permission.

This module deliberately doesn't import any models (so models can import it).
Roles are referred to by their database values: "OWNER", "MANAGER", ...
"""

from typing import NamedTuple


class Permission(NamedTuple):
    label: str
    group: str
    locked: bool = False  # True = Owner only, can never be given to other roles


ADMINISTRATION = "Administration"
SALES = "Sales"
MASTER_DATA = "Master data"
INVENTORY = "Inventory & production"
MONEY = "Money insight"

PERMISSIONS: dict[str, Permission] = {
    # --- Administration (Owner only) ---
    "users.manage": Permission("Manage staff accounts", ADMINISTRATION, locked=True),
    "roles.manage": Permission("Change role permission switches", ADMINISTRATION, locked=True),
    "audit.view": Permission("Read the audit log", ADMINISTRATION, locked=True),
    "settings.manage": Permission(
        "Business profile, invoice series, tax settings", ADMINISTRATION, locked=True
    ),
    # --- Sales ---
    "sales.counter_bill": Permission("Create/finalize/print counter bills", SALES),
    "sales.wholesale_invoice": Permission("Create/finalize wholesale invoices", SALES),
    "sales.view_history": Permission("See invoices from before today", SALES),
    "sales.cancel_invoice": Permission("Cancel a finalized invoice", SALES),
    "sales.override_price": Permission("Change the price on an invoice line", SALES),
    "sales.discount_above_limit": Permission("Give more than the role's discount limit", SALES),
    "payments.record": Permission("Mark bills paid (cash or UPI)", SALES),
    "payments.void": Permission("Undo a 'paid' mark (back to credit)", SALES),
    # --- Master data ---
    "catalog.view": Permission("View products, categories, prices", MASTER_DATA),
    "catalog.manage": Permission("Edit products, categories, price lists", MASTER_DATA),
    "customers.view": Permission("View customers and their dues", MASTER_DATA),
    "customers.manage": Permission(
        "Create/edit customers, credit limits, opening balances", MASTER_DATA
    ),
    "suppliers.manage": Permission("Create/edit suppliers", MASTER_DATA),
    # --- Inventory & production ---
    "inventory.view": Permission("View materials, stock, movements", INVENTORY),
    "inventory.purchase": Permission("Enter and post purchases", INVENTORY),
    "inventory.adjust": Permission("Stock count corrections and material wastage", INVENTORY),
    "recipes.view": Permission("View recipes (quantities only, no costs)", INVENTORY),
    "recipes.manage": Permission("Create/edit recipes", INVENTORY),
    "production.record": Permission("Record production batches and product wastage", INVENTORY),
    # --- Money insight ---
    "costs.view": Permission("See cost prices, margins, batch costs", MONEY),
    "reports.today": Permission("Today's sales summary and daily cash collection", MONEY),
    "reports.sales": Permission(
        "Sales, top sellers, receivables and stock reports for any period", MONEY
    ),
    "reports.profit": Permission("Profit, P&L, product profitability", MONEY),
    "expenses.manage": Permission("Record and view shop expenses", MONEY),
}

ALL_PERMISSIONS: frozenset[str] = frozenset(PERMISSIONS)
LOCKED_PERMISSIONS: frozenset[str] = frozenset(c for c, p in PERMISSIONS.items() if p.locked)

OWNER = "OWNER"

# Defaults for the roles the Owner can adjust. OWNER is not listed: it always has everything.
DEFAULT_ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "MANAGER": frozenset(
        {
            "sales.counter_bill",
            "sales.wholesale_invoice",
            "sales.view_history",
            "sales.cancel_invoice",
            "sales.override_price",
            "sales.discount_above_limit",
            "payments.record",
            "payments.void",
            "catalog.view",
            "catalog.manage",
            "customers.view",
            "customers.manage",
            "suppliers.manage",
            "inventory.view",
            "inventory.purchase",
            "inventory.adjust",
            "recipes.view",
            "recipes.manage",
            "production.record",
            "reports.today",
            "reports.sales",
            # Off by default, Owner decides (⚙️): costs.view, reports.profit, expenses.manage
        }
    ),
    "CASHIER": frozenset(
        {
            "sales.counter_bill",
            "sales.wholesale_invoice",  # cashiers bill wholesale customers too (BILLING B.10)
            "payments.record",
            "payments.void",  # cashiers may undo a "paid" mark (BILLING B.10)
            "catalog.view",
            "customers.view",
            "reports.today",
        }
    ),
    "EMPLOYEE": frozenset(
        {
            "catalog.view",
            "inventory.view",
            "recipes.view",
            "production.record",
            # Off by default, Owner decides (⚙️): inventory.purchase
        }
    ),
}

ADJUSTABLE_ROLES: frozenset[str] = frozenset(DEFAULT_ROLE_PERMISSIONS)


def is_known(code: str) -> bool:
    return code in PERMISSIONS


def is_switchable(code: str) -> bool:
    """Can the Owner switch this permission on/off for non-Owner roles?"""
    return code in PERMISSIONS and not PERMISSIONS[code].locked


def effective_permissions(role: str, overrides: dict[str, bool] | None = None) -> frozenset[str]:
    """Defaults for `role` with the Owner's switches applied on top.

    `overrides` maps permission code -> allowed (True adds, False removes).
    Unknown or locked codes in `overrides` are ignored, so a bad row in the
    database can never grant an Owner-only permission.
    """
    if role == OWNER:
        return ALL_PERMISSIONS
    perms = set(DEFAULT_ROLE_PERMISSIONS.get(role, frozenset()))
    for code, allowed in (overrides or {}).items():
        if not is_switchable(code):
            continue
        if allowed:
            perms.add(code)
        else:
            perms.discard(code)
    return frozenset(perms)


def grouped_catalogue() -> list[dict]:
    """The catalogue grouped for display, in the order it is defined above:

    [{"group": "Sales", "permissions": [{"code", "label", "group", "locked"}, ...]}, ...]
    """
    groups: dict[str, list[dict]] = {}
    for code, perm in PERMISSIONS.items():
        groups.setdefault(perm.group, []).append(
            {"code": code, "label": perm.label, "group": perm.group, "locked": perm.locked}
        )
    return [{"group": group, "permissions": perms} for group, perms in groups.items()]


def _check_catalogue() -> None:
    """Fail fast at import time if the defaults reference unknown/locked codes."""
    for role, codes in DEFAULT_ROLE_PERMISSIONS.items():
        unknown = codes - ALL_PERMISSIONS
        locked = codes & LOCKED_PERMISSIONS
        if unknown or locked:
            raise RuntimeError(
                f"Bad default permissions for {role}: unknown={sorted(unknown)} "
                f"locked={sorted(locked)}"
            )


_check_catalogue()
