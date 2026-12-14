"""外部 HTTP 调用封装：超时 + 重试一次 + 降级（需求 11.1）。

用于课程分类树、课程列表、VIP 上报等外部系统对接；不要在领域里散写 httpx。

```python
data = get_json(url, params={"id": cid}, timeout=5)
if data is None:      # try_get_json：外部挂了也继续降级
    ...
```
"""

import logging
import time
from collections.abc import Mapping
from typing import Any

import httpx

from shared.common.exception import ExternalServiceError

logger = logging.getLogger(__name__)


class HttpClient:
    """轻量 JSON 客户端：连接复用、超时、有限重试。"""

    def __init__(
        self,
        base_url: str = "",
        *,
        timeout: float = 10.0,
        retries: int = 1,
        headers: Mapping[str, str] | None = None,
        transport: httpx.BaseTransport | None = None,
        trust_env: bool = True,
    ) -> None:
        self.timeout = timeout
        self.retries = max(retries, 0)
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            headers=dict(headers or {}),
            transport=transport,
            # 某些开发机存在系统级代理，读取环境代理会导致上游 TLS 握手失败（EOF in violation
            # of protocol）；直连上游时显式关闭可规避。默认 True 保持其它调用方行为不变。
            trust_env=trust_env,
        )

    def request_json(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: Any = None,
        headers: Mapping[str, str] | None = None,
    ) -> Any:
        """发起请求并返回 JSON；重试后仍失败抛 `ExternalServiceError`。"""
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                response = self._client.request(
                    method,
                    path,
                    params=params,
                    json=json_body,
                    headers=dict(headers or {}),
                )
                if response.status_code >= 500:
                    last_error = ExternalServiceError(
                        "外部服务异常",
                        details={"url": path, "status": response.status_code},
                    )
                    if attempt < self.retries:
                        time.sleep(0.2 * (attempt + 1))
                        continue
                    raise last_error
                if response.status_code >= 400:
                    raise ExternalServiceError(
                        "外部服务返回错误",
                        details={"url": path, "status": response.status_code},
                    )
                return response.json()
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt < self.retries:
                    time.sleep(0.2 * (attempt + 1))
                    continue
            except ValueError as exc:  # JSON 解析失败
                raise ExternalServiceError(
                    "外部服务返回非 JSON", details={"url": path}
                ) from exc

        logger.warning("external request failed", extra={"path": path, "error": str(last_error)})
        raise ExternalServiceError("外部服务暂时不可用，请稍后重试", details={"url": path})

    def try_request_json(self, method: str, path: str, **kwargs: Any) -> Any | None:
        """降级版本：失败只记日志并返回 None，不打断主流程。"""
        try:
            return self.request_json(method, path, **kwargs)
        except ExternalServiceError:
            return None

    def get_json(self, path: str, **kwargs: Any) -> Any:
        return self.request_json("GET", path, **kwargs)

    def post_json(self, path: str, **kwargs: Any) -> Any:
        return self.request_json("POST", path, **kwargs)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "HttpClient":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()


def get_json(url: str, **kwargs: Any) -> Any:
    """一次性 GET（不需要连接复用时使用）。"""
    with HttpClient() as client:
        return client.get_json(url, **kwargs)


def get_json_or_none(url: str, **kwargs: Any) -> Any | None:
    """GET 的降级版本：失败返回 None。"""
    with HttpClient() as client:
        return client.try_request_json("GET", url, **kwargs)
