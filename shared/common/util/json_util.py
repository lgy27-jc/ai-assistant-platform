"""零依赖 JSON 工具，含 LLM 输出解析辅助函数。"""

import json
from typing import Any


def dumps(data: Any, *, ensure_ascii: bool = False, indent: int | None = None) -> str:
    """序列化为 JSON 字符串，默认保留中文原样。"""
    return json.dumps(data, ensure_ascii=ensure_ascii, indent=indent, default=str)


def loads(text: str, default: Any = None) -> Any:
    """反序列化；失败时返回 ``default`` 而不抛异常。"""
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return default


def extract_json(text: str, *, expected: type | None = None) -> Any:
    """从 LLM 回复中抽取第一个完整 JSON 对象或数组。

    兼容 `````json ... ````` 代码块与前后包裹的说明文字。找不到合法 JSON 时
    返回 ``None``，调用方据此决定重试或丢弃，避免把整段自然语言塞进解析器。

    :param expected: 可选，期望类型（``dict`` / ``list``），类型不符返回 ``None``。
    """
    if not isinstance(text, str) or not text.strip():
        return None

    decoder = json.JSONDecoder()
    # 依次尝试从每个 '{' / '[' 位置解析，取第一个成功且类型匹配的结果。
    for index, char in enumerate(text):
        if char not in "{[":
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
        except (json.JSONDecodeError, ValueError):
            continue
        if expected is not None and not isinstance(value, expected):
            # 第一个合法 JSON 类型不符就不继续向内搜寻，避免把嵌套片段误当结果。
            return None
        return value
    return None


def extract_json_object(text: str) -> dict[str, Any] | None:
    """抽取第一个 JSON 对象，找不到返回 ``None``。"""
    value = extract_json(text, expected=dict)
    return value
