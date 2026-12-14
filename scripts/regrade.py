"""受控补评命令：把「待评（manual + 空分）」的题目补成有效成绩。

不提供公开 HTTP 接口；由受控运维环境执行。每次补评写入一条 `practice_review`
审计记录，并与作答更新、会话汇总同事务提交；`operationId` 唯一，重放不会重复改分。

用法（项目根目录）：

    python -m scripts.regrade --practice-id pr_xxx --question-id pr_xxx-01 \
        --score 80 --reviewer shiqi --reason "人工核对参考答案后补分"

审计口径（2026-12-13 决策 Q8）：`reviewer` 是操作人自报标识，`host_user` 是执行环境
记录；一期的身份保证范围由 `docs/identity-authorization-adr.md` 说明。
"""

from __future__ import annotations

import argparse
import getpass
import sys
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from contexts.exam_grading.domain.scoring import subjective_is_correct
from contexts.self_practice.domain.aggregation import summarize_grades
from contracts.practice import GradeResult
from shared.infrastructure.db.base import utcnow
from shared.infrastructure.db.models import (
    PracticeAnswer,
    PracticeReview,
    PracticeSession,
)


class RegradeError(Exception):
    """补评前置条件不满足，调用方不得改分。"""


def regrade(
    session: Session,
    *,
    practice_id: str,
    question_id: str,
    score: float,
    reviewer: str,
    reason: str,
    host_user: str | None = None,
    operation_id: str | None = None,
) -> dict[str, Any]:
    """补评一题；返回可审计的结果摘要。"""
    operation_id = operation_id or uuid.uuid4().hex
    reviewer = (reviewer or "").strip()
    reason = (reason or "").strip()
    if not reviewer or not reason:
        raise RegradeError("reviewer 与 reason 必填")

    existing = session.scalar(
        select(PracticeReview).where(PracticeReview.operationId == operation_id)
    )
    if existing is not None:
        if existing.practiceId != practice_id or existing.questionId != question_id:
            raise RegradeError("operationId 已被其他补评占用，拒绝复用到不同题目")
        return {
            "status": "duplicate",
            "operationId": operation_id,
            "reviewId": existing.reviewId,
            "score": float(existing.scoreAfter),
        }

    practice = session.get(PracticeSession, practice_id)
    if practice is None:
        raise RegradeError("练习不存在")
    if practice.status != "submitted":
        raise RegradeError("该练习尚未交卷，不能补评")

    answer = session.scalar(
        select(PracticeAnswer).where(
            PracticeAnswer.practiceId == practice_id,
            PracticeAnswer.questionId == question_id,
        )
    )
    if answer is None:
        raise RegradeError("作答记录不存在")
    if answer.gradingStatus != "manual" or answer.score is not None:
        raise RegradeError("该题不是待评状态，拒绝覆盖已有成绩")

    max_score = float(answer.maxScore or 0.0)
    if max_score <= 0:
        raise RegradeError("题目满分缺失或非法")
    try:
        value = float(score)
    except (TypeError, ValueError) as exc:
        raise RegradeError("score 必须是数字") from exc
    if not 0 <= value <= max_score:
        raise RegradeError(f"score 必须在 0 到 {max_score} 之间")

    before_score = answer.score
    before_status = answer.gradingStatus
    answer.score = round(value, 2)
    answer.isCorrect = subjective_is_correct(value, max_score)
    answer.gradingStatus = "auto"

    rows = session.scalars(
        select(PracticeAnswer).where(PracticeAnswer.practiceId == practice_id)
    ).all()
    total_score, full_score, correct_count = summarize_grades(
        [
            GradeResult(
                questionId=row.questionId,
                isCorrect=bool(row.isCorrect),
                score=row.score,
                maxScore=float(row.maxScore or 0.0),
            )
            for row in rows
        ]
    )
    practice.totalScore = total_score
    practice.correctCount = correct_count
    if practice.fullScore is None:
        practice.fullScore = full_score

    review = PracticeReview(
        reviewId=f"rv_{uuid.uuid4().hex}",
        operationId=operation_id,
        answerId=answer.answerId,
        practiceId=practice_id,
        questionId=question_id,
        reviewer=reviewer,
        hostUser=host_user or getpass.getuser(),
        scoreBefore=before_score,
        scoreAfter=round(value, 2),
        statusBefore=before_status,
        statusAfter="auto",
        reason=reason,
        reviewedAt=utcnow(),
    )
    session.add(review)
    try:
        session.commit()
    except IntegrityError:
        # 并发下同一操作编号同时提交：由唯一约束兜底，回滚后按重复执行处理。
        session.rollback()
        existing = session.scalar(
            select(PracticeReview).where(PracticeReview.operationId == operation_id)
        )
        if existing is None:
            raise
        return {
            "status": "duplicate",
            "operationId": operation_id,
            "reviewId": existing.reviewId,
            "score": float(existing.scoreAfter),
        }
    return {
        "status": "regraded",
        "operationId": operation_id,
        "reviewId": review.reviewId,
        "score": float(review.scoreAfter),
        "totalScore": float(practice.totalScore or 0.0),
        "correctCount": int(practice.correctCount or 0),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="受控补评（写入审计记录）")
    parser.add_argument("--practice-id", required=True)
    parser.add_argument("--question-id", required=True)
    parser.add_argument("--score", required=True, type=float)
    parser.add_argument("--reviewer", required=True)
    parser.add_argument("--reason", required=True)
    parser.add_argument("--operation-id", default=None)
    parser.add_argument("--database-url", default=None, help="覆盖 DATABASE_URL（可选）")
    args = parser.parse_args(argv)

    if args.database_url:
        import os

        os.environ["DATABASE_URL"] = args.database_url

    from shared.infrastructure.db.session import get_engine

    try:
        with Session(get_engine()) as session:
            result = regrade(
                session,
                practice_id=args.practice_id,
                question_id=args.question_id,
                score=args.score,
                reviewer=args.reviewer,
                reason=args.reason,
                operation_id=args.operation_id,
            )
    except RegradeError as exc:
        print(f"拒绝补评：{exc}", file=sys.stderr)
        return 2

    print(
        f"{result['status']} operationId={result['operationId']} "
        f"reviewId={result['reviewId']} score={result['score']} "
        f"totalScore={result.get('totalScore')} correctCount={result.get('correctCount')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
