"""统一 ID 生成：避免各领域自造 `pr_xxx` / uuid 混用。"""

import secrets
import uuid


def new_id(prefix: str | None = None, *, length: int = 12) -> str:
    """生成短 ID，例如 `new_id("pr")` -> `pr_3f9a1c2b7d4e`。

    :param prefix: 业务前缀（练习 pr / 题目 q / 作答 a / 会话 m ...），自动去掉尾部下划线。
    :param length: 随机段长度（十六进制字符数），默认 12。
    """
    if length <= 0:
        raise ValueError("length 必须为正数")
    raw = secrets.token_hex((length + 1) // 2)[:length]
    if not prefix:
        return raw
    return f"{prefix.rstrip('_')}_{raw}"


def new_uuid() -> str:
    """标准 UUID4 字符串（无连字符），用于需要全局唯一的场景。"""
    return uuid.uuid4().hex
