"""接口层：四个端点的契约形状、错误码、参数校验。"""

import json

import pytest
from fastapi.routing import APIRoute
from starlette.routing import Mount

from contexts.teaching_assistant.domain.models import FALLBACK_ANSWER, Chunk, RetrievedChunk
from contexts.teaching_assistant.interface import routes
from contexts.teaching_assistant.interface.dependencies import retriever_dep
from shared.infrastructure.auth.dependencies import get_identity
from shared.infrastructure.auth.mbz_identity import MbzIdentity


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


@pytest.fixture(autouse=True)
def _claimed_student_identity(client, monkeypatch):
    """助教四端点已接入 token 鉴权；本模块只验契约形状与跨学员隔离。

    统一 override ``get_identity``，并让 ``resolve_student_id`` 采信用例自报的
    studentId（不传则回落到替身身份），不调用真实登录或码帮主。
    匿名 401 / 错人 403 / 本人 200 由 ``test_routes_auth.py`` 用真实依赖覆盖；
    本替身刻意让渡这部分，只保留业务断言。
    """
    client.app.dependency_overrides[get_identity] = lambda: MbzIdentity(studentId="test")
    monkeypatch.setattr(
        routes,
        "resolve_student_id",
        lambda identity, claimed: (claimed or identity.studentId).strip(),
    )


@pytest.fixture()
def use_retriever(app):
    """把检索换成内存桩，避免接口测试依赖 Milvus。"""

    def _apply(hits: list[RetrievedChunk]) -> None:
        app.dependency_overrides[retriever_dep] = lambda: StubRetriever(hits)

    return _apply


@pytest.mark.parametrize(
    ("text", "answer", "has_sources"),
    [
        ("  同一接口\n不同实现  ", "同一接口\n不同实现", True),
        ("  no_content\n不相关的片段", FALLBACK_ANSWER, False),
    ],
)
def test_ask_stream_matches_saved_history(
    client, use_retriever, fake_llm, text, answer, has_sources
):
    use_retriever([_hit()])
    fake_llm.set_responses([text])
    response = client.post(
        "/api/v1/teaching/ask",
        headers={"Accept": "text/event-stream"},
        json={"question": "什么是多态？"},
    )
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"
    frames = [
        (name.removeprefix("event: "), json.loads(payload.removeprefix("data: ")))
        for frame in response.text.strip().split("\n\n")
        for name, payload in [frame.split("\n")]
    ]
    assert frames[0] == ("meta", {"traceId": response.headers["x-trace-id"]})
    assert frames[-1][0] == "done" and frames[-1][1]["ok"]
    data = frames[-1][1]["data"]
    assert "".join(p["text"] for event, p in frames if event == "delta") == data["answer"] == answer
    assert bool(data["sources"]) is has_sources
    history = client.get("/api/v1/teaching/conversations/" + data["conversationId"]).json()["data"]
    assert history["total"] == 2
    assert history["items"][1]["message"] == answer
    assert history["items"][1]["sources"] == data["sources"]
    other = client.post(
        "/api/v1/teaching/ask",
        headers={"Accept": "text/event-stream"},
        json={"question": "继续", "studentId": "other", "conversationId": data["conversationId"]},
    )
    assert other.status_code == 404 and other.json()["code"] == 40400
    assert len(fake_llm.calls) == 1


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


def test_student_id_may_be_omitted_uses_token_identity(client):
    """`studentId` 已由必填改为可选：不传即用 token 身份（替身为 `test`）。

    旧用例锁的是「不传 studentId 就 400/40000」，接入鉴权后这个前提不成立——
    身份不再来自 query，客户端的自报值只做一致性校验。
    """
    response = client.get("/api/v1/teaching/conversations")

    assert response.status_code == 200
    assert response.json()["data"]["total"] == 0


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


def test_ui_page_jumps_to_same_origin_preview(client, monkeypatch):
    """`/ui` 必须跳到**同源**的前端，不能写死端口。

    原来的实现是 `location.replace("http://127.0.0.1:8000/#center/teaching")`，
    还会把 8000 改写成 5173——要求用户另外起一个静态服务，否则就是死链
    （实测：只起后端时该地址 404）。写死端口还有个副作用：后端换端口后
    页面能打开、接口全连不上，用户看不出原因。
    """
    monkeypatch.setattr(routes, "start_warm_up", lambda: None)

    body = client.get("/api/v1/teaching/ui").text

    assert "./preview/" in body
    assert "5173" not in body
    assert ":8000" not in body


def test_preview_serves_frontend_assets_same_origin(client, monkeypatch):
    """前端由后端托管：入口页与相对路径资源都取得到。

    这条锁的是「双击即跑」的最后一环——页面能打开**且**资源同源可加载。
    只验 200 不够，要看内容确实是平台前端；否则挂错目录也会通过。
    """
    monkeypatch.setattr(routes, "start_warm_up", lambda: None)

    page = client.get("/api/v1/teaching/preview/index.html")
    script = client.get("/api/v1/teaching/preview/app.js")

    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    # 入口页里的相对引用必须能解析到同一个挂载点下
    assert "./app.js" in page.text
    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]


def test_missing_frontend_says_which_directory(client, monkeypatch, tmp_path):
    """前端目录缺失时要直说缺哪个目录，而不是跳到一个 404。

    这是本次修复的同一个病根：原来 `location.replace` 指向一个不存在的地址，
    用户看到的是空白或 404，推断不出「部署时漏拷了 frontend/」。
    """
    monkeypatch.setattr(routes, "start_warm_up", lambda: None)
    monkeypatch.setattr(routes, "_FRONTEND_DIR", tmp_path / "not-there")

    response = client.get("/api/v1/teaching/ui")

    assert response.status_code == 503
    assert "not-there" in response.text
    assert "接口仍然可用" in response.text


def test_missing_frontend_makes_preview_explain_itself(client, monkeypatch, tmp_path):
    """目录缺失时静态路径也要给人话，而不是裸 404。"""
    monkeypatch.setattr(routes, "start_warm_up", lambda: None)
    monkeypatch.setattr(routes, "_PREVIEW_FILES", None)
    monkeypatch.setattr(routes, "_FRONTEND_DIR", tmp_path / "not-there")

    response = client.get("/api/v1/teaching/preview/index.html")

    assert response.status_code == 503
    assert "not-there" in response.text


def test_preview_is_a_plain_route_not_a_mount():
    """**锁死挂载方式**：不能改回 `router.mount()`。

    Mount 套在 `include_router(prefix=...)` 下依赖 FastAPI 版本：fastapi 0.115.0 +
    starlette 0.38.6（`requirements.txt` 允许的最低版本）会把子 router 的 Mount
    整块丢掉，`/api/v1/teaching/preview/*` 全 404，而 0.162 上正常——只在新版跑测试
    永远发现不了。普通 APIRoute 加前缀是所有版本都支持的老行为。

    实测记录（同一份前端目录）：
    | 写法     | fastapi 0.162 | fastapi 0.115 |
    |----------|---------------|---------------|
    | mount    | 200           | **404**       |
    | APIRoute | 200           | 200           |
    """
    paths = [route.path for route in routes.router.routes if isinstance(route, APIRoute)]

    assert "/preview/{path:path}" in paths
    assert not any(isinstance(route, Mount) for route in routes.router.routes)

