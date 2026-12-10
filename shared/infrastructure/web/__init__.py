"""统一 Web 响应、分页与 SSE。"""

from shared.infrastructure.web.pagination import (
    PageQuery,
    PageResult,
    page_params,
    paginate_items,
    paginate_query,
)
from shared.infrastructure.web.response import ApiResponse, fail, ok
from shared.infrastructure.web.sse import sse_event, sse_response

__all__ = [
    "ApiResponse",
    "ok",
    "fail",
    "PageQuery",
    "PageResult",
    "page_params",
    "paginate_items",
    "paginate_query",
    "sse_event",
    "sse_response",
]
