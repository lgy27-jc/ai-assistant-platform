"""Deterministic scoring rules for a single question."""

from decimal import ROUND_HALF_UP, Decimal
from math import isfinite
from typing import Any


def validate_points(points: float) -> None:
    if not isfinite(points) or points <= 0:
        raise ValueError("批改前必须为题目分配有效的正分值")


def choice_is_correct(answer: Any, reference: Any, option_count: int) -> bool:
    if not reference or not _valid_indices(reference, option_count):
        raise ValueError("选择题快照中的正确选项无效")
    if answer is None:
        return False
    if not _valid_indices(answer, option_count):
        raise ValueError("选择题作答应为合法选项下标数组")
    return set(answer) == set(reference)


def _valid_indices(values: Any, option_count: int) -> bool:
    return isinstance(values, list) and all(
        type(value) is int and 0 <= value < option_count for value in values
    )


def count_code_matches(answer: Any, reference: Any, blanks: int) -> int:
    if (
        blanks < 1
        or not isinstance(reference, list)
        or len(reference) != blanks
        or not all(isinstance(value, str) and value.strip() for value in reference)
    ):
        raise ValueError("代码题快照中的参考答案与空位不匹配")
    if answer is None or answer == []:
        return 0
    if (
        not isinstance(answer, list)
        or len(answer) != blanks
        or not all(isinstance(value, str) for value in answer)
    ):
        raise ValueError("代码题作答须与空位一一对应，漏填处使用空字符串")
    return sum(
        given.strip() == expected.strip() for given, expected in zip(answer, reference, strict=True)
    )


def scale_score(points: float, earned: float, available: int) -> float:
    scaled = Decimal(str(points)) * Decimal(str(earned)) / Decimal(available)
    return float(scaled.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def subjective_is_correct(score: float, points: float) -> bool:
    return Decimal(str(score)) >= Decimal(str(points)) * Decimal("0.60")
