"""P0 联测：出题、交卷、评分、回顾与学情（学生端主链）。

每个用例对应验收方案的一个编号，断言失败即该编号不通过。
应用与数据库来自 `tests/conftest.py` 的 `client` / `db_session` 基座。
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from shared.infrastructure.db.models import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)
from tests.acceptance.harness import (
    CHAPTER_ID,
    COURSE_ID,
    COURSE_TITLE,
    MARKER_BODY,
    MARKER_CACHE,
    VIDEO_ID,
    a_day_ago,
    code_block,
    seed_catalog,
    seed_essay_session,
    seed_purchase,
)

STUDENT = "student-a"
OTHER = "student-b"


def _ok(response) -> dict:
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 0, body
    assert body["traceId"], "响应必须带 traceId"
    return body["data"]


def _error(response, status: int, code: int) -> None:
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == code, body


def _types(questions: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for question in questions:
        counts[question["type"]] = counts.get(question["type"], 0) + 1
    return counts


# --------------------------------------------------------------- P0-02 出题


def test_generate_prefers_request_document_and_hides_answers(client, db_session: Session):
    """P0-02：请求正文优先；交卷前响应不含参考答案与解析。"""
    seed_catalog(db_session, content=f"{MARKER_CACHE}：缓存里的正文")
    seed_purchase(db_session, STUDENT)

    data = _ok(
        client.post(
            "/api/v1/practice/generate",
            json={
                "studentId": STUDENT,
                "courseDocument": f"{MARKER_BODY}：请求带来的正文",
                "videos": [{"videoId": VIDEO_ID}],
            },
        )
    )

    questions = data["questions"]
    assert questions, "应当生成题目"
    for question in questions:
        assert "referenceAnswer" not in question
        assert "explanation" not in question
    assert all(question["stem"].startswith("材料来源:body") for question in questions), (
        "出题实际采用了请求正文，而不是缓存正文（同时出现两份材料会被标记为 both）"
    )
    assert round(sum(question["points"] for question in questions), 2) == 100.0


@pytest.mark.parametrize(
    ("with_code", "expected_total", "expected_counts"),
    [
        (True, 27, {"indefinite": 20, "essay": 5, "code": 1, "scenario": 1}),
        (False, 26, {"indefinite": 20, "essay": 5, "scenario": 1}),
    ],
)
def test_chapter_exam_counts_and_total_score(
    client, db_session: Session, login_as, with_code: bool, expected_total: int, expected_counts: dict
):
    """P0-02：章节卷 27/26 题，两套都精确 100.00 分。"""
    seed_catalog(db_session)
    exam_student = f"student-{'code' if with_code else 'plain'}"
    login_as(exam_student)
    seed_purchase(db_session, exam_student)
    content = f"验收素材。\n{code_block()}" if with_code else "验收素材，无合格代码块。"

    data = _ok(
        client.post(
            "/api/v1/practice/chapter-exam",
            json={
                "studentId": exam_student,
                "chapterId": CHAPTER_ID,
                "courseId": COURSE_ID,
                "courseTitle": COURSE_TITLE,
                "videos": [{"videoId": VIDEO_ID, "title": "视频1", "summary": content}],
            },
        )
    )

    questions = data["questions"]
    assert len(questions) == expected_total
    assert _types(questions) == expected_counts
    assert round(sum(question["points"] for question in questions), 2) == 100.0


# --------------------------------------------------------- P0-03 交卷与权限


def _draft_practice(db: Session, *, practice_id="draft-1", markers=("普通样本",)):
    ids = seed_essay_session(
        db, practice_id=practice_id, student_id=STUDENT, markers=list(markers)
    )
    return practice_id, ids


def test_blank_paper_rejected(client, db_session: Session):
    practice_id, question_ids = _draft_practice(db_session)
    response = client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": practice_id,
            "studentId": STUDENT,
            "answers": [{"questionId": question_ids[0], "answer": ""}],
        },
    )
    _error(response, 400, 40000)


def test_grade_rejects_other_student(client, db_session: Session):
    practice_id, question_ids = _draft_practice(db_session, practice_id="draft-own")
    response = client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": practice_id,
            "studentId": OTHER,
            "answers": [{"questionId": question_ids[0], "answer": "我的作答"}],
        },
    )
    _error(response, 403, 40300)


def test_grade_rejects_foreign_question(client, db_session: Session):
    practice_id, _ = _draft_practice(db_session, practice_id="draft-a")
    _, other_ids = _draft_practice(db_session, practice_id="draft-b")
    response = client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": practice_id,
            "studentId": STUDENT,
            "answers": [{"questionId": other_ids[0], "answer": "我的作答"}],
        },
    )
    _error(response, 400, 40000)


def test_invalid_snapshot_grades_nothing_and_keeps_session(client, db_session: Session):
    """一道合法分值与一道零分值同卷：预检失败时整卷零写入。"""
    practice_id = "draft-zero"
    question_ids = seed_essay_session(
        db_session,
        practice_id=practice_id,
        student_id=STUDENT,
        markers=["正常样本", "坏分值样本"],
        points=100.0,
    )
    broken = db_session.get(PracticeQuestion, question_ids[1])
    assert broken is not None
    broken.points = 0.0
    db_session.commit()

    response = client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": practice_id,
            "studentId": STUDENT,
            "answers": [
                {"questionId": question_ids[0], "answer": "正常作答"},
                {"questionId": question_ids[1], "answer": "正常作答"},
            ],
        },
    )
    _error(response, 500, 50000)
    db_session.expire_all()
    session = db_session.get(PracticeSession, practice_id)
    assert session is not None and session.status == "in_progress"
    assert db_session.scalar(select(func.count()).select_from(PracticeAnswer)) == 0


def test_read_side_requires_login_and_blocks_cross_student(client, db_session: Session, login_as):
    """P0-03b：读侧必须登录，且不能读他人数据（接入 token 后的新语义）。

    旧版本记录过「无凭据仅凭 studentId 可读」的缺口；练习历史与学情接入鉴权后，
    匿名请求应 401，本人读自己 200，冒用他人 studentId 应 403。
    """
    from contexts.self_practice.interface.dependencies import get_identity

    own_ids = seed_essay_session(
        db_session, practice_id="a-done", student_id=STUDENT, markers=["零分样本"]
    )
    other_ids = seed_essay_session(
        db_session, practice_id="b-done", student_id=OTHER, markers=["零分样本"]
    )
    for practice_id, question_ids in (("a-done", own_ids), ("b-done", other_ids)):
        login_as(STUDENT if practice_id == "a-done" else OTHER)
        _ok(
            client.post(
                "/api/v1/practice/grade",
                json={
                    "practiceId": practice_id,
                    "studentId": STUDENT if practice_id == "a-done" else OTHER,
                    "answers": [{"questionId": question_ids[0], "answer": "作答"}],
                },
            )
        )

    # 匿名请求：无登录凭证应被拒。
    client.app.dependency_overrides.pop(get_identity, None)
    response = client.get("/api/v1/practice/history", params={"studentId": STUDENT})
    _error(response, 401, 40100)

    # 本人读自己：200。
    login_as(STUDENT)
    own_history = _ok(client.get("/api/v1/practice/history", params={"studentId": STUDENT}))
    assert [item["practiceId"] for item in own_history["sessions"]] == ["a-done"]

    # 冒用他人 studentId：身份与凭证不一致 → 403。
    _error(
        client.get("/api/v1/practice/history", params={"studentId": OTHER}), 403, 40300
    )

    # 学情接口已接同一套 get_identity：本人 200、冒用他人 403、匿名 401。
    login_as(STUDENT)
    assert _ok(client.get(f"/api/v1/analytics/student/{STUDENT}"))["profile"]
    _error(client.get(f"/api/v1/analytics/student/{OTHER}"), 403, 40300)

    client.app.dependency_overrides.pop(get_identity, None)
    _error(client.get(f"/api/v1/analytics/student/{STUDENT}"), 401, 40100)


# ------------------------------------------------- P0-04 评分、回顾与学情


def test_scores_persist_and_analytics_match(client, db_session: Session):
    """P0-04：两道 100 分主观题得 100/0，加一条待评空分；学情两项均为 50%。"""
    full_ids = seed_essay_session(
        db_session, practice_id="paper-full", student_id=STUDENT, markers=["满分样本"]
    )
    zero_ids = seed_essay_session(
        db_session, practice_id="paper-zero", student_id=STUDENT, markers=["零分样本"]
    )
    pending_ids = seed_essay_session(
        db_session, practice_id="paper-pending", student_id=STUDENT, markers=["待评样本"]
    )

    full = _ok(
        client.post(
            "/api/v1/practice/grade",
            json={
                "practiceId": "paper-full",
                "studentId": STUDENT,
                "answers": [{"questionId": full_ids[0], "answer": "完整作答"}],
            },
        )
    )
    zero = _ok(
        client.post(
            "/api/v1/practice/grade",
            json={
                "practiceId": "paper-zero",
                "studentId": STUDENT,
                "answers": [{"questionId": zero_ids[0], "answer": "错误作答"}],
            },
        )
    )
    pending = _ok(
        client.post(
            "/api/v1/practice/grade",
            json={
                "practiceId": "paper-pending",
                "studentId": STUDENT,
                "answers": [{"questionId": pending_ids[0], "answer": "待评作答"}],
            },
        )
    )

    assert full["totalScore"] == 100.0 and full["correctCount"] == 1
    assert zero["totalScore"] == 0.0 and zero["correctCount"] == 0
    # 待评题：逐题 score 为 null、needsManualReview 为真；卷面汇总只累加有效分，故为 0.0。
    # 页面必须靠 needsManualReview / gradingStatus 区分「待评」与「零分」。
    assert pending["results"][0]["score"] is None
    assert pending["results"][0]["needsManualReview"] is True
    assert pending["totalScore"] == 0.0

    db_session.expire_all()
    answers = {
        row.practiceId: row
        for row in db_session.scalars(
            select(PracticeAnswer).order_by(PracticeAnswer.practiceId)
        )
    }
    assert answers["paper-full"].score == 100.0
    assert answers["paper-full"].gradingStatus == "auto"
    assert answers["paper-zero"].score == 0.0
    assert answers["paper-pending"].score is None
    assert answers["paper-pending"].gradingStatus == "manual"

    history = _ok(client.get("/api/v1/practice/history", params={"studentId": STUDENT}))
    by_id = {item["practiceId"]: item for item in history["sessions"]}
    assert set(by_id) == {"paper-full", "paper-zero", "paper-pending"}
    assert by_id["paper-full"]["totalScore"] == 100.0
    assert by_id["paper-full"]["correctCount"] == 1
    assert by_id["paper-zero"]["totalScore"] == 0.0
    assert by_id["paper-zero"]["correctCount"] == 0
    assert by_id["paper-pending"]["totalScore"] == 0.0

    db_session.expire_all()
    sessions = {
        row.practiceId: row for row in db_session.scalars(select(PracticeSession))
    }
    assert sessions["paper-full"].totalScore == 100.0
    assert sessions["paper-full"].fullScore == 100.0
    assert sessions["paper-zero"].totalScore == 0.0

    analytics = _ok(client.get(f"/api/v1/analytics/student/{STUDENT}"))
    profile = analytics["profile"]
    assert profile["overallAccuracy"] == 0.5
    assert profile["subjectiveAverageScore"] == 0.5


# ------------------------------------------------------------- P1-01 配额


def test_practice_daily_quota_rejects_third_request(client, db_session: Session):
    seed_catalog(db_session)
    seed_purchase(db_session, STUDENT)
    payload = {
        "studentId": STUDENT,
        "courseDocument": "配额素材",
        "videos": [{"videoId": VIDEO_ID}],
    }
    _ok(client.post("/api/v1/practice/generate", json=payload))
    _ok(client.post("/api/v1/practice/generate", json=payload))
    _error(client.post("/api/v1/practice/generate", json=payload), 429, 42900)


def test_previous_day_sessions_do_not_consume_quota(client, db_session: Session):
    seed_catalog(db_session)
    seed_purchase(db_session, STUDENT)
    for index in range(2):
        db_session.add(
            PracticeSession(
                practiceId=f"old-{index}",
                studentId=STUDENT,
                courseId=COURSE_ID,
                courseTitle=COURSE_TITLE,
                chapterId=CHAPTER_ID,
                videoIds=[VIDEO_ID],
                sessionType="practice",
                status="submitted",
                startedAt=a_day_ago(),
                submittedAt=a_day_ago(),
                totalScore=0.0,
                fullScore=100.0,
                correctCount=0,
                questionCount=1,
            )
        )
    db_session.commit()

    data = _ok(
        client.post(
            "/api/v1/practice/generate",
            json={
                "studentId": STUDENT,
                "courseDocument": "配额素材",
                "videos": [{"videoId": VIDEO_ID}],
            },
        )
    )
    assert data["practiceId"]


# ------------------------------------------------------- P0-00 跨源与幂等


def test_cors_preflight_allows_local_spa(client):
    """默认 CORS_ORIGINS=*（见 shared/infrastructure/config.py），预检应放行。"""
    response = client.options(
        "/api/v1/practice/courses",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200, response.text
    allow_methods = response.headers.get("access-control-allow-methods", "")
    assert "GET" in allow_methods
    assert response.headers.get("access-control-allow-origin") in {"*", "http://127.0.0.1:5173"}


def test_second_submission_is_rejected_as_duplicate(client, db_session: Session):
    practice_id, question_ids = _draft_practice(db_session, practice_id="draft-dup")
    payload = {
        "practiceId": practice_id,
        "studentId": STUDENT,
        "answers": [{"questionId": question_ids[0], "answer": "我的作答"}],
    }
    _ok(client.post("/api/v1/practice/grade", json=payload))
    _error(client.post("/api/v1/practice/grade", json=payload), 409, 40910)
