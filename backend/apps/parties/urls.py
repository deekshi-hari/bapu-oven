"""
Customer routes, included at /api/v1/ by config/urls.py:

  customers/   customers/{id}/   customers/{id}/deactivate/   customers/{id}/activate/
  customers/{id}/credit/ (GET, PATCH)   customers/walk-in/   customers/export/
  customers/import-template/   customers/import/
"""

from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("customers", views.CustomerViewSet, basename="customer")

urlpatterns = router.urls
