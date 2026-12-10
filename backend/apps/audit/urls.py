"""
Routes for the audit app, included at /api/v1/ by config/urls.py.

/api/v1/audit-logs/        GET list (filters: audit/filters.py)   Owner: audit.view
/api/v1/audit-logs/{id}/   GET one entry
"""

from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("audit-logs", views.AuditLogViewSet, basename="auditlog")

urlpatterns = router.urls
