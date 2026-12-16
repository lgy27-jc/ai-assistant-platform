from __future__ import annotations

import pytest
from app.database import clear_schema_cache, engine


def test_login_and_auth(client):
    bad = client.post(
        "/admin-api/auth/login",
        json={"username": "admin", "password": "wrong"},
    )
    assert bad.status_code == 401
    assert bad.json()["code"] == 40100

    missing = client.get("/admin-api/meta")
    assert missing.status_code == 401
    assert missing.json()["code"] == 40100

    tokens = client.post(
        "/admin-api/auth/login",
        json={"username": "admin", "password": "test123"},
    )
    assert tokens.status_code == 200
    token = tokens.json()["data"]["token"]
    me = client.get("/admin-api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["data"]["username"] == "admin"


def test_meta_and_overview(client, auth_headers):
    response = client.get("/admin-api/meta", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["resources"]) == 13
    keys = {item["key"] for item in data["resources"]}
    assert {"courses", "students", "leads", "practice_answers"} <= keys

    overview = client.get("/admin-api/overview", headers=auth_headers)
    assert overview.status_code == 200
    assert overview.json()["data"]["counts"]["courses"] == 0


def test_course_crud_and_reference_guard(client, auth_headers):
    created = client.post(
        "/admin-api/data/courses",
        headers=auth_headers,
        json={"title": "Python 入门", "direction": "后端开发", "sortOrder": 1},
    )
    assert created.status_code == 200, created.text
    course = created.json()["data"]
    course_id = course["courseId"]
    assert course_id.startswith("c_")
    assert course["title"] == "Python 入门"

    chapter = client.post(
        "/admin-api/data/chapters",
        headers=auth_headers,
        json={"title": "第一章", "courseId": course_id},
    )
    assert chapter.status_code == 200, chapter.text
    chapter_id = chapter.json()["data"]["chapterId"]

    blocked = client.delete(f"/admin-api/data/courses/{course_id}", headers=auth_headers)
    assert blocked.status_code == 422
    assert blocked.json()["code"] == 42200
    assert "章节" in blocked.json()["message"]

    assert client.delete(
        f"/admin-api/data/chapters/{chapter_id}", headers=auth_headers
    ).status_code == 200
    assert client.delete(
        f"/admin-api/data/courses/{course_id}", headers=auth_headers
    ).status_code == 200

    missing = client.get(f"/admin-api/data/courses/{course_id}", headers=auth_headers)
    assert missing.status_code == 404
    assert missing.json()["code"] == 40400


def test_update_and_filter(client, auth_headers):
    for index, title in enumerate(["Java 基础", "Python 进阶", "Go 并发"]):
        response = client.post(
            "/admin-api/data/courses",
            headers=auth_headers,
            json={"title": title, "direction": "后端开发", "sortOrder": index},
        )
        assert response.status_code == 200, response.text

    listed = client.get(
        "/admin-api/data/courses",
        headers=auth_headers,
        params={"keyword": "Python", "page": 1, "pageSize": 1},
    )
    assert listed.status_code == 200
    data = listed.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["title"] == "Python 进阶"

    course_id = data["items"][0]["courseId"]
    updated = client.put(
        f"/admin-api/data/courses/{course_id}",
        headers=auth_headers,
        json={"title": "Python 进阶（改）", "sortOrder": 9},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["title"] == "Python 进阶（改）"
    assert updated.json()["data"]["sortOrder"] == 9


def test_lead_defaults_and_delete(client, auth_headers):
    created = client.post(
        "/admin-api/data/leads",
        headers=auth_headers,
        json={"name": "张三", "phone": "13800000000", "remark": "想学前端"},
    )
    assert created.status_code == 200, created.text
    lead = created.json()["data"]
    assert lead["leadId"].startswith("lead_")
    assert lead["status"] == "new"
    assert lead["source"] == "sales"
    assert lead["createdAt"].endswith("+08:00")

    updated = client.put(
        f"/admin-api/data/leads/{lead['leadId']}",
        headers=auth_headers,
        json={"status": "closed", "remark": "已成交"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["status"] == "closed"
    assert updated.json()["data"]["remark"] == "已成交"

    deleted = client.delete(
        f"/admin-api/data/leads/{lead['leadId']}", headers=auth_headers
    )
    assert deleted.status_code == 200
    assert deleted.json()["data"]["deleted"] is True


def test_practice_answer_works_when_db_lacks_rubric_result(client, auth_headers):
    """真实库目前缺少 rubric_result 列，后台必须仍能读写答题记录。"""

    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "ALTER TABLE practice_answer DROP COLUMN rubric_result"
            )
    except Exception as exc:  # noqa: BLE001 - 老版本 SQLite 不支持 DROP COLUMN
        pytest.skip(f"当前 SQLite 不支持 DROP COLUMN：{exc}")
    clear_schema_cache()

    created = client.post(
        "/admin-api/data/practice_answers",
        headers=auth_headers,
        json={
            "practiceId": "pr_test",
            "questionId": "q_test",
            "studentId": "stu_test",
            "answerContent": [0, 2],
            "score": 66.5,
            "isCorrect": True,
        },
    )
    assert created.status_code == 200, created.text
    answer = created.json()["data"]
    assert answer["answerContent"] == [0, 2]
    assert answer["score"] == 66.5
    assert "rubricResult" not in answer

    listed = client.get(
        "/admin-api/data/practice_answers",
        headers=auth_headers,
        params={"practiceId": "pr_test"},
    )
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] == 1


def test_missing_required_field(client, auth_headers):
    response = client.post(
        "/admin-api/data/courses",
        headers=auth_headers,
        json={"direction": "后端开发"},
    )
    assert response.status_code == 400
    assert response.json()["code"] == 40000
    assert "课程名称" in response.json()["message"]


def test_lookup(client, auth_headers):
    first = client.post(
        "/admin-api/data/students",
        headers=auth_headers,
        json={"name": "李四", "studentId": "stu_lisi"},
    )
    assert first.status_code == 200, first.text
    response = client.get(
        "/admin-api/lookup/students",
        headers=auth_headers,
        params={"keyword": "李四"},
    )
    assert response.status_code == 200
    items = response.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["value"] == "stu_lisi"
    assert "李四" in items[0]["label"]


def test_practice_answer_rubric_result_roundtrip(client, auth_headers):
    meta = client.get("/admin-api/meta", headers=auth_headers).json()["data"]
    answer_meta = next(
        item for item in meta["resources"] if item["key"] == "practice_answers"
    )
    assert any(
        field["key"] == "rubricResult" and field["column"] == "rubric_result"
        for field in answer_meta["fields"]
    )

    audit = {
        "version": "v1",
        "source": "rubric",
        "outcome": "scored",
        "items": [{"id": "r1", "satisfied": True, "quote": "多态"}],
    }
    created = client.post(
        "/admin-api/data/practice_answers",
        headers=auth_headers,
        json={
            "practiceId": "pr_rubric",
            "questionId": "q_rubric",
            "studentId": "stu_rubric",
            "answerContent": ["多态是同一接口的不同实现"],
            "score": 8,
            "maxScore": 10,
            "gradingStatus": "auto",
            "rubricResult": audit,
        },
    )
    assert created.status_code == 200, created.text
    answer_id = created.json()["data"]["answerId"]
    assert created.json()["data"]["rubricResult"] == audit

    fetched = client.get(
        f"/admin-api/data/practice_answers/{answer_id}", headers=auth_headers
    )
    assert fetched.status_code == 200
    assert fetched.json()["data"]["rubricResult"] == audit


def _seed_manual_answer(client, auth_headers, *, max_score: float = 10.0, score=None):
    practice = client.post(
        "/admin-api/data/practice_sessions",
        headers=auth_headers,
        json={
            "studentId": "stu_regrade",
            "sessionType": "practice",
            "status": "submitted",
            "fullScore": 100,
            "questionCount": 1,
        },
    )
    assert practice.status_code == 200, practice.text
    practice_id = practice.json()["data"]["practiceId"]

    question = client.post(
        "/admin-api/data/practice_questions",
        headers=auth_headers,
        json={
            "practiceId": practice_id,
            "questionType": "essay",
            "content": {"stem": "请说明多态"},
            "referenceAnswer": ["同一接口的不同实现"],
            "points": max_score,
        },
    )
    assert question.status_code == 200, question.text
    question_id = question.json()["data"]["questionId"]

    answer = client.post(
        "/admin-api/data/practice_answers",
        headers=auth_headers,
        json={
            "practiceId": practice_id,
            "questionId": question_id,
            "studentId": "stu_regrade",
            "answerContent": ["多态指同一接口的不同实现"],
            "isCorrect": False,
            "maxScore": max_score,
            "score": score,
            "gradingStatus": "manual",
        },
    )
    assert answer.status_code == 200, answer.text
    return practice_id, question_id, answer.json()["data"]["answerId"]


def test_regrade_updates_answer_session_and_audit(client, auth_headers):
    practice_id, question_id, answer_id = _seed_manual_answer(client, auth_headers)

    payload = {
        "score": 7,
        "reviewer": "admin",
        "reason": "人工核对参考答案后补分",
        "operationId": "op-regrade-1",
    }
    response = client.post(
        f"/admin-api/data/practice_answers/{answer_id}/regrade",
        headers=auth_headers,
        json=payload,
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "regraded"
    assert data["answer"]["score"] == 7.0
    assert data["answer"]["isCorrect"] is True
    assert data["answer"]["gradingStatus"] == "auto"
    assert data["practice"]["totalScore"] == 7.0
    assert data["practice"]["fullScore"] == 100.0
    assert data["practice"]["correctCount"] == 1
    assert data["review"]["operationId"] == "op-regrade-1"
    assert data["review"]["practiceId"] == practice_id
    assert data["review"]["questionId"] == question_id
    assert data["review"]["scoreBefore"] is None
    assert data["review"]["scoreAfter"] == 7.0
    assert data["review"]["statusBefore"] == "manual"
    assert data["review"]["statusAfter"] == "auto"
    assert data["review"]["reviewId"].startswith("rv_")

    review_id = data["review"]["reviewId"]
    replay = client.post(
        f"/admin-api/data/practice_answers/{answer_id}/regrade",
        headers=auth_headers,
        json=payload,
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["data"]["status"] == "duplicate"
    assert replay.json()["data"]["reviewId"] == review_id

    reviews = client.get(
        "/admin-api/data/practice_reviews",
        headers=auth_headers,
        params={"practiceId": practice_id},
    )
    assert reviews.status_code == 200
    assert reviews.json()["data"]["total"] == 1

    # 已完成批改的作答不能再次补评覆盖成绩
    again = client.post(
        f"/admin-api/data/practice_answers/{answer_id}/regrade",
        headers=auth_headers,
        json={**payload, "operationId": "op-regrade-2"},
    )
    assert again.status_code == 400
    assert again.json()["code"] == 40000


def test_regrade_and_manual_answer_guardrails(client, auth_headers):
    # manual 状态禁止直接写入非空分数
    rejected = client.post(
        "/admin-api/data/practice_answers",
        headers=auth_headers,
        json={
            "practiceId": "pr_guard",
            "questionId": "q_guard",
            "studentId": "stu_guard",
            "answerContent": ["作答"],
            "score": 5,
            "maxScore": 10,
            "gradingStatus": "manual",
        },
    )
    assert rejected.status_code == 400
    assert rejected.json()["code"] == 40000
    assert "补评" in rejected.json()["message"]

    practice_id, question_id, answer_id = _seed_manual_answer(client, auth_headers)

    # 编辑时把 manual 作答改成带分数同样被拦截
    update_rejected = client.put(
        f"/admin-api/data/practice_answers/{answer_id}",
        headers=auth_headers,
        json={"score": 3},
    )
    assert update_rejected.status_code == 400
    assert update_rejected.json()["code"] == 40000

    # 超出该题满分被拒绝
    over = client.post(
        f"/admin-api/data/practice_answers/{answer_id}/regrade",
        headers=auth_headers,
        json={"score": 11, "reviewer": "admin", "reason": "超额补分"},
    )
    assert over.status_code == 400
    assert over.json()["code"] == 40000

    # 缺少补评原因被拒绝
    no_reason = client.post(
        f"/admin-api/data/practice_answers/{answer_id}/regrade",
        headers=auth_headers,
        json={"score": 6, "reviewer": "admin", "reason": "   "},
    )
    assert no_reason.status_code == 400
    assert no_reason.json()["code"] == 40000

    # 同一 operationId 复用到不同作答被拒绝
    first = client.post(
        f"/admin-api/data/practice_answers/{answer_id}/regrade",
        headers=auth_headers,
        json={
            "score": 6,
            "reviewer": "admin",
            "reason": "首次补评",
            "operationId": "op-reuse",
        },
    )
    assert first.status_code == 200, first.text
    _, _, other_answer_id = _seed_manual_answer(client, auth_headers)
    reused = client.post(
        f"/admin-api/data/practice_answers/{other_answer_id}/regrade",
        headers=auth_headers,
        json={
            "score": 6,
            "reviewer": "admin",
            "reason": "复用幂等键",
            "operationId": "op-reuse",
        },
    )
    assert reused.status_code == 422
    assert reused.json()["code"] == 42200

    # 未交卷会话不能补评
    draft = client.post(
        "/admin-api/data/practice_sessions",
        headers=auth_headers,
        json={"studentId": "stu_draft", "sessionType": "practice", "status": "in_progress"},
    )
    assert draft.status_code == 200, draft.text
    draft_id = draft.json()["data"]["practiceId"]
    question = client.post(
        "/admin-api/data/practice_questions",
        headers=auth_headers,
        json={
            "practiceId": draft_id,
            "questionType": "essay",
            "content": {"stem": "草稿"},
            "referenceAnswer": ["无"],
            "points": 10,
        },
    )
    answer = client.post(
        "/admin-api/data/practice_answers",
        headers=auth_headers,
        json={
            "practiceId": draft_id,
            "questionId": question.json()["data"]["questionId"],
            "studentId": "stu_draft",
            "answerContent": ["草稿作答"],
            "maxScore": 10,
            "gradingStatus": "manual",
        },
    )
    assert answer.status_code == 200, answer.text
    draft_regrade = client.post(
        f"/admin-api/data/practice_answers/{answer.json()['data']['answerId']}/regrade",
        headers=auth_headers,
        json={"score": 5, "reviewer": "admin", "reason": "草稿补评"},
    )
    assert draft_regrade.status_code == 400
    assert "尚未交卷" in draft_regrade.json()["message"]


def test_grouped_conversations_questions_and_answers(client, auth_headers):
    meta = client.get("/admin-api/meta", headers=auth_headers).json()["data"]
    group_by = {
        item["key"]: item.get("groupBy") for item in meta["resources"]
    }
    assert group_by["conversation_messages"] == "conversationId"
    assert group_by["practice_questions"] == "practiceId"
    assert group_by["practice_answers"] == "practiceId"

    # 同一会话 2 条消息 + 另一个会话 1 条
    for payload in (
        {"conversationId": "conv_a", "userId": "u1", "role": "user", "source": "teaching", "message": "第一问"},
        {"conversationId": "conv_a", "userId": "u1", "role": "assistant", "source": "teaching", "message": "第一答"},
        {"conversationId": "conv_b", "userId": "u2", "role": "user", "source": "sales", "message": "想了解课程"},
    ):
        response = client.post(
            "/admin-api/data/conversation_messages",
            headers=auth_headers,
            json=payload,
        )
        assert response.status_code == 200, response.text

    grouped = client.get(
        "/admin-api/data/conversation_messages",
        headers=auth_headers,
        params={"grouped": 1},
    )
    assert grouped.status_code == 200, grouped.text
    data = grouped.json()["data"]
    assert data["groupBy"] == "conversationId"
    assert data["total"] == 2
    assert len(data["items"]) == 2
    by_conv = {item["groupValue"]: item for item in data["items"]}
    assert by_conv["conv_a"]["count"] == 2
    assert {row["role"] for row in by_conv["conv_a"]["items"]} == {"user", "assistant"}
    assert by_conv["conv_b"]["count"] == 1
    assert by_conv["conv_a"]["latestAt"] is not None

    # 筛选仍作用于分组结果
    filtered = client.get(
        "/admin-api/data/conversation_messages",
        headers=auth_headers,
        params={"grouped": 1, "source": "sales"},
    )
    assert filtered.status_code == 200
    assert filtered.json()["data"]["total"] == 1
    assert filtered.json()["data"]["items"][0]["groupValue"] == "conv_b"

    # 同一练习下 2 道题 + 2 条作答
    practice_id, _, _ = _seed_manual_answer(client, auth_headers)
    second_question = client.post(
        "/admin-api/data/practice_questions",
        headers=auth_headers,
        json={
            "practiceId": practice_id,
            "questionType": "indefinite",
            "content": {"stem": "第二题", "options": [{"label": "A", "text": "x"}]},
            "referenceAnswer": [0],
            "points": 5,
        },
    )
    assert second_question.status_code == 200, second_question.text
    second_answer = client.post(
        "/admin-api/data/practice_answers",
        headers=auth_headers,
        json={
            "practiceId": practice_id,
            "questionId": second_question.json()["data"]["questionId"],
            "studentId": "stu_regrade",
            "answerContent": [0],
            "isCorrect": True,
            "score": 5,
            "maxScore": 5,
            "gradingStatus": "auto",
        },
    )
    assert second_answer.status_code == 200, second_answer.text

    questions = client.get(
        "/admin-api/data/practice_questions",
        headers=auth_headers,
        params={"grouped": 1},
    )
    assert questions.status_code == 200, questions.text
    qdata = questions.json()["data"]
    assert qdata["total"] == 1
    assert qdata["items"][0]["groupValue"] == practice_id
    assert qdata["items"][0]["count"] == 2

    answers = client.get(
        "/admin-api/data/practice_answers",
        headers=auth_headers,
        params={"grouped": 1},
    )
    assert answers.status_code == 200, answers.text
    adata = answers.json()["data"]
    assert adata["total"] == 1
    assert adata["items"][0]["groupValue"] == practice_id
    assert adata["items"][0]["count"] == 2
    assert {row["gradingStatus"] for row in adata["items"][0]["items"]} == {"manual", "auto"}

    # 不传 grouped 时保持原来的平铺列表，兼容旧调用
    flat = client.get("/admin-api/data/practice_questions", headers=auth_headers)
    assert flat.status_code == 200
    assert flat.json()["data"]["total"] == 2
    assert "items" not in flat.json()["data"]["items"][0]
