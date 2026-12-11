"""Deterministic scoring rules for a single question."""

import ast
from decimal import ROUND_HALF_UP, Decimal
from math import isfinite
from typing import Any

from contexts.exam_grading.domain.errors import InvalidAnswerError, InvalidSnapshotError

_CODE_SYMBOLS = str.maketrans("（）［］｛｝；", "()[]{};")
_QUOTES = frozenset("\"'“”‘’＂＇")


def validate_points(points: float) -> None:
    if not isfinite(points) or points <= 0:
        raise InvalidSnapshotError("points")


def choice_is_correct(answer: Any, reference: Any, option_count: int) -> bool:
    if not reference or not _valid_indices(reference, option_count):
        raise InvalidSnapshotError("referenceAnswer")
    if answer is None:
        return False
    if not _valid_indices(answer, option_count):
        raise InvalidAnswerError("选择题作答应为合法选项下标数组")
    return set(answer) == set(reference)


def _valid_indices(values: Any, option_count: int) -> bool:
    return isinstance(values, list) and all(
        type(value) is int and 0 <= value < option_count for value in values
    )


def count_code_matches(answer: Any, reference: Any, blanks: int) -> int:
    if blanks < 1:
        raise InvalidSnapshotError("blanks")
    if (
        not isinstance(reference, list)
        or len(reference) != blanks
        or not all(isinstance(value, str) and value.strip() for value in reference)
    ):
        raise InvalidSnapshotError("referenceAnswer")
    if answer is None or answer == []:
        return 0
    if (
        not isinstance(answer, list)
        or len(answer) != blanks
        or not all(isinstance(value, str) for value in answer)
    ):
        raise InvalidAnswerError("代码题作答须与空位一一对应，漏填处使用空字符串")
    return sum(
        _code_matches(given, expected) for given, expected in zip(answer, reference, strict=True)
    )


def _code_matches(given: str, expected: str) -> bool:
    given, expected = given.strip(), expected.strip()
    if given == expected:
        return True
    if _QUOTES.intersection(given) or _QUOTES.intersection(expected):
        return False

    given, expected = given.translate(_CODE_SYMBOLS), expected.translate(_CODE_SYMBOLS)
    if given == expected:
        return True
    # Compare the unpunctuated expression regardless of which side supplied the suffix.
    if expected.endswith(";"):
        given, expected = expected, given
    if not given.endswith(";") or given[:-1].rstrip() != expected:
        return False
    if any(character in expected for character in "\r\n#"):
        return False
    try:
        ast.parse(expected, mode="eval")
    except (SyntaxError, ValueError, RecursionError):
        return False
    return True


def subjective_reference_text(reference: Any) -> str:
    if isinstance(reference, str) and reference.strip():
        return reference.strip()
    if (
        isinstance(reference, list)
        and reference
        and all(isinstance(item, str) and item.strip() for item in reference)
    ):
        return "\n".join(f"{index}. {item.strip()}" for index, item in enumerate(reference, 1))
    raise InvalidSnapshotError("referenceAnswer")


def scale_score(points: float, earned: float, available: int) -> float:
    scaled = Decimal(str(points)) * Decimal(str(earned)) / Decimal(available)
    return float(scaled.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def subjective_is_correct(score: float, points: float) -> bool:
    return Decimal(str(score)) >= Decimal(str(points)) * Decimal("0.60")
