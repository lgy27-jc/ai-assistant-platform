"""题目 ID 重编号（端口契约 §3 / §7）。

生产者只需保证单次返回内 ID 唯一；练习侧落库前统一改成
``{practiceId}-{两位序号}``，作答与回顾都使用重编号后的 ID。
"""

from __future__ import annotations

from collections.abc import Sequence

from contexts.self_practice.domain.ports import Question


def renumber_questions(questions: Sequence[Question], practice_id: str) -> Sequence[Question]:
    """原地重编号，返回同一列表，便于链式调用。"""
    for index, question in enumerate(questions, start=1):
        question.id = f"{practice_id}-{index:02d}"
    return questions
