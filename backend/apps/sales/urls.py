"""
Billing routes, included at /api/v1/ by config/urls.py (see views.py for the list):

  sales/carts/ ...   sales/invoices/ ...   sales/credit-notes/ ...
  sales/outstanding/ ...   sales/sequences/
  customers/{id}/account/   customers/{id}/purchases/   (Feature 4; next to the
  customers app's own customers/... routes, which don't use these paths)
"""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("carts", views.CartViewSet, basename="cart")
router.register("invoices", views.InvoiceViewSet, basename="invoice")
router.register("credit-notes", views.CreditNoteViewSet, basename="creditnote")
router.register("outstanding", views.OutstandingViewSet, basename="outstanding")
router.register("sequences", views.SequenceViewSet, basename="sequence")

# Only detail actions, so this router adds just customers/{id}/account/ and
# customers/{id}/purchases/ (url names customer-history-account / -purchases).
customer_router = SimpleRouter()
customer_router.register("customers", views.CustomerHistoryViewSet, basename="customer-history")

urlpatterns = [path("sales/", include(router.urls)), *customer_router.urls]
