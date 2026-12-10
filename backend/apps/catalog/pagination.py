"""
Page sizes for the catalogue lists (your choice): products 15, categories 10,
units 5 per page. `?page=2` moves through the pages; `?page_size=` still
overrides the size up to 200 (e.g. the frontend's drop-downs fetch every
category and unit in one go). The reply is the usual {count, next, previous, results}.
"""

from apps.core.pagination import StandardPagination


class ProductPagination(StandardPagination):
    """GET catalog/products/: 15 per page."""

    page_size = 15


class CategoryPagination(StandardPagination):
    """GET catalog/categories/: 10 per page."""

    page_size = 10


class UnitPagination(StandardPagination):
    """GET catalog/units/: 5 per page."""

    page_size = 5
