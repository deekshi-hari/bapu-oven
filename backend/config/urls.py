from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

# Everything under /api/v1/. Each app's urls.py lists its own routes.
api_v1 = [
    path("", include("apps.core.urls")),  # health/
    path("", include("apps.accounts.urls")),  # auth/..., users/..., roles/...
    path("", include("apps.audit.urls")),  # audit-logs/...
    path("", include("apps.catalog.urls")),  # catalog/units/, categories/, products/...
    path("", include("apps.parties.urls")),  # customers/...
    path("", include("apps.sales.urls")),  # sales/carts/, invoices/, credit-notes/, ...
    path("", include("apps.reports.urls")),  # reports/today/, reports/sales-by-day/
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_v1)),
]

if settings.API_DOCS_ENABLED:
    urlpatterns += [
        path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
        # Swagger UI: interactive, "Try it out" + "Authorize" with a JWT.
        path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="api-docs"),
        # ReDoc: read-only, easier to read end to end.
        path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="api-redoc"),
    ]

admin.site.site_header = "Bakery Management"
admin.site.site_title = "Bakery Management"
