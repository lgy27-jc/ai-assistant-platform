"""整卷成绩汇总（确定性计算）。"""

from __future__ import annotations

from collections.abc import Sequence

from contexts.self_practice.domain.ports import GradeResult


def summarize_grades(results: Sequence[GradeResult]) -> tuple[float, float, int]:
    """返回 ``(totalScore, fullScore, correctCount)``。

    - 待复核题的 ``score`` 为 None，按 0 计入已判部分；
    - ``fullScore`` 是整卷满分（正常情况下为 100）。
    """
    total_score = round(
        sum(float(result.score or 0.0) for result in results),
        2,
    )
    full_score = round(sum(float(result.maxScore) for result in results), 2)
    correct_count = sum(1 for result in results if result.isCorrect)
    return total_score, full_score, correct_count
