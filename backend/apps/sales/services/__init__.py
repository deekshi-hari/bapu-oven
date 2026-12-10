"""
Billing business rules (BACKEND_PLAN.md → BILLING B.8), one module per job:

  numbering.py    financial year, gap-free CB / WS / CN numbers
  pricing.py      the bill arithmetic (2 decimals, never rounded; discounts)
  carts.py        carts: create, items, discounts, hold, discard
  checkout.py     cart → finalized bill (number, snapshots, payment, credit warnings)
  invoices.py     mark paid (one / many), undo paid, cancel with a credit note
  outstanding.py  customer outstanding / overdue, the Feature 2 credit hook, recompute
  history.py      a wholesale customer's account: items bought, day-by-day history (read only)

Same conventions as the other apps: changes run in transaction.atomic() with
their audit entry, the actor's permission is checked here, rule violations
raise DomainError.
"""
