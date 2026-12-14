"""通过真实 composition + QuestionGenerationAdapter 走一遍出题链路。

与 test_practice_routes.py 的区别：这里不 override 出题端口，而是让
``composition.build_question_adapter`` 加载本仓库的适配器，只把 LLM 换成 Fake。
用于验证端口签名、模块路径和适配器装配是否真的可用。
"""

from __future__ import annotations

from collections import Counter

import pytest

from composition.dependencies import grading_adapter_dep
from contexts.self_practice.interface.dependencies import get_identity
from shared.infrastructure.auth.mbz_identity import MbzIdentity
from tests.exam_paper_generation.infrastructure.test_adapter import (
    CONTENT,
    _chapter_responder,
    _responder,
)
from tests.self_practice.application.test_practice_service import FakeGrading
from tests.self_practice.interface.test_practice_routes import _seed


@pytest.fixture(autouse=True)
def _fake_identity(client):
    client.app.dependency_overrides[get_identity] = lambda: MbzIdentity(studentId="stu_1")
    yield


def test_generate_endpoint_wires_real_question_adapter(client, db_session, fake_llm):
    _seed(db_session)
    fake_llm.responder = _responder

    response = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_1",
            "courseId": "c_1",
            "courseDocument": CONTENT,
            # 本地没有该视频缓存，走 courseDocument 兜底，才能验证真实出题适配器。
            "videos": [{"videoId": "v_new"}],
        },
    )
    body = response.json()
    assert body["code"] == 0
    questions = body["data"]["questions"]
    assert questions
    assert sum(question["points"] for question in questions) == pytest.approx(100.0)
    assert {question["type"] for question in questions} == {
        "indefinite",
        "essay",
        "code",
        "scenario",
    }

    # 提交判分：这里注入假批改验证编排链路，真实批改由 GradingAdapter 覆盖。
    client.app.dependency_overrides[grading_adapter_dep] = lambda: FakeGrading()
    graded = client.post(
        "/api/v1/practice/grade",
        json={
            "practiceId": body["data"]["practiceId"],
            "studentId": "stu_1",
            "answers": [
                {
                    "questionId": question["id"],
                    "answer": (
                        [0]
                        if question["type"] == "indefinite"
                        else [""]
                        if question["type"] == "code"
                        else "作答"
                    ),
                }
                for question in questions
            ],
        },
    ).json()
    assert graded["code"] == 0
    assert graded["data"]["fullScore"] == pytest.approx(100.0)


def test_chapter_exam_endpoint_wires_real_question_adapter(client, db_session, fake_llm):
    _seed(db_session)
    fake_llm.responder = _chapter_responder

    response = client.post(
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
    )
    body = response.json()
    assert body["code"] == 0
    questions = body["data"]["questions"]
    counts = {"indefinite": 0, "essay": 0, "code": 0, "scenario": 0}
    for question in questions:
        counts[question["type"]] += 1
    # 固定 20/5/1；摘要无代码块，代码题静默跳过。
    assert counts == {"indefinite": 20, "essay": 5, "code": 0, "scenario": 1}
    assert sum(question["points"] for question in questions) == pytest.approx(100.0)


def test_generate_endpoint_merges_multiple_videos_into_one_paper(client, db_session, fake_llm):
    """FR-012/FR-016：多视频合并为一份上下文，题量按合并长度计算一次。"""
    _seed(db_session)
    fake_llm.responder = _chapter_responder

    response = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "stu_1",
            "courseId": "c_1",
            "courseDocument": CONTENT,
            "videos": [{"videoId": "v1"}, {"videoId": "v2"}],
        },
    )
    body = response.json()
    assert body["code"] == 0
    questions = body["data"]["questions"]
    assert Counter(question["type"] for question in questions) == {
        "indefinite": 10,
        "essay": 3,
        "code": 1,
        "scenario": 1,
    }
    assert all(question.get("videoId") is None for question in questions)


def test_chapter_exam_with_code_block_has_27_questions_and_fixed_points(
    client, db_session, fake_llm
):
    _seed(db_session)
    fake_llm.responder = _chapter_responder

    response = client.post(
        "/api/v1/practice/chapter-exam",
        json={
            "studentId": "stu_1",
            "chapterId": "ch_1",
            "courseId": "c_1",
            "courseTitle": "Python 基础",
            "videos": [
                {"videoId": "v1", "title": "变量", "summary": CONTENT},
                {"videoId": "v2", "title": "函数", "summary": "函数定义"},
            ],
        },
    )
    body = response.json()
    assert body["code"] == 0
    questions = body["data"]["questions"]
    assert Counter(question["type"] for question in questions) == {
        "indefinite": 20,
        "essay": 5,
        "code": 1,
        "scenario": 1,
    }
    assert {question["points"] for question in questions if question["type"] == "indefinite"} == {2.0}
    assert {question["points"] for question in questions if question["type"] == "essay"} == {8.0}
    assert {question["points"] for question in questions if question["type"] == "code"} == {10.0}
    assert {question["points"] for question in questions if question["type"] == "scenario"} == {10.0}
    assert sum(question["points"] for question in questions) == pytest.approx(100.0)
