"""Paginación de la API v1 (NFR-R8): por cursor, estable bajo inserciones y O(página)."""

from rest_framework.pagination import CursorPagination


class V1CursorPagination(CursorPagination):
    page_size = 50
    max_page_size = 200
    page_size_query_param = "limit"
    ordering = "-id"
