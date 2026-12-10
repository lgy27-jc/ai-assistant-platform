"""外部 HTTP 调用封装。"""

from shared.infrastructure.http.client import HttpClient, get_json, get_json_or_none

__all__ = ["HttpClient", "get_json", "get_json_or_none"]
