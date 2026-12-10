from apps.accounts import permissions_catalog as catalog
from apps.accounts.models import Role


def test_catalogue_roles_match_role_choices():
    assert catalog.ADJUSTABLE_ROLES == {r.value for r in Role if r != Role.OWNER}


def test_override_credit_limit_was_removed():
    # Feature 3: credit never blocks a bill, so there is nothing to override.
    assert "sales.override_credit_limit" not in catalog.ALL_PERMISSIONS


def test_owner_has_everything():
    assert catalog.effective_permissions("OWNER") == catalog.ALL_PERMISSIONS
    assert len(catalog.ALL_PERMISSIONS) == 28


def test_locked_permissions_are_the_four_admin_ones():
    assert catalog.LOCKED_PERMISSIONS == {
        "users.manage",
        "roles.manage",
        "audit.view",
        "settings.manage",
    }


def test_defaults_match_plan_f1_3_and_billing_b10():
    assert catalog.effective_permissions("CASHIER") == {
        "sales.counter_bill",
        "sales.wholesale_invoice",  # Feature 3: cashiers bill wholesale customers too
        "payments.record",
        "payments.void",  # Feature 3: cashiers may undo a "paid" mark
        "catalog.view",
        "customers.view",
        "reports.today",
    }
    assert catalog.effective_permissions("EMPLOYEE") == {
        "catalog.view",
        "inventory.view",
        "recipes.view",
        "production.record",
    }
    manager = catalog.effective_permissions("MANAGER")
    assert len(manager) == 21
    # ⚙️ switches that start off for the Manager
    assert not manager & {"costs.view", "reports.profit", "expenses.manage"}
    assert not manager & catalog.LOCKED_PERMISSIONS


def test_overrides_add_and_remove_but_never_grant_locked_or_unknown():
    perms = catalog.effective_permissions(
        "CASHIER",
        {
            "sales.cancel_invoice": True,  # added
            "payments.record": False,  # removed
            "users.manage": True,  # locked -> ignored
            "made.up": True,  # unknown -> ignored
        },
    )
    assert "sales.cancel_invoice" in perms
    assert "payments.record" not in perms
    assert "users.manage" not in perms
    assert "made.up" not in perms


def test_unknown_role_gets_nothing():
    assert catalog.effective_permissions("NOBODY") == frozenset()
