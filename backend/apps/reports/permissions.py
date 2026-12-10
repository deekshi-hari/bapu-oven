"""
Who may open which report (BACKEND_PLAN.md → F1.3 catalogue; no new codes):
  reports.today  today's figures and cash collection  Owner, Manager, Cashier
  reports.sales  sales for any period                 Owner, Manager
"""

REPORT_PERMISSIONS = {
    "today": "reports.today",
    "sales_by_day": "reports.sales",
}
