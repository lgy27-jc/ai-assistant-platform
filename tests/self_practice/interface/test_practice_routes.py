"""练习/章节考试 API 冒烟测试（override 出题与批改端口，不触网）。"""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from composition.dependencies import grading_adapter_dep, question_adapter_dep
from contexts.self_practice.interface.dependencies import get_identity
from shared.common.util.date_util import utcnow
from shared.infrastructure.auth.mbz_identity import MbzIdentity
from shared.infrastructure.db.models.business import PracticeAnswer, PracticeSession
from shared.infrastructure.db.models.sync_cache import (
    Course,
    StudentCourse,
    StudentVideoProgress,
    Video,
)
from tests.self_practice.application.test_practice_service import (
    FakeGrading,
    FakeQuestionGen,
)


def _seed(db_session) -> None:
    db_session.add(Course(courseId="c_1", title="Python 基础"))
    db_session.add(StudentCourse(id="sc_1", studentId="stu_1", courseId="c_1"))
    db_session.add_all(
        [
            Video(
                videoId="v1",
                chapterId="ch_1",
                courseId="c_1",
                title="变量",
                durationSeconds=600,
                contentMd="# 变量",
                summary="变量与类型",
                sortOrder=1,
            ),
            Video(
                videoId="v2",
                chapterId="ch_1",
                courseId="c_1",
                title="函数",
                durationSeconds=600,
                contentMd="# 函数",
                summary="函数定义",
                sortOrder=2,
            ),
            StudentVideoProgress(
                id="p1",
                studentId="stu_1",
                videoId="v1",
                chapterId="ch_1",
                completedAt=utcnow(),
            ),
        ]
    )
    db_session.commit()


def _override(client, generator: FakeQuestionGen, grading: FakeGrading) -> None:
    client.app.dependency_overrides[question_adapter_dep] = lambda: generator
    client.app.dependency_overrides[grading_adapter_dep] = lambda: grading


@pytest.fixture(autouse=True)
def _fake_identity(client):
    """路由测试默认以 stu_1 登录；鉴权用例可在测试内覆盖/移除。"""
    client.app.dependency_overrides[get_identity] = lambda: MbzIdentity(studentId="stu_1")
    yield


def test_available_videos_route(client, db_session):
    _seed(db_session)
    _override(client, FakeQuestionGen(), FakeGrading())

    body = client.get("/api/v1/practice/available-videos", params={"studentId": "stu_1"}).json()
    assert body["code"] == 0
    # 默认全部视频视为已看完，不再按 student_video_progress 过滤。
    assert [video["videoId"] for video in body["data"]["videos"]] == ["v1", "v2"]


def test_requires_login(client):
    """没有 token 时不能靠客户端 studentId 放行。"""
    client.app.dependency_overrides.pop(get_identity, None)

    for path in ("/courses", "/unfinished", "/pr_example/resume"):
        response = client.get(
            f"/api/v1/practice{path}",
            params={"studentId": "stu_1", "sessionType": "practice"},
        )
        assert response.status_code == 401
        assert response.json()["code"] == 40100


def test_claimed_student_id_must_match_token(client, db_session):
    _seed(db_session)
    _override(client, FakeQuestionGen(), FakeGrading())

    response = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "other",
            "courseDocument": "# 内容",
            "videos": [{"videoId": "v1"}],
        },
    )

    assert response.status_code == 403
    assert response.json()["code"] == 40300


def test_token_identity_governs_purchase(client, db_session):
    """已购准入以 token 身份为准，而不是请求体里的 studentId。"""
    _seed(db_session)
    client.app.dependency_overrides[get_identity] = lambda: MbzIdentity(
        studentId="other"
    )
    generator = FakeQuestionGen()
    _override(client, generator, FakeGrading())

    response = client.post(
        "/api/v1/practice/generate",
        json={
            "courseId": "c_1",
            "courseDocument": "# 内容",
            "videos": [{"videoId": "v1"}],
        },
    )

    assert response.status_code == 403
    assert response.json()["code"] == 40300
    assert generator.calls == []


def test_generate_rejects_unpurchased_course(client, db_session):
    _seed(db_session)
    db_session.add(Course(courseId="c_2", title="未购课"))
    db_session.add(
        Video(
            videoId="v_unpurchased",
            chapterId="ch_2",
            courseId="c_2",
            title="未购视频",
            contentMd="# 未购内容",
        )
    )
    db_session.commit()
    generator = FakeQuestionGen()
    _override(client, generator, FakeGrading())

    response = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_1",
            "courseId": "c_2",
            "courseDocument": "# 内容",
            "videos": [{"videoId": "v_unpurchased"}],
        },
    )

    assert response.status_code == 403
    assert response.json()["code"] == 40300
    assert generator.calls == []


def test_chapter_exam_rejects_unpurchased_course(client, db_session):
    _seed(db_session)
    generator = FakeQuestionGen()
    _override(client, generator, FakeGrading())

    response = client.post(
        "/api/v1/practice/chapter-exam",
        json={
            "studentId": "stu_1",
            "chapterId": "ch_2",
            "courseId": "c_2",
            "courseTitle": "未购课",
            "videos": [{"videoId": "v1", "title": "变量", "summary": "变量与类型"}],
        },
    )

    assert response.status_code == 403
    assert response.json()["code"] == 40300
    assert generator.calls == []


@pytest.mark.parametrize("kind", ["practice", "chapter_exam"])
def test_resume_unfinished_without_grading_data_or_new_session(client, db_session, kind):
    _seed(db_session)
    _override(client, FakeQuestionGen(), FakeGrading())
    base = "/api/v1/practice"
    owner = {"studentId": "stu_1"}
    other = {"studentId": "other"}
    if kind == "practice":
        path = "/generate"
        payload = {
            "courseId": "c_1",
            "courseDocument": "变量与类型",
            "videos": [{"videoId": "v1"}],
        }
    else:
        path = "/chapter-exam"
        payload = {
            "courseId": "c_1", "chapterId": "ch_1", "courseTitle": "Python 基础",
            "videos": [{"videoId": "v1", "title": "变量", "summary": "变量与类型"}],
        }
    generated = client.post(base + path, json={**owner, **payload}).json()["data"]
    pid = generated["practiceId"]

    def pending(user, session_type):
        response = client.get(base + "/unfinished", params={**user, "sessionType": session_type})
        assert response.status_code == 200
        return response.json()["data"]["sessions"]

    assert client.get(base + "/unfinished", params={**other, "sessionType": kind}).status_code == 403
    assert pending(owner, "chapter_exam" if kind == "practice" else "practice") == []
    row, = pending(owner, kind)
    assert row["practiceId"] == pid and row["questionCount"] == len(generated["questions"])
    assert row["canResume"] is True
    assert "questions" not in row
    assert client.get(f"{base}/{pid}", params=owner).status_code == 400
    url = f"{base}/{pid}/resume"
    assert client.get(url, params=other).status_code == 403
    client.app.dependency_overrides[get_identity] = lambda: MbzIdentity(studentId="other")
    assert pending({}, kind) == []
    assert client.get(url).status_code == 403
    client.app.dependency_overrides[get_identity] = lambda: MbzIdentity(studentId="stu_1")
    resumed = client.get(url, params=owner).json()["data"]
    assert resumed["practiceId"] == pid and resumed["sessionType"] == kind
    assert resumed["questions"] == generated["questions"]
    assert not any(
        {"referenceAnswer", "explanation", "gradingRubric", "answer"} & q.keys()
        for q in resumed["questions"]
    )
    assert db_session.query(PracticeSession).count() == 1
    session = db_session.get(PracticeSession, pid)
    session.status, session.submitStartedAt = "submitting", utcnow()
    db_session.commit()
    assert pending(owner, kind)[0]["canResume"] is False
    assert client.get(url, params=owner).status_code == 400
    session.submitStartedAt = utcnow() - timedelta(days=1)
    db_session.commit()
    assert pending(owner, kind)[0]["canResume"] is True
    assert client.get(url, params=owner).status_code == 200
    answer = {"questionId": resumed["questions"][0]["id"], "answer": [0]}
    result = client.post(base + "/grade", json={**owner, "practiceId": pid, "answers": [answer]})
    assert result.status_code == 200
    assert pending(owner, kind) == []
    assert client.get(url, params=owner).status_code == 400


def test_generate_grade_history_detail_flow(client, db_session):
    _seed(db_session)
    generator = FakeQuestionGen()
    grading = FakeGrading()
    _override(client, generator, grading)

    generated = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_1",
            "courseDocument": "# 内容\n变量不需要声明类型。",
            "videos": [{"videoId": "v1"}],
        },
    ).json()
    assert generated["code"] == 0
    practice_id = generated["data"]["practiceId"]
    questions = generated["data"]["questions"]
    assert len(questions) == 2
    assert "referenceAnswer" not in questions[0]

    answers = [
        {"questionId": questions[0]["id"], "answer": [0]},
        {"questionId": questions[1]["id"], "answer": "我的作答"},
    ]
    graded = client.post(
        "/api/v1/practice/grade",
        json={"practiceId": practice_id, "studentId": "stu_1", "answers": answers},
    ).json()
    assert graded["code"] == 0
    assert graded["data"]["totalScore"] == pytest.approx(100.0)
    assert graded["data"]["fullScore"] == pytest.approx(100.0)
    assert graded["data"]["correctCount"] == 2

    duplicate = client.post(
        "/api/v1/practice/grade",
        json={"practiceId": practice_id, "studentId": "stu_1", "answers": answers},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == 40910

    history = client.get(
        "/api/v1/practice/history",
        params={"studentId": "stu_1", "sessionType": "practice"},
    ).json()
    assert history["code"] == 0
    assert len(history["data"]["sessions"]) == 1

    detail = client.get(
        f"/api/v1/practice/{practice_id}",
        params={"studentId": "stu_1"},
    ).json()
    assert detail["code"] == 0
    assert detail["data"]["questionCount"] == 2
    assert detail["data"]["items"][0]["reference"]


def test_grade_requires_student_and_answers(client, db_session):
    _seed(db_session)
    _override(client, FakeQuestionGen(), FakeGrading())
    generated = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_1",
            "courseDocument": "# 内容",
            "videos": [{"videoId": "v1"}],
        },
    ).json()
    practice_id = generated["data"]["practiceId"]

    missing_student = client.post(
        "/api/v1/practice/grade",
        json={"practiceId": practice_id, "answers": []},
    )
    assert missing_student.status_code == 400
    assert missing_student.json()["code"] == 40000

    missing_answers = client.post(
        "/api/v1/practice/grade",
        json={"practiceId": practice_id, "studentId": "stu_1"},
    )
    assert missing_answers.status_code == 400
    assert missing_answers.json()["code"] == 40000

    blank_not_confirmed = client.post(
        "/api/v1/practice/grade",
        json={"practiceId": practice_id, "studentId": "stu_1", "answers": []},
    )
    assert blank_not_confirmed.status_code == 400
    assert blank_not_confirmed.json()["code"] == 40000

    confirmed = client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": practice_id,
            "studentId": "stu_1",
            "answers": [],
            "confirmBlank": True,
        },
    )
    assert confirmed.status_code == 400
    assert confirmed.json()["code"] == 40000
    assert db_session.get(PracticeSession, practice_id).status == "in_progress"
    profile = client.get("/api/v1/analytics/student/stu_1").json()["data"]["profile"]
    assert profile["overallAccuracy"] is None
    assert profile["lastActiveAt"] is None

    retry = client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": practice_id,
            "studentId": "stu_1",
            "answers": [{"questionId": generated["data"]["questions"][0]["id"], "answer": [0]}],
        },
    )
    assert retry.status_code == 200
    assert retry.json()["data"]["results"][1]["score"] == 0.0


def test_detail_requires_student_id(client, db_session):
    """详情必须带 studentId，不能靠省略参数跳过归属校验。"""
    _seed(db_session)
    _override(client, FakeQuestionGen(), FakeGrading())
    generated = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_1",
            "courseDocument": "# 内容",
            "videos": [{"videoId": "v1"}],
        },
    ).json()

    response = client.get(f"/api/v1/practice/{generated['data']['practiceId']}")
    assert response.status_code == 400
    assert response.json()["code"] == 40000

    forbidden = client.get(
        f"/api/v1/practice/{generated['data']['practiceId']}",
        params={"studentId": "other"},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == 40300


def test_chapter_exam_route(client, db_session):
    _seed(db_session)
    generator = FakeQuestionGen()
    _override(client, generator, FakeGrading())

    body = client.post(
        "/api/v1/practice/chapter-exam",
        json={
            "studentId": "stu_1",
            "chapterId": "ch_1",
            "courseId": "c_1",
            "courseTitle": "Python 基础",
            "videos": [
                {"videoId": "v1", "title": "变量", "summary": "变量与类型"},
                {"videoId": "v2", "title": "函数", "summary": "函数定义"},
            ],
        },
    ).json()
    assert body["code"] == 0
    assert body["data"]["practiceId"].startswith("pr_")

    empty = client.post(
        "/api/v1/practice/chapter-exam",
        json={
            "studentId": "stu_1",
            "chapterId": "ch_1",
            "courseId": "c_1",
            "courseTitle": "Python 基础",
            "videos": [{"videoId": "v1", "title": "变量", "summary": "  "}],
        },
    )
    assert empty.status_code == 400
    assert empty.json()["code"] == 40000


def test_generate_quota_returns_429_and_skips_generator(client, db_session):
    _seed(db_session)
    for index in range(2):
        db_session.add(
            PracticeSession(
                practiceId=f"pr_old_{index}",
                studentId="stu_1",
                sessionType="practice",
                status="in_progress",
                startedAt=utcnow(),
            )
        )
    db_session.commit()

    generator = FakeQuestionGen()
    _override(client, generator, FakeGrading())

    response = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_1",
            "courseDocument": "# 内容",
            "videos": [{"videoId": "v1"}],
        },
    )
    assert response.status_code == 429
    assert response.json()["code"] == 42900
    assert generator.calls == []


def test_grade_without_grading_adapter_returns_503(client, db_session, monkeypatch):
    """批改生产者异常时，提交判分返回明确的 503，而不是 500。"""

    def missing_grading_adapter(**kwargs):
        raise RuntimeError("exam_grading not delivered")

    _seed(db_session)
    generator = FakeQuestionGen()
    client.app.dependency_overrides[question_adapter_dep] = lambda: generator
    # 不 override grading_adapter_dep，只让 composition 里的生产者工厂失败。
    monkeypatch.setattr(
        "composition.dependencies.build_grading_adapter",
        missing_grading_adapter,
    )

    generated = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_1",
            "courseDocument": "# 内容",
            "videos": [{"videoId": "v1"}],
        },
    ).json()
    response = client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": generated["data"]["practiceId"],
            "studentId": "stu_1",
            "answers": [],
        },
    )
    assert response.status_code == 503
    assert response.json()["code"] == 50001
    assert db_session.scalars(select(PracticeAnswer)).all() == []
    assert db_session.get(PracticeSession, generated["data"]["practiceId"]).status == "in_progress"


def test_grade_wrong_student_is_forbidden_without_writes(client, db_session):
    """显式传错身份：403、不调模型、不新增作答、不改会话状态。"""
    _seed(db_session)
    generator = FakeQuestionGen()
    grading = FakeGrading()
    _override(client, generator, grading)
    generated = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_1",
            "courseDocument": "# 内容",
            "videos": [{"videoId": "v1"}],
        },
    ).json()
    practice_id = generated["data"]["practiceId"]

    response = client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": practice_id,
            "studentId": "other",
            "answers": [
                {"questionId": generated["data"]["questions"][0]["id"], "answer": [0]}
            ],
        },
    )
    assert response.status_code == 403
    assert response.json()["code"] == 40300
    assert grading.calls == []
    assert db_session.scalars(select(PracticeAnswer)).all() == []
    session = db_session.get(PracticeSession, practice_id)
    assert session.status == "in_progress"


def test_read_endpoints_do_not_depend_on_question_adapter(client, db_session):
    """出题端口故障时，可选视频/历史/详情仍可用（Z09）。"""
    _seed(db_session)
    generator = FakeQuestionGen()
    _override(client, generator, FakeGrading())
    generated = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_1",
            "courseDocument": "# 内容",
            "videos": [{"videoId": "v1"}],
        },
    ).json()
    practice_id = generated["data"]["practiceId"]

    def _boom():
        raise RuntimeError("question adapter down")

    client.app.dependency_overrides[question_adapter_dep] = _boom

    assert (
        client.get(
            "/api/v1/practice/available-videos", params={"studentId": "stu_1"}
        ).json()["code"]
        == 0
    )
    assert (
        client.get(
            "/api/v1/practice/history", params={"studentId": "stu_1"}
        ).json()["code"]
        == 0
    )
    response = client.get(f"/api/v1/practice/{practice_id}", params={"studentId": "stu_1"})
    assert (response.status_code, response.json()["code"]) == (400, 40000)
    assert "referenceAnswer" not in response.text
