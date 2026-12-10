"""结构化日志（structlog + 标准库 logging）。

在 ``api/main.py::create_app`` 中调用 ``configure_logging()`` 生效；
领域代码直接用 ``get_logger(__name__)`` 即可，日志自动带 traceId。
"""

import logging
from collections.abc import MutableMapping
from typing import Any

import structlog

from shared.infrastructure.observability.tracing import trace_id


def _add_trace_id(
    logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    current = trace_id.get()
    if current:
        event_dict.setdefault("traceId", current)
    return event_dict


def configure_logging(level: int = logging.INFO) -> None:
    """配置 JSON 结构化日志，可重复调用。"""
    logging.basicConfig(level=level, format="%(message)s", force=True)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            _add_trace_id,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None) -> Any:
    return structlog.get_logger(name)
