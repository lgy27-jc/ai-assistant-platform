"""LLM 端口与结果类型。"""

from typing import Protocol


class LLMResult:
    """LLM 调用结果（待补充字段）。"""


class LLMPort(Protocol):
    """LLM 调用抽象。"""
