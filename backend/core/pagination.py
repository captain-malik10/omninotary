from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """25 per page by default; the SPA may request up to 500 rows with ?page_size= for client-side tables."""

    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 500
