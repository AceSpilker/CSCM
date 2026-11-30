"""分页（docs/api.html）：入参 page/page_size，出参 {list,total,page,page_size}。"""
from collections import OrderedDict

from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data):
        return Response(OrderedDict([
            ("list", data),
            ("total", self.page.paginator.count),
            ("page", self.page.number),
            ("page_size", self.get_page_size(self.request)),
        ]))
