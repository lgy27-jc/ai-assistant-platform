"""接口层：四个端点的契约形状、错误码、参数校验。"""

import pytest

from contexts.teaching_assistant.domain.models import Chunk, RetrievedChunk
from contexts.teaching_assistant.interface import routes
from contexts.teaching_assistant.interface.dependencies import retriever_dep


class StubRetriever:
    def __init__(self, hits: list[RetrievedChunk]) -> None:
        self._hits = hits

    def search(self, query: str, *, top_k: int, score_threshold: float):
        return list(self._hits)


def _hit() -> RetrievedChunk:
    return RetrievedChunk(
        chunk=Chunk(
            text="多态指同一接口在不同类型上有不同实现。",
            chapter_id="ch_py_2",
            chapter_title="面向对象编程",
            heading_path="面向对象编程 > 多态",
        ),
        score=0.82,
    )


@pytest.fixture()
def use_retriever(app):
    """把检索换成内存桩，避免接口测试依赖 Milvus。"""

    def _apply(hits: list[RetrievedChunk]) -> None:
        app.dependency_overrides[retriever_dep] = lambda: StubRetriever(hits)

    return _apply


def test_ask_returns_answer_and_sources(client, use_retriever, fake_llm):
    fake_llm.set_responses(["多态指同一接口在不同类型上有不同实现。"])
    use_retriever([_hit()])

    body = client.post(
        "/api/v1/teaching/ask",
        json={"studentId": "stu_1", "question": "什么是多态？"},
    ).json()

    assert body["code"] == 0
    data = body["data"]
    assert data["conversationId"].startswith("conv_")
    assert data["answer"].startswith("多态")
    assert data["sources"] == [
        {
            "chapterId": "ch_py_2",
            "chapterTitle": "面向对象编程",
            "headingPath": "面向对象编程 > 多态",
            "score": 0.82,
        }
    ]
    assert body["traceId"]


def test_ask_without_hit_returns_fallback(client, use_retriever, fake_llm):
    use_retriever([])

    body = client.post(
        "/api/v1/teaching/ask",
        json={"studentId": "stu_1", "question": "微积分怎么求导"},
    ).json()

    assert body["code"] == 0
    assert body["data"]["sources"] == []
    assert body["data"]["answer"] == "暂时无法回答，建议看视频或转人工"
    assert fake_llm.calls == []


def test_ask_rejects_blank_question(client, use_retriever):
    use_retriever([_hit()])

    response = client.post(
        "/api/v1/teaching/ask", json={"studentId": "stu_1", "question": ""}
    )

    assert response.status_code == 400
    assert response.json()["code"] == 40000


def test_history_endpoints_after_ask(client, use_retriever, fake_llm):
    fake_llm.set_responses(["多态指同一接口在不同类型上有不同实现。"])
    use_retriever([_hit()])

    asked = client.post(
        "/api/v1/teaching/ask",
        json={"studentId": "stu_1", "question": "什么是多态？"},
    ).json()["data"]
    conversation_id = asked["conversationId"]

    listed = client.get(
        "/api/v1/teaching/conversations", params={"studentId": "stu_1"}
    ).json()["data"]
    assert listed["total"] == 1
    assert listed["page"] == 1
    assert listed["pageSize"] == 20
    assert listed["items"][0]["conversationId"] == conversation_id
    assert listed["items"][0]["messageCount"] == 2
    assert listed["items"][0]["updatedAt"].endswith("+08:00")

    detail = client.get(
        f"/api/v1/teaching/conversations/{conversation_id}",
        params={"studentId": "stu_1"},
    ).json()["data"]
    assert detail["total"] == 2
    assert [item["role"] for item in detail["items"]] == ["user", "assistant"]
    assert detail["items"][0]["sources"] is None
    assert detail["items"][1]["sources"][0]["chapterId"] == "ch_py_2"


def test_history_is_isolated_by_student(client, use_retriever, fake_llm):
    use_retriever([])
    client.post(
        "/api/v1/teaching/ask",
        json={"studentId": "stu_1", "question": "什么是多态？"},
    )

    listed = client.get(
        "/api/v1/teaching/conversations", params={"studentId": "stu_2"}
    ).json()["data"]

    assert listed["total"] == 0
    assert listed["items"] == []


def test_foreign_conversation_id_returns_404(client, use_retriever, fake_llm):
    """A 的 conversationId 被 B 拿去提问：404/40400，且 A 的会话不受影响（契约 §2）。"""
    use_retriever([])
    conversation_id = client.post(
        "/api/v1/teaching/ask",
        json={"studentId": "stu_1", "question": "什么是多态？"},
    ).json()["data"]["conversationId"]

    stolen = client.post(
        "/api/v1/teaching/ask",
        json={
            "studentId": "stu_2",
            "question": "偷看别人的会话",
            "conversationId": conversation_id,
        },
    )

    assert stolen.status_code == 404
    assert stolen.json()["code"] == 40400

    detail = client.get(
        f"/api/v1/teaching/conversations/{conversation_id}",
        params={"studentId": "stu_1"},
    ).json()["data"]
    assert detail["total"] == 2
    assert [item["message"] for item in detail["items"]][0] == "什么是多态？"


def test_delete_conversation_then_404(client, use_retriever, fake_llm):
    use_retriever([])
    conversation_id = client.post(
        "/api/v1/teaching/ask",
        json={"studentId": "stu_1", "question": "什么是多态？"},
    ).json()["data"]["conversationId"]

    deleted = client.delete(
        f"/api/v1/teaching/conversations/{conversation_id}",
        params={"studentId": "stu_1"},
    ).json()
    assert deleted["code"] == 0
    assert deleted["data"] == {"conversationId": conversation_id, "deleted": True}

    again = client.delete(
        f"/api/v1/teaching/conversations/{conversation_id}",
        params={"studentId": "stu_1"},
    )
    assert again.status_code == 404
    assert again.json()["code"] == 40400


def test_missing_conversation_returns_404(client, use_retriever):
    use_retriever([])

    response = client.get(
        "/api/v1/teaching/conversations/conv_missing",
        params={"studentId": "stu_1"},
    )

    assert response.status_code == 404
    assert response.json()["code"] == 40400


def test_student_id_is_required(client):
    response = client.get("/api/v1/teaching/conversations")

    assert response.status_code == 400
    assert response.json()["code"] == 40000


def test_blank_student_id_is_rejected(client):
    """`min_length=1` 挡不住纯空格；空白身份必须是参数错误，不能返回空列表。"""
    response = client.get(
        "/api/v1/teaching/conversations", params={"studentId": "   "}
    )

    assert response.status_code == 400
    assert response.json()["code"] == 40000


def test_blank_student_id_in_body_is_rejected(client, use_retriever):
    use_retriever([])

    response = client.post(
        "/api/v1/teaching/ask", json={"studentId": "   ", "question": "什么是多态？"}
    )

    assert response.status_code == 400
    assert response.json()["code"] == 40000


@pytest.mark.parametrize("method", ["get", "delete"])
def test_blank_student_id_on_message_and_delete_endpoints(client, method):
    """会话详情 / 删除同样要拒空白身份 —— 四个入口共用服务层的 `_require_student_id`。

    这两个入口以前没有用例：空白 ID 会先过 `min_length=1`，再在服务层被兜住。
    它们和列表接口的差别在于路径里还有一个 `conversationId`，容易误以为
    「路径参数够用、query 可以松」，所以单独锁一次。
    """
    response = getattr(client, method)(
        "/api/v1/teaching/conversations/conv_any", params={"studentId": "   "}
    )

    assert response.status_code == 400
    assert response.json()["code"] == 40000


def test_ui_page_warms_up_model_in_background(client, monkeypatch):
    """打开试用页要顺带触发预热。

    预热挂在页面上而不是第一问，是因为首次加载 20~90 秒，用户会以为卡死。
    这条只锁「接线」：`/ui` 真的调了 `start_warm_up`，而且不等它跑完。
    预热本身的行为见 `infrastructure/test_warmup.py`。
    """
    called: list[str] = []
    monkeypatch.setattr(routes, "start_warm_up", lambda: called.append("warm"))

    response = client.get("/api/v1/teaching/ui")

    assert response.status_code == 200
    # 页面必须照常返回，不能因为预热而变慢或失败
    assert "text/html" in response.headers["content-type"]
    assert called == ["warm"]


def test_warmup_status_is_queryable_and_not_blocking(client, monkeypatch):
    """页面靠 `/warmup` 判断能不能提问，所以它必须**立刻**返回状态。

    这条防的是退化：有人图省事在这里直接调 `warm_up`，接口就会阻塞 60 秒，
    页面轮询变成排队，比原来的干等更糟。
    """
    seen: list[str] = []

    def fake_start() -> bool:
        seen.append("start")
        return True

    monkeypatch.setattr(routes, "start_warm_up", fake_start)
    monkeypatch.setattr(
        routes,
        "warmup_status",
        lambda: {"status": "running", "elapsedSeconds": 3.2, "error": None},
    )

    response = client.get("/api/v1/teaching/warmup")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "running"
    assert data["elapsedSeconds"] == 3.2
    # 空闲时顺手补一次触发，避免轮询先于 /ui 的预热而永远停在 idle
    assert seen == ["start"]
