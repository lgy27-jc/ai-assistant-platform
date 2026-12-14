"""验收联测共用件：脚本化模型应答与造数。

只服务于 `tests/acceptance`，不进生产路径。应用装配、数据库与测试客户端
一律复用 `tests/conftest.py` 的基座；这里只提供确定性应答与固定夹具数据。
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from shared.infrastructure.db.base import utcnow
from shared.infrastructure.db.models import (
    Chapter,
    Course,
    PracticeQuestion,
    PracticeSession,
    StudentCourse,
    Video,
)

GENERATION = re.compile(r"生成 (\d+) 道(不定项选择题|论述题|场景分析题)")

COURSE_ID = "course-1"
COURSE_TITLE = "验收课程"
CHAPTER_ID = "chapter-1"
VIDEO_ID = "video-1"

MARKER_BODY = "请求正文标记"
MARKER_CACHE = "缓存标记"

_OPTIONS = [
    {"label": "A", "text": "脚本选项A"},
    {"label": "B", "text": "脚本选项B"},
    {"label": "C", "text": "脚本选项C"},
    {"label": "D", "text": "脚本选项D"},
]


def make_responder(
    *,
    scores: dict[str, float] | None = None,
    fail_markers: Iterable[str] = (),
) -> Callable[..., str]:
    """构造脚本模型应答。

    - 出题：识别「生成 N 道 X」，返回带来源标记与唯一题干的题目；
    - 批改：从证据 JSON 的「题干」识别标记，返回预设分数或抛错。
    """
    scores = scores or {}
    failing = set(fail_markers)
    counter = {"n": 0}

    def respond(prompt: str, **kwargs: Any) -> str:
        text = prompt.split("【纠正】")[0].strip()
        if text.startswith("{") and '"题干"' in text:
            return _grade_reply(json.loads(text), scores=scores, failing=failing)

        match = GENERATION.search(prompt)
        if match is None:
            return json.dumps({"questions": []}, ensure_ascii=False)

        count, kind = int(match.group(1)), match.group(2)
        has_body = MARKER_BODY in prompt
        has_cache = MARKER_CACHE in prompt
        if has_body and has_cache:
            source = "both"
        elif has_body:
            source = "body"
        elif has_cache:
            source = "cache"
        else:
            source = "unknown"

        questions: list[dict[str, Any]] = []
        for _ in range(count):
            counter["n"] += 1
            questions.append(_question(kind, f"材料来源:{source}-第{counter['n']}题"))
        return json.dumps({"questions": questions}, ensure_ascii=False)

    return respond


def _grade_reply(
    payload: dict[str, Any],
    *,
    scores: dict[str, float],
    failing: set[str],
) -> str:
    stem = str(payload.get("题干") or "")
    for marker in failing:
        if marker in stem:
            raise RuntimeError(f"scripted grading failure: {marker}")
    for marker, score in scores.items():
        if marker in stem:
            return json.dumps(
                {"score": score, "feedback": f"脚本评分 {score}"}, ensure_ascii=False
            )
    return json.dumps({"score": 60.0, "feedback": "脚本评分 60"}, ensure_ascii=False)


def _question(kind: str, stem: str) -> dict[str, Any]:
    base: dict[str, Any] = {"stem": stem, "explanation": "脚本解析"}
    if kind == "不定项选择题":
        return {
            **base,
            "options": [dict(option) for option in _OPTIONS],
            "correctLabels": ["A", "C"],
        }
    if kind == "论述题":
        return {**base, "referenceAnswer": ["要点一", "要点二"]}
    return {
        **base,
        "scenario": "脚本场景",
        "referenceAnswer": ["要点一", "要点二"],
    }


def seed_catalog(session: Session, *, content: str = "默认素材") -> None:
    """写入一门课、一章、一个视频；`content` 同时作为缓存正文。"""
    session.add(Course(courseId=COURSE_ID, title=COURSE_TITLE, sortOrder=0))
    session.add(
        Chapter(
            chapterId=CHAPTER_ID,
            courseId=COURSE_ID,
            title="第一章",
            sortOrder=0,
            contentMd=content,
        )
    )
    session.add(
        Video(
            videoId=VIDEO_ID,
            chapterId=CHAPTER_ID,
            courseId=COURSE_ID,
            title="视频1",
            durationSeconds=2700,
            sortOrder=0,
            contentMd=content,
            summary=content[:120],
        )
    )
    session.commit()


def seed_purchase(
    session: Session, student_id: str, course_id: str = COURSE_ID
) -> StudentCourse:
    """给学员补一条已购记录（v1.5 出题/考试准入前置）。"""
    row = StudentCourse(
        id=f"acc-{student_id}-{course_id}"[:64],
        studentId=student_id,
        courseId=course_id,
        purchasedAt=utcnow(),
    )
    session.add(row)
    session.commit()
    return row


def seed_essay_session(
    session: Session,
    *,
    practice_id: str,
    student_id: str,
    markers: Sequence[str],
    points: float = 100.0,
) -> list[str]:
    """直接写入一份「只有论述题」的草稿卷，返回题目 ID 列表。"""
    question_ids = [f"{practice_id}-q{index + 1}" for index in range(len(markers))]
    session.add(
        PracticeSession(
            practiceId=practice_id,
            studentId=student_id,
            courseId=COURSE_ID,
            courseTitle=COURSE_TITLE,
            chapterId=None,
            videoIds=[],
            sessionType="practice",
            status="in_progress",
            startedAt=utcnow(),
            submittedAt=None,
            submitStartedAt=None,
            totalScore=None,
            fullScore=round(points * len(markers), 2),
            correctCount=None,
            questionCount=len(markers),
        )
    )
    for marker, question_id in zip(markers, question_ids, strict=True):
        session.add(
            PracticeQuestion(
                questionId=question_id,
                practiceId=practice_id,
                videoId=None,
                questionType="essay",
                content={"stem": f"【{marker}】请说明本题的关键要点"},
                referenceAnswer=["要点一", "要点二"],
                explanation="脚本解析",
                points=points,
                status="active",
            )
        )
    session.commit()
    return question_ids


def code_block(lines: int = 16) -> str:
    """生成一段可被判为合格代码块的内容（默认 16 行，门槛 15 行）。"""
    body = "\n".join(f"    value_{index} = compute({index})" for index in range(lines - 2))
    return f"```python\ndef run():\n{body}\n    return True\n```"


def a_day_ago() -> datetime:
    return utcnow() - timedelta(days=1)
