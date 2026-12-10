"""
Catalogue routes, included at /api/v1/ by config/urls.py:

  catalog/units/        catalog/units/{id}/        .../{id}/deactivate/  .../{id}/activate/
  catalog/categories/   catalog/categories/{id}/   ... + catalog/categories/reorder/
  catalog/products/     catalog/products/{id}/     ... + screen/, bulk-price-update/,
                                                   export/, import-template/, import/
"""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("units", views.UnitViewSet, basename="unit")
router.register("categories", views.CategoryViewSet, basename="category")
router.register("products", views.ProductViewSet, basename="product")

urlpatterns = [path("catalog/", include(router.urls))]
