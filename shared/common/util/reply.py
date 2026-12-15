"""对话用例通过 yield 输出正文增量，return 返回完整的业务结果。"""

from collections.abc import Generator
from typing import TypeVar

T = TypeVar("T")


def final_reply(reply: Generator[str, None, T]) -> T:
    """同步调用方只取最终结果。"""
    while True:
        try:
            next(reply)
        except StopIteration as end:
            return end.value
