"""Report routes, included at /api/v1/ by config/urls.py: reports/today/, reports/sales-by-day/."""

from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("reports", views.ReportViewSet, basename="report")

urlpatterns = router.urls
