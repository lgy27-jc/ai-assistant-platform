"""ORM 与领域对象之间的映射（只允许 infrastructure 使用）。

domain 层不再 import SQLAlchemy/ORM；application 也不直接构造 ORM 实体。
"""

from __future__ import annotations

from typing import Any

from contracts.practice import Option, Question, QuestionType
from shared.infrastructure.db.models.business import PracticeQuestion


def question_content(question: Question) -> dict[str, Any]:
    """领域题目 -> 内部快照 JSON，API 使用独立白名单投影。"""
    if question.type is QuestionType.INDEFINITE:
        return {
            "stem": question.stem,
            "options": [option.model_dump() for option in question.options],
        }
    if question.type is QuestionType.CODE:
        return {
            "stem": question.stem,
            "code": question.code or "",
            "blanks": question.blanks,
        }
    content: dict[str, Any] = {"stem": question.stem}
    if question.type is QuestionType.SCENARIO:
        content["scenario"] = question.scenario or ""
    if question.gradingRubric is not None:
        content["gradingRubric"] = question.gradingRubric.model_dump()
    return content


def row_to_question(row: PracticeQuestion) -> Question:
    """把 `practice_question` 快照还原成领域 `Question`。"""
    content = row.content if isinstance(row.content, dict) else {}
    options = [
        Option.model_validate(option)
        for option in (content.get("options") or [])
        if isinstance(option, dict)
    ]
    return Question(
        id=row.questionId,
        type=QuestionType(row.questionType),
        stem=str(content.get("stem") or ""),
        options=options,
        code=content.get("code"),
        blanks=int(content.get("blanks") or 0),
        scenario=content.get("scenario"),
        referenceAnswer=row.referenceAnswer,
        gradingRubric=content.get("gradingRubric"),
        explanation=row.explanation or "",
        points=float(row.points or 0.0),
        videoId=row.videoId,
    )
