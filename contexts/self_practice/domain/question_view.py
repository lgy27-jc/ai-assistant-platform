"""题目在领域对象与 API JSON 之间的纯映射。

保持 camelCase 字段名，避免前端二次映射；出题响应不返回参考答案与解析，
提交/回顾响应才返回。本模块不依赖 ORM/数据库。
"""

from __future__ import annotations

from typing import Any

from contexts.self_practice.domain.answers import empty_answer
from contexts.self_practice.domain.ports import GradeResult, Question, QuestionType
from contexts.self_practice.domain.repository import AnswerState


def question_to_api(question: Question) -> dict[str, Any]:
    """出题响应中的单题结构（不含 referenceAnswer / explanation）。"""
    return {
        "id": question.id,
        "type": question.type.value,
        "stem": question.stem,
        "options": [option.model_dump() for option in question.options],
        "code": question.code,
        "blanks": question.blanks,
        "scenario": question.scenario,
        "points": round(float(question.points), 2),
        "videoId": question.videoId,
    }


def reference_text(question: Question) -> str:
    """把结构化参考答案转成前端可直接展示的文本。"""
    answer = question.referenceAnswer
    if answer is None:
        return ""

    if question.type is QuestionType.INDEFINITE:
        if isinstance(answer, (list, tuple)):
            labels = []
            for index in answer:
                if (
                    isinstance(index, int)
                    and not isinstance(index, bool)
                    and 0 <= index < len(question.options)
                ):
                    labels.append(question.options[index].label)
                else:
                    labels.append(str(index))
            return "、".join(labels)
        return str(answer)

    if question.type is QuestionType.CODE:
        if isinstance(answer, (list, tuple)):
            return "；".join(
                f"第{index}空：{value}" for index, value in enumerate(answer, start=1)
            )
        return str(answer)

    if isinstance(answer, (list, tuple)):
        return "；".join(str(item) for item in answer if str(item).strip())
    return str(answer)


def build_grade_item(question: Question, grade: GradeResult) -> dict[str, Any]:
    """提交判分响应中的单题结果。"""
    return {
        "questionId": question.id,
        "isCorrect": grade.isCorrect,
        "score": grade.score,
        "maxScore": grade.maxScore,
        "feedback": grade.feedback,
        "needsManualReview": grade.needsManualReview,
        "reference": reference_text(question),
        "referenceAnswer": question.referenceAnswer,
        "explanation": question.explanation,
    }


def build_detail_item(
    question: Question,
    answer_row: AnswerState | None,
) -> dict[str, Any]:
    """回顾详情的单题结构：题目快照 + 学生作答 + 判分结果。"""
    answer = (
        answer_row.answer
        if answer_row is not None
        else empty_answer(question.type, blanks=question.blanks)
    )
    return {
        "questionId": question.id,
        "type": question.type.value,
        "stem": question.stem,
        "options": [option.model_dump() for option in question.options],
        "code": question.code,
        "blanks": question.blanks,
        "scenario": question.scenario,
        "points": round(float(question.points), 2),
        "videoId": question.videoId,
        "answer": answer,
        "isCorrect": bool(answer_row.is_correct) if answer_row is not None else False,
        "score": answer_row.score if answer_row is not None else None,
        "maxScore": (
            answer_row.max_score
            if answer_row is not None and answer_row.max_score is not None
            else round(float(question.points), 2)
        ),
        "feedback": (answer_row.feedback or "") if answer_row is not None else "",
        "needsManualReview": (
            answer_row.grading_status == "manual" if answer_row is not None else False
        ),
        "reference": reference_text(question),
        "referenceAnswer": question.referenceAnswer,
        "explanation": question.explanation,
    }
