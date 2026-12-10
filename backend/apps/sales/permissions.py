"""
Who may call which billing API (BACKEND_PLAN.md → BILLING B.10).

One table per ViewSet: action → permission code(s). A plain code must be held;
AnyOf(...) means at least one of them. Unmapped actions fail loudly. The
services check again, more precisely:
  * carts: the actor needs the permission for the cart's *customer*
    (walk-in → sales.counter_bill, wholesale → sales.wholesale_invoice);
  * bills/credit notes: sales.view_history sees everything, others see
    today's bills, unpaid bills and bills whose payment changed today.

Defaults (Owner can adjust per role on the roles screen):
  sales.counter_bill          Owner, Manager, Cashier
  sales.wholesale_invoice     Owner, Manager, Cashier
  sales.discount_above_limit  Owner, Manager        (others: at most 2 %)
  payments.record (mark paid) Owner, Manager, Cashier
  payments.void (undo paid)   Owner, Manager, Cashier
  sales.cancel_invoice        Owner, Manager
  sales.view_history          Owner, Manager
  customer account/purchases  customers.view AND sales.view_history → Owner, Manager
"""

from apps.accounts.permissions import AnyOf

BILLING = AnyOf("sales.counter_bill", "sales.wholesale_invoice")
SEE_BILLS = AnyOf(
    "sales.counter_bill", "sales.wholesale_invoice", "payments.record", "sales.view_history"
)

# sales/carts/
CART_PERMISSIONS = {
    "list": BILLING,
    "create": BILLING,
    "retrieve": BILLING,
    "partial_update": BILLING,
    "add_item": BILLING,
    "update_item": BILLING,
    "remove_item": BILLING,
    "clear": BILLING,
    "discard": BILLING,
    "checkout": BILLING,
}

# sales/invoices/
INVOICE_PERMISSIONS = {
    "list": SEE_BILLS,
    "retrieve": SEE_BILLS,
    "mark_paid": "payments.record",
    "mark_paid_bulk": "payments.record",
    "undo_paid": "payments.void",
    "cancel": "sales.cancel_invoice",
}

# sales/credit-notes/
CREDIT_NOTE_PERMISSIONS = {
    "list": SEE_BILLS,
    "retrieve": SEE_BILLS,
}

# sales/outstanding/
OUTSTANDING_PERMISSIONS = {
    "list": AnyOf("payments.record", "sales.view_history"),
    "retrieve": AnyOf("payments.record", "sales.view_history"),
}

# sales/sequences/
SEQUENCE_PERMISSIONS = {"list": "sales.view_history", "documents": "sales.view_history"}

# customers/{id}/account/ and customers/{id}/purchases/ (CUSTOMER ACCOUNT A.6):
# both codes are needed, so only the Owner and Manager see a customer's history.
CUSTOMER_HISTORY = ("customers.view", "sales.view_history")
CUSTOMER_HISTORY_PERMISSIONS = {
    "account": CUSTOMER_HISTORY,
    "purchases": CUSTOMER_HISTORY,
}
