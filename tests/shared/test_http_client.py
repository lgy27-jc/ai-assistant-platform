"""外部 HTTP 封装：重试、错误转换、降级。"""

import httpx
import pytest

from shared.common.exception import ExternalServiceError
from shared.infrastructure.http.client import HttpClient


def test_retries_5xx_then_succeeds():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(500)
        return httpx.Response(200, json={"ok": True})

    with HttpClient("https://example.test", retries=1, transport=httpx.MockTransport(handler)) as client:
        assert client.get_json("/a") == {"ok": True}
    assert calls == ["/a", "/a"]


def test_4xx_raises_external_service_error():
    transport = httpx.MockTransport(lambda request: httpx.Response(404))
    with HttpClient("https://example.test", transport=transport) as client:
        with pytest.raises(ExternalServiceError):
            client.get_json("/missing")


def test_try_request_json_degrades_to_none():
    transport = httpx.MockTransport(lambda request: httpx.Response(500))
    with HttpClient("https://example.test", retries=0, transport=transport) as client:
        assert client.try_request_json("GET", "/down") is None
