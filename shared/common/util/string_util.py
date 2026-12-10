"""零依赖字符串工具。"""

from typing import Any


def is_blank(value: Any) -> bool:
    """`None` 或全空白字符串返回 `True`。"""
    return value is None or (isinstance(value, str) and not value.strip())


def normalize_whitespace(value: str) -> str:
    """折叠连续空白（含换行）为单个空格并去除首尾空白。"""
    return " ".join(value.split())


def truncate(value: str, limit: int, suffix: str = "...") -> str:
    """按字符数截断，截断时追加 `suffix`。"""
    if limit <= 0:
        return ""
    if len(value) <= limit:
        return value
    if len(suffix) >= limit:
        return suffix[:limit]
    return value[: limit - len(suffix)] + suffix


def safe_str(value: Any, default: str = "") -> str:
    """转换为字符串；`None` 返回 `default`。"""
    return default if value is None else str(value)


def mask_phone(value: str | None, *, keep_head: int = 3, keep_tail: int = 4) -> str | None:
    """手机号脱敏（需求 12.3 / FR-028）：`13800000000` -> `138****0000`。"""
    if not value:
        return value
    text = str(value).strip()
    if len(text) <= keep_head + keep_tail:
        return text
    return f"{text[:keep_head]}{'*' * (len(text) - keep_head - keep_tail)}{text[-keep_tail:]}"


def ensure_prefix(value: str, prefix: str) -> str:
    """给路径/键补前缀（重复调用幂等），用于记忆库 key 命名空间。"""
    if value.startswith(prefix):
        return value
    return f"{prefix}{value}"
