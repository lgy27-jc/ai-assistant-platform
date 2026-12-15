"""售前咨询路由、会话和留资回执。"""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.main import create_app
from contexts.sales_assistant.application.agent import ConsultingAgent, agent_policy
from contexts.sales_assistant.domain.models import CourseTree
from contexts.sales_assistant.domain.rules import redact_contacts
from contexts.sales_assistant.infrastructure import faq
from contexts.sales_assistant.infrastructure.catalog import CourseCatalog, local_tree
from contexts.sales_assistant.infrastructure.demo_tables import (
    DemoBase,
    LeadTouch,
    SalesRep,
    SalesTurn,
    SalesWindow,
)
from contexts.sales_assistant.tests.model_stub import planning_model
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.db.base import utcnow
from shared.infrastructure.db.models import ConversationMessage, Course, Lead
from shared.infrastructure.db.session import reset_engine
from shared.infrastructure.dependencies import (
    LazyLLM,
    lazy_llm_dep,
    reset_llm_cache,
    reset_memory,
    settings_dep,
)
from shared.infrastructure.http import HttpClient
from shared.infrastructure.llm.fake import FakeLLMAdapter

JAVA_SE = "1473766052560158722"
ADVISOR_REPLY = "顾问的联系电话是 12345678901。"


@pytest.fixture
def runtime(client, db_engine):
    DemoBase.metadata.create_all(db_engine)
    with Session(db_engine) as db:
        db.add_all(
            [
                Course(
                    courseId=JAVA_SE,
                    title="JavaSE 第一部分",
                    durationMinutes=120,
                    description="从环境安装到面向对象。",
                    syncedAt=utcnow(),
                ),
                Course(courseId="c_python", title="Python 基础"),
                SalesRep(rep_id="a", name="销售 A", position=1),
                SalesRep(rep_id="b", name="销售 B", position=2),
            ]
        )
        db.commit()
    model = planning_model()
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)
    return client, db_engine


def send(
    client, message, *, window="a-window", key=None, selection=None, sse=False, user="visitor"
):
    return client.post(
        "/api/v1/sales/chat",
        headers={"Accept": "text/event-stream"} if sse else {},
        json={
            "conversationId": window,
            "userId": user,
            "message": message,
            "clientMessageId": key,
            "selection": selection,
        },
    )


def body(response):
    assert response.status_code == 200, response.text
    envelope = response.json()
    assert set(envelope) == {"code", "message", "data", "traceId"}
    assert envelope["code"] == 0 and envelope["traceId"] == response.headers["x-trace-id"]
    return envelope["data"]


def stream_events(response):
    assert response.headers["content-type"].startswith("text/event-stream")
    return [
        (event.removeprefix("event: "), json.loads(data.removeprefix("data: ")))
        for frame in response.text.strip().split("\n\n")
        for event, data in [frame.split("\n")]
    ]


def test_consultation_stream_releases_only_decoded_answer_before_completion():
    consumed = []

    class Model:
        def stream(self, prompt, **kwargs):
            assert json.loads(prompt)["phase"] == "answer"
            for part in [
                '{"answer":"先了解\\u',
                "57fa础，",
                '再做\\"练习\\"。',
                '","invited_contact":true}',
            ]:
                consumed.append(part)
                yield part

    agent = ConsultingAgent(Model(), agent_policy())
    reply = agent.respond_stream({"question": "如何入门？"})
    assert next(reply) == "先了解基础，"
    assert len(consumed) == 2
    assert next(reply) == '再做"练习"。'
    assert len(consumed) == 3
    with pytest.raises(StopIteration) as end:
        next(reply)
    assert end.value.value.invited_contact


@pytest.mark.parametrize("ending", ["interrupted", "phone", "registration"])
def test_partial_sales_stream_never_exposes_sensitive_suffix_or_persists_failure(runtime, ending):
    client, engine = runtime

    class Model(FakeLLMAdapter):
        def stream(self, prompt, **kwargs):
            yield '{"answer":"先了解基础。'
            if ending == "interrupted":
                raise RuntimeError("provider failure")
            if ending == "phone":
                yield "请拨打 13800"
                yield "008230。"
            else:
                yield "已为您登记。"
            yield '"}'

    model = Model(['{"action":"respond"}'])
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)
    events = stream_events(send(client, "继续咨询", key="partial", sse=True))
    assert [name for name, _ in events] == ["meta", "delta", "error"]
    assert events[1][1] == {"text": "先了解基础。"}
    assert events[-1][1]["code"] == 50001
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(ConversationMessage)) == 0
        assert db.scalar(select(func.count()).select_from(SalesTurn)) == 0


def _click(client, table, name, **kwargs):
    row = next(row for row in table["rows"] if row["name"] == name)
    selection = {"tableId": table["tableId"], "itemId": row["itemId"]}
    return send(client, name, selection=selection, **kwargs)


@pytest.mark.parametrize(
    "plan",
    [
        {"action": "course_detail", "course": "Java 基础"},
        {"action": "course_detail", "course": "Java基础", "detail_mode": "question"},
        {"action": "course_detail", "query": "Java"},
        {"action": "course_detail", "course": "Java基础课程"},
        {"action": "list_courses", "scope": "all"},
        {"action": "list_courses", "scope": "direction"},
        {"action": "list_courses", "scope": "current"},
        {"action": "catalog", "direction": "Java基础"},
        {"action": "catalog", "job": "Java基础"},
    ],
)
def test_named_category_keeps_the_same_courses_across_plans(runtime, plan):
    client, engine = runtime
    direction, job = local_tree().job("1934275036285415426")
    with Session(engine) as db:
        synced = utcnow()
        db.get(Course, JAVA_SE).syncedAt = synced
        db.add_all(
            Course(courseId=course_id, title=f"JavaSE 第 {i} 部分", syncedAt=synced)
            for i, course_id in enumerate(job.courseIds[1:], 2)
        )
        db.add(Course(courseId="unrelated", title="JavaScript 入门", syncedAt=synced))
        db.commit()
    model = FakeLLMAdapter([json.dumps(plan), '{"action":"respond"}', '{"answer":"查询完成。"}'])
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)

    result = body(send(client, "有哪些 Java基础 课程？", key="browse"))
    assert json.loads(model.calls[0]["prompt"])["category_hint"] == {
        "direction": direction.name,
        "job": job.name,
    }
    assert [course["courseId"] for course in result["courses"]] == list(job.courseIds)
    assert (result["direction"], result["job"]) == (direction.name, job.name)
    assert [row["itemId"] for row in result["table"]["rows"]] == list(job.courseIds)
    assert result["answer"].startswith(
        f"「{job.name}」有 {len(job.courseIds)} 门课程，我帮您整理好啦。"
    )
    assert "点开课名就能看详情" in result["answer"]
    assert "「选择这门课」" in result["answer"] and "序号或课名" in result["answer"]
    assert result["answer"].count("「填写联系方式」") == 1
    assert "JavaSE 第一部分" not in result["answer"]
    assert "暂时没有找到" not in result["answer"]
    assert body(send(client, "2"))["courses"][0]["courseId"] == job.courseIds[1]


def test_category_hint_does_not_override_specific_course(runtime):
    client, engine = runtime
    with Session(engine) as db:
        db.add(Course(courseId="specific", title="Java基础实战", syncedAt=utcnow()))
        db.commit()
    result = body(send(client, "查课 Java基础实战"))
    assert [course["courseId"] for course in result["courses"]] == ["specific"]
    assert result["job"] is None and result["table"] is None


def test_browse_revalidates_category_ids_and_uses_new_catalog_names(runtime, monkeypatch):
    client, _ = runtime
    settings = Settings(
        course_api_base_url="http://courses.test", mbz_public_catalog_cache_minutes=5
    )
    client.app.dependency_overrides[settings_dep] = lambda: settings
    model = FakeLLMAdapter(
        [
            '{"action":"list_courses","scope":"all"}',
            '{"action":"course_detail","course":"交互原型"}',
        ]
    )
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)
    requests = []

    def respond(request):
        if request.url.path == "/getAllSubject":
            jobs = [{"id": "js", "name": "JavaScript"}, {"id": "ux", "name": "交互原型"}]
            tree = {"directions": [{"id": "web", "name": "网页开发", "jobs": jobs}]}
            return httpx.Response(200, json=tree)
        requests.append(dict(request.url.params))
        course = {"courseId": "live", "title": "第一讲"}
        return httpx.Response(200, json={"courses": [course]})

    monkeypatch.setattr(
        CourseCatalog,
        "_client",
        lambda self: HttpClient(self.remote_url, transport=httpx.MockTransport(respond)),
    )
    for question, job in [
        ("有哪些 ＪａｖａＳｃｒｉｐｔ 课程？", "JavaScript"),
        ("交互原型有哪些课", "交互原型"),
    ]:
        result = stream_events(send(client, question, sse=True))[-1][1]["data"]
        assert result["direction"] == "网页开发" and result["job"] == job
        assert result["courses"][0]["courseId"] == "live"
    assert requests == [
        {"directionId": "web", "jobId": "js"},
        {"directionId": "web", "jobId": "ux"},
    ]


@pytest.mark.parametrize(
    ("direction", "job", "expected"),
    [
        ("前端开发", "jquery", ["VueJS深度讲解"]),
        ("数据库开发", "数据库与JDBC", ["JDBC技术精讲(最新版本)", "MYSQL技术"]),
        ("人工智能", "大模型公共知识", []),
    ],
)
@pytest.mark.parametrize("sse", [False, True])
def test_category_click_uses_snapshot_for_both_answer_and_cards(
    runtime, direction, job, expected, sse
):
    client, engine = runtime
    with Session(engine) as db:
        synced_at = utcnow()
        db.add_all(
            Course(courseId=key, title=title, syncedAt=synced_at, durationMinutes=90)
            for key, title in [
                ("1486870786752380930", "VueJS深度讲解"),
                ("1473767670588416001", "JDBC技术精讲(最新版本)"),
                ("1928275357156421633", "MYSQL技术"),
            ]
        )
        db.commit()
    directions = body(send(client, "你好"))["table"]
    jobs = body(_click(client, directions, direction))["table"]

    model = client.app.dependency_overrides[lazy_llm_dep]().get()
    model.calls.clear()
    response = _click(client, jobs, job, key="category", sse=sse)
    if sse:
        events = stream_events(response)
        assert events[-1][0] == "done"
        result = events[-1][1]["data"]
        assert (
            "".join(data["text"] for event, data in events if event == "delta") == result["answer"]
        )
    else:
        result = body(response)
    assert body(_click(client, jobs, job, key="category")) == result
    assert model.calls == []
    assert [course["title"] for course in result["courses"]] == expected
    assert result["job"] == job and not result["leadCaptured"]
    if expected:
        if len(expected) == 1:
            assert result["table"]["kind"] == "course" and "小时" not in result["answer"]
            assert [row["name"] for row in result["table"]["rows"]] == expected
            assert result["courses"][0]["durationMinutes"] == 90
            assert result["answer"].count(expected[0]) == 1
            assert job in result["answer"] and "1 门课程" in result["answer"]
            assert result["answer"].index(job) < result["answer"].index(expected[0])
            assert "手机号或微信号" in result["answer"]
        else:
            assert f"{len(expected)} 门" in result["answer"]
            assert not any(title in result["answer"] for title in expected)
            assert [row["name"] for row in result["table"]["rows"]] == expected
    else:
        assert result["table"] is None and result["handoffAvailable"]
        assert result["continueTableId"] == jobs["tableId"]
        assert "暂时还没有课上架" in result["answer"]
        assert "手机号或微信号" in result["answer"] and "同步" not in result["answer"]
        with Session(engine) as db:
            assert db.scalar(select(func.count()).select_from(Lead)) == 0


def test_known_course_missing_from_cache_is_not_an_empty_category(runtime):
    client, _ = runtime
    directions = body(send(client, "你好"))["table"]
    jobs = body(_click(client, directions, "前端开发"))["table"]
    result = body(_click(client, jobs, "jquery"))
    assert result["courses"] == [] and result["handoffAvailable"]
    assert "课程信息稍后同步" in result["answer"] and "暂时还没有课上架" not in result["answer"]
    assert "手机号" not in result["answer"] and "微信" not in result["answer"]


def test_empty_category_offers_contact_without_another_lookup(runtime):
    client, _ = runtime
    model = FakeLLMAdapter(
        [
            '{"action":"catalog","job":"大模型公共知识"}',
            '{"action":"course_detail","course":"JavaSE 第一部分"}',
            '{"action":"respond"}',
            '{"answer":"请留下手机号。","invited_contact":true}',
        ]
    )
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)
    result = body(send(client, "大模型公共知识有哪些课？"))
    assert len(model.calls) == 1
    assert result["courses"] == [] and result["table"] is None
    assert "暂时还没有课上架" in result["answer"] and "手机号或微信号" in result["answer"]


@pytest.fixture
def empty_category_window(runtime):
    client, engine = runtime
    direction = next(d for d in local_tree().directions if d.name == "人工智能")
    alternative = direction.jobs[1]
    with Session(engine) as db:
        synced = utcnow()
        db.add_all(
            Course(
                courseId=key, title=f"算法课程 {i}", description=f"算法简介 {i}", syncedAt=synced
            )
            for i, key in enumerate(alternative.courseIds, 1)
        )
        db.commit()
    directions = body(send(client, "你好"))["table"]
    jobs = body(_click(client, directions, direction.name))["table"]
    assert jobs["rows"][2]["name"] == "大模型公共知识"
    empty = body(send(client, "3", key="empty"))
    assert "暂时还没有课上架" in empty["answer"]
    assert body(send(client, "3", key="empty")) == empty

    return client, direction, jobs, empty


def test_browse_after_empty_category(empty_category_window):
    client, direction, jobs, empty = empty_category_window
    model = client.app.dependency_overrides[lazy_llm_dep]().get()
    model.calls.clear()
    result = body(send(client, "有什么课程？"))
    assert result["job"] is None and result["courses"] == []
    assert result["table"]["rows"] == jobs["rows"]
    prompt = json.loads(model.calls[0]["prompt"])
    assert prompt["state"]["jobId"] is None
    assert prompt["option_table"] == jobs
    assert prompt["history"][-1]["text"] == redact_contacts(empty["answer"])
    assert prompt["history"][-2] == {"role": "user", "text": "3"}
    assert prompt["history"][-3]["options"]["by_number"]["2"] == direction.jobs[1].name
    assert body(send(client, "2"))["job"] == direction.jobs[1].name


def test_switch_by_number_then_ask_for_alternatives_and_reselect_parent(empty_category_window):
    client, direction, jobs, empty = empty_category_window
    model = FakeLLMAdapter(
        ['{"action":"list_courses","scope":"direction"}', '{"action":"respond"}']
    )
    selected = body(send(client, "2"))
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)
    assert selected["job"] == direction.jobs[1].name
    assert [c["courseId"] for c in selected["courses"]] == list(direction.jobs[1].courseIds)
    assert not model.calls
    alternatives = body(send(client, "有什么课程？"))
    prompt = json.loads(model.calls[0]["prompt"])
    assert prompt["state"]["jobId"] == direction.jobs[1].id
    assert prompt["option_table"] == selected["table"]
    assert [entry["text"] for entry in prompt["history"][-4:]] == [
        "3",
        redact_contacts(empty["answer"]),
        "2",
        redact_contacts(selected["answer"]),
    ]
    assert alternatives["job"] is None and alternatives["table"]["rows"] == jobs["rows"]
    assert json.loads(model.calls[-1]["prompt"])["option_table"] == alternatives["table"]
    reselected = body(send(client, direction.name))
    assert reselected["table"]["rows"] == jobs["rows"]


def test_new_course_table_takes_precedence_and_content_followup_keeps_course(empty_category_window):
    client, _, _, _ = empty_category_window
    courses = body(send(client, "2"))["table"]
    assert courses["kind"] == "course"
    selected = body(send(client, "1"))
    assert selected["courses"][0]["courseId"] == courses["rows"][0]["itemId"]
    assert selected["courses"][0]["description"] in selected["answer"]
    assert selected["answer"].count("手机号或微信号") == 1 and not selected["leadCaptured"]
    followup = body(send(client, "这门课主要讲什么？"))
    assert followup["answer"] == selected["courses"][0]["description"]


@pytest.mark.parametrize("switch_first", [False, True])
def test_reselect_parent_clears_empty_or_valid_job(empty_category_window, switch_first):
    client, direction, jobs, _ = empty_category_window
    if switch_first:
        assert body(send(client, "2"))["courses"]
    reselected = body(send(client, direction.name))
    assert reselected["job"] is None and not reselected["courses"]
    assert reselected["table"]["rows"] == jobs["rows"]


@pytest.mark.parametrize("outage", [False, True])
def test_filtered_category_without_subject_course_ids(runtime, monkeypatch, outage):
    client, _ = runtime
    settings = Settings(
        environment="dev", database_url="sqlite://", course_api_base_url="http://courses.test"
    )
    client.app.dependency_overrides[settings_dep] = lambda: settings

    def respond(request):
        if request.url.path == "/getAllSubject":
            jobs = [{"id": "first", "name": "新分类"}, {"id": "second", "name": "待上架"}]
            return httpx.Response(
                200, json={"directions": [{"id": "web", "name": "开发", "jobs": jobs}]}
            )
        assert request.url.path == "/getFrontCourseList"
        assert request.url.params["directionId"] == "web"
        if request.url.params["jobId"] == "first":
            return httpx.Response(200, json={"courses": [{"courseId": "new", "title": "新课程"}]})
        return httpx.Response(503) if outage else httpx.Response(200, json={"courses": []})

    monkeypatch.setattr(
        CourseCatalog,
        "_client",
        lambda self: HttpClient(
            settings.course_api_base_url, transport=httpx.MockTransport(respond), retries=0
        ),
    )
    directions = body(send(client, "你好"))["table"]
    jobs = body(_click(client, directions, "开发"))["table"]
    first = body(_click(client, jobs, "新分类"))
    assert first["courses"][0]["courseId"] == "new" and "新课程" in first["answer"]
    second = body(_click(client, jobs, "待上架"))
    assert second["courses"] == [] and second["table"] is None
    assert ("暂时还没有课上架" in second["answer"]) is not outage
    assert ("课程信息稍后同步" in second["answer"]) is outage
    assert ("手机号或微信号" in second["answer"]) is not outage
    assert second["retryable"] is outage


def test_dev_startup_creates_sales_tables_for_first_greeting(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "dev")
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("DOMAIN_AUTO_MOUNT", "true")
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("SALES_FAQ_MODE", "markdown")
    get_settings.cache_clear()
    reset_engine()
    reset_llm_cache()
    reset_memory()
    try:
        application = create_app()
        application.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(planning_model)
        with TestClient(application) as client:
            greeting = body(send(client, "你好", window="first-greeting"))
            assert greeting["table"]["kind"] == "direction"
            assert greeting["answer"].startswith("你好！我是小聪～")
        with TestClient(application) as client:
            response = send(client, "你好", window="first-greeting", user="another-visitor")
            assert response.status_code == 403
    finally:
        reset_memory()
        reset_llm_cache()
        reset_engine()
        get_settings.cache_clear()


@pytest.mark.parametrize(
    ("environment", "url"), [("prod", "sqlite://"), ("dev", "mysql+pymysql://db/test")]
)
def test_sales_enabled_in_all_environments(environment, url):
    """售前咨询是正式功能：dev/prod、SQLite/MySQL 均启用，不再按环境短路 404。"""
    from contexts.sales_assistant.interface.dependencies import sales_demo_enabled

    assert sales_demo_enabled(Settings(environment=environment, database_url=url)) is True


def test_swagger_provides_a_runnable_greeting_example(runtime):
    client, _ = runtime
    route = "/api/v1/sales/chat"
    operation = client.get("/openapi.json").json()["paths"][route]["post"]
    assert "404" not in operation["responses"]
    assert all(param["name"].lower() != "accept" for param in operation.get("parameters", []))
    media = operation["requestBody"]["content"]["application/json"]
    example = media["examples"]["greeting"]["value"]
    assert example["message"] == "你好"
    assert body(client.post(route, json=example))["table"]["kind"] == "direction"


@pytest.mark.parametrize(
    "invalid_fields",
    [
        {"conversationId": " "},
        {"userId": "v" * 65},
        {"message": " "},
        {"message": "课" * 2001},
        {"clientMessageId": "m" * 65},
        {"selection": {"tableId": "table-without-item"}},
    ],
)
def test_invalid_request_does_not_call_model_or_store_messages(runtime, invalid_fields):
    client, engine = runtime
    model = client.app.dependency_overrides[lazy_llm_dep]().get()
    payload = {"conversationId": "window", "userId": "visitor", "message": "你好"}
    response = client.post(
        "/api/v1/sales/chat",
        headers={"Accept": "text/event-stream"},
        json={**payload, **invalid_fields},
    )

    assert response.status_code == 400
    assert response.json()["code"] == 40000
    assert response.json()["traceId"] == response.headers["x-trace-id"]
    assert model.calls == []
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(ConversationMessage)) == 0


def test_explicitly_unacceptable_sse_uses_json(runtime):
    client, _ = runtime
    response = client.post(
        "/api/v1/sales/chat",
        headers={"Accept": "text/event-stream;q=0, application/json"},
        json={"conversationId": "window", "userId": "visitor", "message": "你好"},
    )

    assert body(response)["table"]["kind"] == "direction"


@pytest.mark.parametrize("sse", [False, True])
def test_catalog_invites_a_choice_without_repeating_the_menu(runtime, sse):
    client, _ = runtime
    model = FakeLLMAdapter(['{"action":"catalog"}', '{"action":"respond"}'])
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)
    response = send(client, "你们有哪些课程？", sse=sse)
    result = stream_events(response)[-1][1]["data"] if sse else body(response)
    rows = result["table"]["rows"]
    assert result["table"]["kind"] == "direction" and rows
    assert f"我们目前有 {len(rows)} 个课程方向，您想先了解哪个呢？" in result["answer"]
    assert "回我序号" in result["answer"]
    assert all(row["name"] not in result["answer"] for row in rows)
    assert not result["canLeaveContact"] and "填写联系方式" not in result["answer"]
    jobs = body(send(client, "2"))
    assert jobs["table"]["kind"] == "job" and not jobs["canLeaveContact"]
    assert rows[1]["name"] in jobs["answer"] and "我帮您看看" in jobs["answer"]


def test_course_question_continues_at_the_current_category(runtime):
    client, engine = runtime
    with Session(engine) as db:
        synced_at = utcnow()
        db.get(Course, JAVA_SE).syncedAt = synced_at
        db.get(Course, "c_python").syncedAt = synced_at
        db.add(Course(courseId="1473766052782456834", title="JavaSE 第二部分", syncedAt=synced_at))
        db.commit()

    first = body(send(client, "有什么课程？"))
    assert first["table"]["kind"] == "direction" and first["courses"] == []
    assert "方向" in first["answer"] and "手机号" not in first["answer"]

    jobs = body(_click(client, first["table"], "后端开发"))["table"]
    again = body(send(client, "请问，你们都有哪些课？"))
    assert again["table"]["kind"] == "job" and again["courses"] == []
    assert "后端开发" in again["answer"] and again["job"] is None
    assert again["table"]["rows"] == jobs["rows"]

    selected = body(send(client, "Java基础"))
    assert selected["table"]["kind"] == "course"
    scoped = body(send(client, "有什么课程？"))
    assert scoped["direction"] == "后端开发" and scoped["job"] == "Java基础"
    assert [item["title"] for item in scoped["courses"]] == ["JavaSE 第一部分", "JavaSE 第二部分"]
    assert scoped["table"]["rows"] == selected["table"]["rows"]
    assert "手机号" not in scoped["answer"]
    assert body(send(client, "2"))["courses"][0]["title"] == "JavaSE 第二部分"
    assert body(send(client, "课程有哪些"))["table"]["rows"] == scoped["table"]["rows"]
    assert body(send(client, "我想学编程", window="new"))["table"]["kind"] == "direction"
    all_courses = body(send(client, "全部课程"))
    assert "Python 基础" in [item["title"] for item in all_courses["courses"]]


def test_course_and_lead_replay_across_transports(runtime):
    client, engine = runtime
    opened = body(send(client, "想学编程"))
    assert [row["name"] for row in opened["table"]["rows"]] == [
        "人工智能",
        "前端开发",
        "后端开发",
        "数据库开发",
    ]
    assert "手机号" not in opened["answer"]
    jobs = body(send(client, "3", key="jobs"))
    assert jobs["table"]["kind"] == "job" and "手机号" not in jobs["answer"]
    row = next(row for row in jobs["table"]["rows"] if row["name"] == "Java基础")
    choice = {"tableId": jobs["table"]["tableId"], "itemId": row["itemId"]}
    response = send(client, row["name"], key="choose", selection=choice, sse=True)
    events = stream_events(response)
    assert events[0] == ("meta", {"traceId": response.headers["x-trace-id"]})
    assert events[-1][0] == "done"
    same = body(send(client, row["name"], key="choose", selection=choice))
    assert events[-1][1]["data"] == same
    assert "".join(data["text"] for event, data in events if event == "delta") == same["answer"]
    assert same["courses"][0]["courseId"] == JAVA_SE and "手机号" in same["answer"]

    number = "13800008654"
    response = send(client, number, key="lead", sse=True)
    captured = stream_events(response)[-1][1]["data"]
    assert captured == body(send(client, number, key="lead")) and captured["leadCaptured"]
    assert number not in response.text
    assert send(client, "换成另一条消息", key="lead").status_code == 409
    assert send(client, "你好", user="other-visitor").status_code == 403
    assert body(send(client, row["name"], window="other-window", selection=choice))["courses"] == []
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(LeadTouch)) == 1
        assert db.scalar(select(func.count()).select_from(Lead)) == 1
        assert all(
            number not in message for message in db.scalars(select(ConversationMessage.message))
        )


@pytest.mark.parametrize("sse", [False, True])
@pytest.mark.parametrize("offline", [False, True])
def test_beginner_prompt_without_local_vector_index(runtime, monkeypatch, tmp_path, sse, offline):
    client, _ = runtime
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SALES_FAQ_MODE", raising=False)
    monkeypatch.setattr(faq, "search_similar", lambda *a, **kw: [])
    monkeypatch.setattr(faq, "collection_exists", lambda *a, **kw: False)
    if offline:
        _model_outage(client)
    response = send(client, "零基础应该学什么？", sse=sse)
    result = stream_events(response)[-1][1]["data"] if sse else body(response)
    assert result["intent"] == "study_faq" and not result["retryable"]
    assert "零基础" in result["faqSources"][0]
    assert "Python" in result["answer"] and "前端" in result["answer"]
    assert not result["canLeaveContact"]
    assert result["table"]["kind"] == "direction"
    assert [r["itemId"] for r in result["table"]["rows"]] == [d.id for d in local_tree().directions]
    assert body(send(client, "2"))["direction"] == "前端开发"


@pytest.mark.parametrize("question", ["我想学编程", "零基础应该学什么？"])
@pytest.mark.parametrize("method", ["name", "click"])
def test_intro_menu_keeps_interest_until_choice(empty_category_window, db_engine, question, method):
    client, direction, _, empty = empty_category_window
    result = body(send(client, question, key="guide"))
    assert result["table"]["kind"] == "direction" and result["faqSources"]
    assert not result["canLeaveContact"]
    assert body(send(client, question, key="guide")) == result
    with Session(db_engine) as db:
        window = db.get(SalesWindow, "a-window")
        assert window.focus["emptyInterest"]["job"] == empty["job"]
        message = db.get(ConversationMessage, result["table"]["tableId"])
        assert message.sources == result["faqSources"]
    selected = (
        _click(client, result["table"], "前端开发")
        if method == "click"
        else send(client, "前端开发")
    )
    jobs = body(selected)
    assert jobs["direction"] == "前端开发" and jobs["table"]["kind"] == "job"
    assert jobs["direction"] != direction.name
    with Session(db_engine) as db:
        assert db.get(SalesWindow, "a-window").focus["emptyInterest"] is None


@pytest.mark.parametrize("question", ["如何报名？", "能自学吗？", "零基础报名后可以退款吗？"])
def test_non_guidance_faq_does_not_offer_direction_menu(runtime, question):
    client, _ = runtime
    assert body(send(client, question))["table"] is None


@pytest.mark.parametrize(
    ("question", "advice"), [("我想学编程", "目标岗位"), ("零基础应该学什么？", "前端基础")]
)
def test_empty_catalog_keeps_verified_advice_without_placeholder_rows(
    runtime, monkeypatch, question, advice
):
    client, _ = runtime
    monkeypatch.setattr(CourseCatalog, "load_tree", lambda self: (CourseTree(directions=()), False))
    result = body(send(client, question))
    assert advice in result["answer"] and "点一下" not in result["answer"]
    assert result["table"] is None and result["handoffAvailable"]


@pytest.mark.parametrize(
    ("environment", "env_file", "override", "dense"),
    [
        ("prod", "", None, True),
        ("prod", "markdown", None, False),
        ("dev", "dense", None, True),
        ("dev", "dense", "markdown", False),
        ("dev", "markdown", "dense", True),
    ],
)
def test_faq_source_honors_publication_mode(
    runtime, monkeypatch, tmp_path, environment, env_file, override, dense
):
    client, _ = runtime
    monkeypatch.chdir(tmp_path)
    if env_file:
        (tmp_path / ".env").write_text(f"SALES_FAQ_MODE={env_file}\n")
    monkeypatch.delenv("SALES_FAQ_MODE", raising=False)
    if override:
        monkeypatch.setenv("SALES_FAQ_MODE", override)
    settings = get_settings().model_copy(update={"environment": environment})
    client.app.dependency_overrides[settings_dep] = lambda: settings
    monkeypatch.setattr(faq, "search_similar", lambda *a, **kw: [])
    monkeypatch.setattr(faq, "collection_exists", lambda *a, **kw: False)
    result = body(send(client, "零基础应该学什么？"))
    assert result["retryable"] is dense
    assert bool(result["faqSources"]) is not dense


def test_faq_followup_invite_decline_handoff_and_new_window(runtime):
    client, _ = runtime
    trial = body(send(client, "可以试听吗？"))
    assert "3 天" in trial["answer"] and trial["faqSources"]
    assert trial["handoffAvailable"] and not trial["handoffRecorded"]
    assert "演示" not in trial["answer"] and trial["answer"].count(ADVISOR_REPLY) == 1
    followup = body(send(client, "你刚才说几天？怎么申请？"))
    assert "3 天" in followup["answer"] and "顾问" in followup["answer"]
    same_number_in_fresh_window = body(send(client, "5", window="new-window"))
    assert "还没有可以选的项目" in same_number_in_fresh_window["answer"]
    body(send(client, "后端开发"))
    first = body(send(client, "Java基础"))
    assert "填写联系方式" in first["answer"] and "手机号或微信号" in first["answer"]
    assert "17700000000" not in first["answer"] and "例如" not in first["answer"]
    outside = body(send(client, "帮我写一封请假信"))
    assert outside["job"] == "Java基础" and "课程和报名" in outside["answer"]
    body(send(client, "暂时不留"))
    same_job = body(send(client, "Java基础"))
    assert "手机号" not in same_job["answer"] and "17700000000" not in same_job["answer"]
    unknown = body(send(client, "全额退款政策是什么？"))
    assert unknown["handoffAvailable"] and not unknown["faqSources"]
    assert "暂时没查到" in unknown["answer"]
    request = body(send(client, "转人工"))
    assert request["handoffRecorded"] and not request["canLeaveContact"]
    assert request["answer"] == ADVISOR_REPLY


@pytest.mark.parametrize("sse", [False, True])
def test_declining_contact_keeps_course_without_requesting_contact_again(runtime, sse):
    client, engine = runtime
    selected = body(send(client, JAVA_SE))
    course = selected["courses"][0]
    assert course["description"] in selected["answer"] and not selected["canLeaveContact"]
    model = client.app.dependency_overrides[lazy_llm_dep]().get()
    model.calls.clear()
    response = send(client, "不留资", key="decline", sse=sse)
    result = stream_events(response)[-1][1]["data"] if sse else body(response)
    assert result == body(send(client, "不留资", key="decline"))
    assert len(model.calls) == 1
    assert "不留联系方式也可以继续咨询" in result["answer"]
    assert "演示" not in result["answer"] and result["answer"].count(ADVISOR_REPLY) == 1
    assert not any(
        word in result["answer"]
        for word in (course["title"], course["description"], "小时", "手机号", "微信号", "姓氏")
    )
    assert not result["courses"] and not result["table"] and not result["leadCaptured"]
    assert not result["canLeaveContact"] and not result["handoffRecorded"]
    followup = body(send(client, "这门课主要讲什么？"))
    assert followup["answer"] == course["description"]
    with Session(engine) as db:
        assert not db.scalars(select(Lead)).all()


@pytest.mark.parametrize(
    "message",
    [
        "人工电话是多少？",
        "怎么联系人工顾问？",
        "可以转人工吗？",
        "人工客服怎么联系？",
        "客服电话是多少？",
        "顾问的电话是多少？",
        "我想联系课程顾问",
        "我要联系顾问",
    ],
)
def test_phone_queries_return_human_support_without_recording_a_lead(runtime, message):
    client, _ = runtime
    result = body(send(client, message))
    assert result["handoffRecorded"] and not result["leadCaptured"]
    assert not result["canLeaveContact"] and result["answer"] == ADVISOR_REPLY


@pytest.mark.parametrize("sse", [False, True])
def test_advisor_button_shows_configured_number_in_production_without_a_model(runtime, sse):
    client, engine = runtime
    settings = get_settings().model_copy(update={"environment": "prod"})
    client.app.dependency_overrides[settings_dep] = lambda: settings
    model = client.app.dependency_overrides[lazy_llm_dep]().get()
    response = send(client, "我要联系顾问", key="advisor", sse=sse)
    result = stream_events(response)[-1][1]["data"] if sse else body(response)
    assert result["handoffRecorded"] and not result["canLeaveContact"]
    assert result["answer"] == ADVISOR_REPLY and not result["leadCaptured"]
    if sse:
        chunks = [event["text"] for kind, event in stream_events(response) if kind == "delta"]
        assert "".join(chunks) == ADVISOR_REPLY
    assert result == body(send(client, "我要联系顾问", key="advisor"))
    assert not model.calls
    with Session(engine) as db:
        assert not db.scalars(select(Lead)).all()


def test_advisor_after_empty_category_keeps_phone_and_form_separate(empty_category_window):
    client, _, jobs, empty = empty_category_window
    assert empty["handoffAvailable"] and empty["canLeaveContact"]
    result = body(send(client, "我要联系顾问", key="advisor"))
    assert result["handoffRecorded"] and result["answer"] == ADVISOR_REPLY
    assert not result["canLeaveContact"] and not result["leadCaptured"]
    assert result["continueTableId"] == jobs["tableId"]
    assert body(send(client, "填写联系方式"))["canLeaveContact"]


@pytest.mark.parametrize("message", ["不想联系顾问", "不需要联系课程顾问", "别帮我找顾问"])
def test_declining_advisor_is_not_a_handoff(runtime, message):
    client, _ = runtime
    reply = body(send(client, message))
    assert not reply["handoffRecorded"] and not reply["canLeaveContact"]


def test_old_advisor_number_is_removed_from_replay_and_history(runtime):
    client, engine = runtime
    body(send(client, "转人工", key="old"))
    old_answer = "顾问的演示号码是 123456789。"
    with Session(engine) as db:
        receipt = db.get(SalesTurn, ("a-window", "old"))
        receipt.response = {**receipt.response, "answer": old_answer, "canLeaveContact": False}
        row = db.scalar(select(ConversationMessage).where(ConversationMessage.role == "assistant"))
        row.message = "可以继续咨询。" + old_answer
        db.commit()

    response = send(client, "转人工", key="old", sse=True)
    assert "演示" not in response.text and "123456789" not in response.text
    assert stream_events(response)[-1][1]["data"]["answer"]
    body(send(client, "你好"))
    model = client.app.dependency_overrides[lazy_llm_dep]().get()
    assert json.loads(model.calls[0]["prompt"])["history"][-1]["text"] == "可以继续咨询。"


def test_contact_and_handoff_in_one_message_confirm_registration_and_show_advisor(runtime):
    client, _ = runtime
    message = "我要转人工，我的手机号是13800008012"
    response = send(client, message, key="combined", sse=True)
    result = stream_events(response)[-1][1]["data"]
    assert result == body(send(client, message, key="combined"))
    assert result["leadCaptured"] and result["handoffRecorded"]
    assert result["answer"] == "已经帮您登记好啦！" + ADVISOR_REPLY
    assert not result["canLeaveContact"]
    assert "13800008012" not in response.text
    again = body(send(client, "我要联系顾问"))
    assert again["answer"] == ADVISOR_REPLY and not again["canLeaveContact"]


def test_explicit_handoff_is_saved_even_when_model_skips_the_tool(runtime):
    client, engine = runtime
    model = FakeLLMAdapter(['{"action":"respond"}', '{"answer":"小聪可以帮您。"}'])
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)

    result = body(send(client, "请转人工", key="human"))

    assert result["handoffRecorded"] and not result["leadCaptured"]
    assert not result["canLeaveContact"] and result["answer"] == ADVISOR_REPLY
    with Session(engine) as db:
        saved = db.scalar(
            select(ConversationMessage).where(ConversationMessage.role == "assistant")
        )
        assert saved.meta["handoffRecorded"] is True


@pytest.mark.parametrize("failed_path", ("/getAllSubject", "/getFrontCourseList"))
def test_course_fallback_is_consistent_in_json_and_sse(runtime, monkeypatch, failed_path):
    client, _ = runtime
    settings = Settings(
        environment="dev", database_url="sqlite://", course_api_base_url="http://courses.test"
    )
    client.app.dependency_overrides[settings_dep] = lambda: settings
    paths = []

    def respond(request):
        paths.append(request.url.path)
        if request.url.path == failed_path:
            return httpx.Response(503)
        if request.url.path == "/getFrontCourseList":
            assert not request.url.params
            course = {"courseId": JAVA_SE, "title": "JavaSE 第一部分", "durationMinutes": 120}
            return httpx.Response(200, json={"code": 0, "data": {"courses": [course]}})
        assert request.url.path == "/getAllSubject"
        tree = local_tree().model_dump(mode="json")
        for direction in tree["directions"]:
            for job in direction["jobs"]:
                job["courseIds"] = ["remote-course-id"]
        return httpx.Response(200, json=tree)

    monkeypatch.setattr(
        CourseCatalog,
        "_client",
        lambda self: HttpClient(
            settings.course_api_base_url, retries=0, transport=httpx.MockTransport(respond)
        ),
    )
    listing = body(send(client, "Java基础", key="list"))
    response = send(client, "JavaSE 第一部分有多少分钟？", key="duration", sse=True)
    events = stream_events(response)
    duration = events[-1][1]["data"]

    assert listing["courses"][0]["courseId"] == duration["courses"][0]["courseId"] == JAVA_SE
    assert "课程信息稍后同步" in listing["answer"]
    assert ("课程信息稍后同步" in duration["answer"]) == (failed_path == "/getFrontCourseList")
    assert "120 分钟" in duration["answer"]
    assert "".join(data["text"] for event, data in events if event == "delta") == duration["answer"]
    assert duration == body(send(client, "JavaSE 第一部分有多少分钟？", key="duration"))
    assert paths == ["/getAllSubject"] + ["/getFrontCourseList"] * (
        1 if failed_path == "/getAllSubject" else 2
    )


@pytest.mark.parametrize("sse", [False, True])
def test_unknown_job_from_real_catalog_returns_no_courses(runtime, sse):
    client, _ = runtime
    # The stub deliberately asks for an unknown job. The real snapshot supplies the lookup.
    model = FakeLLMAdapter(
        [
            '{"action":"catalog","job":"未知岗位"}',
            '{"action":"respond"}',
            '{"answer":"稍等。"}',
        ]
    )
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)
    response = send(client, "想找一个不存在的岗位", sse=sse)
    if sse:
        event, payload = stream_events(response)[-1]
        assert event == "done"
        result = payload["data"]
    else:
        result = body(response)
    assert result["courses"] == []
    assert "暂时没有找到匹配的课程" in result["answer"]


def test_course_duration_uses_synced_minutes_and_user_schedule(runtime):
    client, _ = runtime
    course = body(send(client, "JavaSE 第一部分有多少分钟？", key="duration"))
    assert course["courses"][0]["courseId"] == JAVA_SE
    assert course["courses"][0]["durationMinutes"] == 120
    assert "120 分钟" in course["answer"]
    waiting = body(send(client, "多久能学完？", key="missing-daily"))
    assert "每天" in waiting["answer"]
    estimate = body(send(client, "每天能学 30 分钟", key="daily"))
    assert "4 天" in estimate["answer"] and "不含额外练习" in estimate["answer"]
    fresh = body(send(client, "多久能学完？", key="no-course", window="new-window"))
    assert "哪门课程" in fresh["answer"]


def test_employment_answer_then_faq_support_on_explicit_followup(runtime):
    client, _ = runtime
    result = body(send(client, "包就业吗？"))
    assert "不承诺包就业" in result["answer"]
    assert any("包就业吗" in source for source in result["faqSources"])
    followed = body(send(client, "有简历修改和模拟面试吗？"))
    assert followed["faqSources"]
    assert "简历修改" in followed["answer"] and "模拟面试" in followed["answer"]


def test_model_sees_recent_questions_answers_and_options_in_this_window_only(runtime):
    client, engine = runtime
    model = client.app.dependency_overrides[lazy_llm_dep]().get()
    first = body(send(client, "你好", key="one"))
    previous = body(send(client, "可以试听吗？", key="two"))
    body(send(client, "刚才说几天？怎么申请？", key="three"))
    prompt = json.loads(model.calls[-1]["prompt"])
    assert prompt["history"] == [
        {"role": "user", "text": "你好"},
        {
            "role": "assistant",
            "text": redact_contacts(first["answer"]),
            "options": {
                "kind": "direction",
                "count": len(first["table"]["rows"]),
                "by_number": {str(r["number"]): r["name"] for r in first["table"]["rows"]},
            },
        },
        {"role": "user", "text": "可以试听吗?"},
        {
            "role": "assistant",
            "text": redact_contacts(previous["answer"]),
        },
    ]
    body(send(client, "你好", key="one", window="reloaded"))
    assert json.loads(model.calls[-1]["prompt"])["history"] == []
    with Session(engine) as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ConversationMessage)
                .where(ConversationMessage.conversationId == "a-window")
            )
            == 6
        )


def test_access_and_replay_precede_the_model(runtime):
    client, _ = runtime
    model = client.app.dependency_overrides[lazy_llm_dep]().get()
    first = body(send(client, "你好", key="fixed"))
    calls = len(model.calls)

    def unavailable():
        pytest.fail("重放和归属校验不得初始化模型")

    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(unavailable)
    assert body(send(client, "你好", key="fixed")) == first
    assert send(client, "你好", user="intruder", key="fixed").status_code == 403
    assert send(client, "另一条消息", key="fixed").status_code == 409
    assert len(model.calls) == calls


def test_selection_does_not_send_unverified_ids_or_regenerate_category_rows(runtime):
    client, _ = runtime
    model = client.app.dependency_overrides[lazy_llm_dep]().get()
    greeting = body(send(client, "你好"))
    table = greeting["table"]
    assert all(row["name"] not in greeting["answer"] for row in table["rows"])
    known = {"tableId": table["tableId"], "itemId": table["rows"][0]["itemId"]}
    unknown = {"tableId": table["tableId"], "itemId": "unverified-item"}

    model.calls.clear()
    body(send(client, "选择项目", selection=unknown))
    assert json.loads(model.calls[0]["prompt"])["selected_option"] == {"valid": False}
    assert all(unknown["itemId"] not in call["prompt"] for call in model.calls)

    model.calls.clear()
    body(send(client, "选择项目", selection={**unknown, "tableId": "unverified-table"}))
    assert json.loads(model.calls[0]["prompt"])["selected_option"] == {"valid": False}
    assert all("unverified-table" not in call["prompt"] for call in model.calls)

    model.calls.clear()
    result = body(send(client, "选择项目", selection=known))
    assert result["table"]["kind"] == "job"
    assert table["rows"][0]["name"] in result["answer"]
    assert all(row["name"] not in result["answer"] for row in result["table"]["rows"])
    assert not model.calls


def test_only_model_decision_can_trigger_lead_registration(runtime):
    client, engine = runtime
    model = FakeLLMAdapter(['{"action":"clarify"}', '{"answer":"您希望小聪帮您登记这条信息吗？"}'])
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)
    secret = "13800008765"
    result = body(send(client, f"这是课程讲义里的示例号码 {secret}"))
    assert not result["leadCaptured"]
    assert all(secret not in call["prompt"] for call in model.calls)
    assert "[手机号已隐藏]" in model.calls[0]["prompt"]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Lead)) == 0


@pytest.mark.parametrize("sse", (False, True))
def test_model_cannot_announce_an_uncommitted_registration(runtime, sse):
    client, engine = runtime
    model = FakeLLMAdapter(['{"action":"respond"}', '{"answer":"您的联系方式已登记。"}'])
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)

    response = send(client, "你好", key="unregistered", sse=sse)
    result = stream_events(response)[-1][1]["data"] if sse else body(response)

    assert not result["leadCaptured"] and result["leadId"] is None
    assert "已登记" not in response.text
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Lead)) == 0
        saved = db.scalar(
            select(ConversationMessage).where(ConversationMessage.role == "assistant")
        )
        assert saved.message == result["answer"]


@pytest.mark.parametrize("sse", [False, True])
def test_internal_server_error_prompts_retry_without_details(runtime, monkeypatch, sse):
    from contexts.sales_assistant.application.service import SalesService

    client, engine = runtime

    def fail(self, tools, dialog):
        raise RuntimeError("internal-diagnostic-do-not-display")

    monkeypatch.setattr(SalesService, "_act", fail)
    response = send(client, "你好", sse=sse)
    if sse:
        event, problem = stream_events(response)[-1]
        assert event == "error"
    else:
        assert response.status_code == 500
        problem = response.json()
    assert problem["code"] == 50000 and problem["traceId"]
    assert "请稍后再试" in problem["message"] and "internal-diagnostic" not in response.text
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(ConversationMessage)) == 0


def test_model_failure_during_lead_wording_keeps_verified_capture(runtime):
    client, engine = runtime
    working_model = client.app.dependency_overrides[lazy_llm_dep]().get()
    broken_model = FakeLLMAdapter(
        [
            '{"action":"capture_lead"}',
            '{"action":"respond"}',
            "invalid answer",
            "invalid retry",
        ]
    )
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: broken_model)
    message = "13800008023"
    result = body(send(client, message, key="retry-lead"))
    assert result["leadCaptured"] and not result["retryable"]
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: working_model)
    assert body(send(client, message, key="retry-lead")) == result
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Lead)) == 1
        assert db.scalar(select(func.count()).select_from(ConversationMessage)) == 2


@pytest.mark.parametrize("limit", ["repeated_action", "tool_step_limit"])
def test_model_tool_loop_is_bounded(runtime, limit):
    client, _ = runtime
    steps = agent_policy().max_tool_steps
    plans = (
        ['{"action":"catalog"}'] * 2
        if limit == "repeated_action"
        else [
            json.dumps({"action": "course_detail", "course": f"未知课程 {index}"})
            for index in range(steps)
        ]
    )
    model = FakeLLMAdapter([*plans, '{"answer":"您想了解哪门课程？"}'])
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)

    result = body(send(client, "请帮我查课程", key="bounded"))

    *decisions, reply = [json.loads(call["prompt"]) for call in model.calls]
    assert len(decisions) == len(plans)
    assert reply["final_action"] == "respond"
    assert reply["observations"][-1]["status"] == limit
    assert result["answer"]
    assert not result["leadCaptured"]


@pytest.mark.parametrize(
    "plan, answer",
    [
        ('{"action":"respond"}', '{"answer":"请拨打 13800008230 咨询。"}'),
        ('{"action":"respond"}', '{"answer":"顾问的号码是 123456789。"}'),
        ('{"action":"respond"}', '{"answer":"已记录人工咨询意向，仅作演示。"}'),
        # 单独拒绝已由系统直接答复，另需澄清时仍要拦截模型的越权邀约。
        (
            '{"action":"clarify","declined_contact":true}',
            '{"answer":"请留下联系方式。","invited_contact":true}',
        ),
    ],
)
def test_invalid_model_reply_is_never_streamed_or_saved(runtime, plan, answer):
    client, engine = runtime
    model = FakeLLMAdapter([plan, answer])
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)

    response = send(client, "继续咨询", key="invalid-reply", sse=True)
    events = stream_events(response)
    assert [event for event, _ in events] == ["meta", "error"]
    assert events[-1][1]["code"] == 50001
    assert events[-1][1]["traceId"] == response.headers["x-trace-id"]
    assert json.loads(answer)["answer"] not in response.text
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(ConversationMessage)) == 0


def test_empty_catalog_and_missing_cache_give_different_answers(runtime, monkeypatch):
    client, _ = runtime
    settings = Settings(
        environment="dev",
        database_url="sqlite://",
        course_api_base_url="http://courses.test",
        mbz_public_catalog_cache_minutes=0,
    )
    client.app.dependency_overrides[settings_dep] = lambda: settings
    responses = iter(
        [httpx.Response(200, json={"code": 0, "data": {"courses": []}}), httpx.Response(503)]
    )

    def respond(request):
        assert request.url.path == "/getFrontCourseList"
        return next(responses)

    monkeypatch.setattr(
        CourseCatalog,
        "_client",
        lambda self: HttpClient(
            settings.course_api_base_url, transport=httpx.MockTransport(respond), retries=0
        ),
    )
    empty = body(send(client, "查课 JavaSE", key="empty"))
    assert empty["courses"] == [] and "暂时没有找到匹配的课程" in empty["answer"]
    assert "课程信息稍后同步" not in empty["answer"]
    outage = stream_events(send(client, "查课 Python", key="outage", sse=True))[-1][1]["data"]
    assert outage["courses"] == [] and outage["handoffAvailable"]
    assert "课程信息稍后同步" in outage["answer"] and "暂时无法核实" in outage["answer"]
    assert "暂时没有找到" not in outage["answer"]


def test_long_course_id_is_not_a_row_number_or_a_lead(runtime):
    client, _ = runtime
    body(send(client, "你好"))
    result = body(send(client, JAVA_SE, key="direct"))
    assert not result["leadCaptured"] and result["courses"][0]["courseId"] == JAVA_SE
    assert result["job"] is result["direction"] is None
    assert result["courses"][0]["description"] in result["answer"]
    assert "手机号或微信号" not in result["answer"]
    result = body(send(client, "查课 Python", key="no-demo"))
    assert result["courses"] == [] and "暂时没有找到匹配的课程" in result["answer"]


@pytest.mark.parametrize("via_menu", [False, True])
def test_empty_category_uses_separate_lead_interest_and_menu(
    empty_category_window, db_engine, via_menu
):
    client, direction, jobs, empty = empty_category_window
    assert empty["canLeaveContact"] and empty["handoffAvailable"]
    assert empty["continueTableId"] == jobs["tableId"]
    with Session(db_engine) as db:
        state = db.get(SalesWindow, "a-window").focus
        assert state["jobId"] is state["job"] is None
        assert state["emptyInterest"]["jobId"] == direction.jobs[2].id
    if via_menu:
        # 模型误把历史空岗位补回本轮时，泛问仍要看到同一方向的二级分类。
        original = client.app.dependency_overrides[lazy_llm_dep]
        model = FakeLLMAdapter(['{"action":"catalog","job":"大模型公共知识"}'])
        client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)
        menu = body(send(client, "还有哪些课程？"))["table"]
        assert menu["rows"] == jobs["rows"]
        client.app.dependency_overrides[lazy_llm_dep] = original
    message = "我的手机号是13800008123，备注：请周六下午联系我"
    saved = body(send(client, message, key="leave"))
    assert saved["leadCaptured"] and not saved["canLeaveContact"]
    assert stream_events(send(client, message, key="leave", sse=True))[-1][1]["data"] == saved
    with Session(db_engine) as db:
        lead = db.scalars(select(Lead)).one()
        touch = db.scalars(select(LeadTouch)).one()
        assert lead.direction == touch.direction == direction.name
        assert lead.job == touch.job == direction.jobs[2].name
        assert touch.job_id == direction.jobs[2].id and touch.course_id is None
        assert lead.remark == touch.remark == "请周六下午联系我"
        assert db.get(SalesWindow, "a-window").focus["jobId"] is None
    # 留资后仍能用原编号换选，不能重新触发邀请。
    other = body(send(client, "2"))
    assert other["job"] == direction.jobs[1].name and not other["canLeaveContact"]


@pytest.mark.parametrize("method", ["click", "number", "name", "other_direction", "direct"])
def test_new_selection_supersedes_empty_interest(empty_category_window, db_engine, method):
    client, direction, jobs, _ = empty_category_window
    chosen = direction.jobs[1]
    if method == "click":
        body(_click(client, jobs, chosen.name))
    elif method == "other_direction":
        body(send(client, "后端开发"))
    elif method == "direct":
        body(send(client, chosen.courseIds[0]))
    else:
        body(send(client, "2" if method == "number" else chosen.name))
    assert body(send(client, "微信号 demo_112"))["leadCaptured"]
    with Session(db_engine) as db:
        touch = db.scalars(select(LeadTouch)).one()
        assert db.get(SalesWindow, "a-window").focus["emptyInterest"] is None
        if method == "other_direction":
            assert touch.direction == "后端开发" and touch.job_id is None
        elif method == "direct":
            assert touch.course_id == chosen.courseIds[0] and touch.job_id is None
        else:
            assert touch.direction == direction.name and touch.job_id == chosen.id


def test_empty_category_decline_and_explicit_repeat(empty_category_window):
    client, _, jobs, _ = empty_category_window
    repeated = body(send(client, "大模型公共知识"))
    assert "暂时还没有课上架" in repeated["answer"] and not repeated["canLeaveContact"]
    assert body(send(client, "暂时不留"))["continueTableId"] == jobs["tableId"]
    selected = body(send(client, "2"))
    assert selected["courses"] and not selected["canLeaveContact"]
    assert "手机号" not in selected["answer"]


@pytest.mark.parametrize("setting", ["", "   ", "invalid", "400-000-1234"])
def test_support_uses_policy_phone_instead_of_legacy_configuration(runtime, monkeypatch, setting):
    client, _ = runtime
    monkeypatch.setenv("SALES_SUPPORT_PHONE", setting)
    agent_policy.cache_clear()
    assert body(send(client, "你好"))["table"]["kind"] == "direction"
    support = body(send(client, "转人工"))
    assert support["handoffRecorded"] and not support["leadCaptured"]
    assert not support["canLeaveContact"] and support["answer"] == ADVISOR_REPLY
    assert "拨打" not in support["answer"] and "已接通" not in support["answer"]


def _model_outage(client):
    def fail(*args, **kwargs):
        raise TimeoutError()

    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(
        lambda: FakeLLMAdapter(responder=fail)
    )


def test_initial_model_timeout_still_allows_catalog_faq_and_explicit_lead(runtime):
    client, engine = runtime
    _model_outage(client)
    assert body(send(client, "想学编程"))["table"]["kind"] == "direction"
    assert body(send(client, "1"))["table"]["kind"] == "job"
    assert body(send(client, "3"))["canLeaveContact"]
    reply = body(send(client, "可以自学吗？"))
    assert "录播" in reply["answer"] and reply["faqSources"]
    assert body(send(client, "有什么课程？"))["table"]["kind"] == "job"
    text = "我的手机号是13800008123，请周六联系我"
    result = body(send(client, text, key="explicit"))
    assert result["leadCaptured"] and not result["retryable"]
    assert stream_events(send(client, text, key="explicit", sse=True))[-1][1]["data"] == result
    with Session(engine) as db:
        touch = db.scalars(select(LeadTouch)).one()
        assert touch.job == "大模型公共知识" and touch.remark == "请周六联系我"


@pytest.mark.parametrize(
    "text", ["请登记朋友的手机号13800008123", "不想留手机号13800008123", "13800008123"]
)
def test_outage_does_not_assume_lead_consent(runtime, text):
    client, engine = runtime
    _model_outage(client)
    reply = body(send(client, text))
    assert not reply["leadCaptured"] and "13800008123" not in reply["answer"]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Lead)) == 0


def test_explicit_policy_query_uses_faq_despite_incorrect_plan(runtime):
    client, _ = runtime
    model = FakeLLMAdapter(['{"action":"respond"}', '{"answer":"您可以根据自己的时间自学。"}'])
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)
    result = body(send(client, "可以自学吗？"))
    assert any("可以自学" in item for item in result["faqSources"])
    assert "录播" in json.loads(model.calls[0]["prompt"])["faq_context"][0]["answer"]
    assert json.loads(model.calls[1]["prompt"])["observations"][0]["tool"] == "faq"


def test_faq_unavailable_retries_only_once_and_is_recoverable(runtime, monkeypatch):
    from contexts.sales_assistant.infrastructure import faq

    calls = []
    load = faq.load_faq

    def fail():
        calls.append(1)
        raise OSError()

    client, _ = runtime
    monkeypatch.setattr(faq, "load_faq", fail)
    result = body(send(client, "包就业吗？", key="ask"))
    assert result["retryable"] and result["handoffAvailable"] and not result["faqSources"]
    assert len(calls) == 2 and "核实" in result["answer"]
    monkeypatch.setattr(faq, "load_faq", load)
    assert body(send(client, "包就业吗？", key="ask")) == result
    assert body(send(client, "包就业吗？", key="retry"))["faqSources"]


@pytest.mark.parametrize("offline", [True, False])
def test_combined_new_job_and_lead_overrides_old_empty_job(
    empty_category_window, db_engine, offline
):
    client, direction, _, _ = empty_category_window
    if offline:
        _model_outage(client)
    job = direction.jobs[1]
    result = body(send(client, f"我想了解{job.name}，我的手机号是13800008123，请联系我"))
    assert result["leadCaptured"] and result["job"] == job.name
    with Session(db_engine) as db:
        touch = db.scalars(select(LeadTouch)).one()
        assert touch.job_id == job.id and touch.job == job.name


def test_reselecting_same_parent_does_not_lose_empty_interest(empty_category_window, db_engine):
    client, direction, jobs, _ = empty_category_window
    repeated = body(send(client, "人工智能还有哪些课程？"))
    assert repeated["table"]["rows"] == jobs["rows"] and not repeated["job"]
    assert body(send(client, "请登记我的微信号：demo_999"))["leadCaptured"]
    with Session(db_engine) as db:
        assert db.scalars(select(LeadTouch)).one().job_id == direction.jobs[2].id


def test_no_repeated_invitation_after_empty_and_faq_misses(empty_category_window):
    client, _, _, _ = empty_category_window
    for query in ("能退款吗？", "可以开发票吗？"):
        result = body(send(client, query))
        assert result["handoffAvailable"] and not result["canLeaveContact"]
        assert not result["faqSources"] and "手机号" not in result["answer"]


def test_frontend_quick_prompt_shows_clickable_categories_during_model_outage(runtime):
    client, _ = runtime
    _model_outage(client)
    result = body(send(client, "我想学前端开发"))
    assert result["direction"] == "前端开发" and result["table"]["kind"] == "job"
    assert [row["name"] for row in result["table"]["rows"]] == ["JavaScript", "jquery"]
    assert not result["retryable"] and not result["canLeaveContact"]


def test_offline_decline_survives_switch_to_sibling(empty_category_window):
    client, _, jobs, _ = empty_category_window
    _model_outage(client)
    assert "也可以继续咨询" in body(send(client, "暂时不留"))["answer"]
    assert body(send(client, "请问你们都有哪些课程？"))["table"]["rows"] == jobs["rows"]
    result = body(send(client, "2"))
    assert result["courses"] and not result["canLeaveContact"]


@pytest.mark.parametrize(
    ("question", "expected"), [("Java基础怎么报名？", "报名信息"), ("Java基础有录播课吗？", "录播")]
)
def test_faq_fallback_does_not_match_foundation_in_job_label(runtime, question, expected):
    client, _ = runtime
    _model_outage(client)
    result = body(send(client, question))
    assert expected in result["answer"] and "Python" not in result["answer"]


def test_after_duration_tool_model_error_keeps_calculation(runtime):
    client, _ = runtime
    model = FakeLLMAdapter(
        [
            '{"action":"duration","duration_mode":"study_days","daily_minutes":30,"course":"JavaSE 第一部分"}',
            "invalid",
            "invalid",
        ]
    )
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)
    result = body(send(client, "JavaSE 第一部分每天看 30 分钟几天能看完？"))
    assert "4 天" in result["answer"] and "不含额外练习" in result["answer"]


@pytest.mark.parametrize("offline", [True, False])
def test_vague_first_question_clarifies_goals_without_asking_for_contact(runtime, offline):
    client, _ = runtime
    if offline:
        _model_outage(client)
    reply = body(send(client, "我想学编程，但不知道选哪个方向，怎么办？"))
    assert reply["table"]["kind"] == "direction" and reply["intent"] == "direction_guide"
    assert "目标岗位" in reply["answer"] and "做什么" in reply["answer"]
    assert reply["faqSources"] and reply["handoffAvailable"] and not reply["canLeaveContact"]
    assert body(send(client, "3"))["table"]["kind"] == "job"


@pytest.mark.parametrize("offline", [True, False])
def test_faq_naming_a_different_job_changes_lead_interest(
    empty_category_window, db_engine, offline
):
    client, _, _, _ = empty_category_window
    if offline:
        _model_outage(client)
    category = body(send(client, "Java基础怎么报名？"))
    assert category["job"] == "Java基础" and category["direction"] == "后端开发"
    assert category["canLeaveContact"] and "报名信息" in category["answer"]
    assert body(send(client, "请登记我的手机号：13800008123"))["leadCaptured"]
    with Session(db_engine) as db:
        assert db.scalars(select(LeadTouch)).one().job == "Java基础"


def test_handoff_does_not_relay_model_claim_of_real_connection(runtime):
    client, _ = runtime
    model = FakeLLMAdapter(
        ['{"action":"respond"}', '{"answer":"已接通，演示号码为 123456789，会给您回拨。"}']
    )
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: model)
    reply = body(send(client, "请转人工"))
    assert not reply["canLeaveContact"] and reply["answer"] == ADVISOR_REPLY
    assert reply["handoffRecorded"] and not reply["leadCaptured"]


def test_no_title_match_accepts_direct_reply_during_outage(runtime):
    client, engine = runtime
    miss = body(send(client, "查课 暂未上架的课程"))
    assert miss["canLeaveContact"] and miss["handoffAvailable"]
    _model_outage(client)
    assert body(send(client, "13800008123"))["leadCaptured"]
    assert not body(send(client, "13800008124"))["leadCaptured"]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(LeadTouch)) == 1


def test_old_invitation_cannot_authorize_an_unrelated_number_after_switch(empty_category_window):
    client, _, _, _ = empty_category_window
    body(send(client, "后端开发"))
    _model_outage(client)
    assert not body(send(client, "13800008123"))["leadCaptured"]


def submit_contact(client, fields, *, key="form", sse=False):
    return client.post(
        "/api/v1/sales/chat",
        headers={"Accept": "text/event-stream"} if sse else {},
        json={
            "conversationId": "a-window",
            "userId": "visitor",
            "clientMessageId": key,
            "message": "提交联系方式",
            "leadForm": fields,
        },
    )


@pytest.mark.parametrize("choose", ["number", "name", "click"])
def test_course_intent_then_form_uses_selected_id_and_never_sends_personal_fields_to_model(
    empty_category_window, db_engine, choose
):
    client, direction, _, _ = empty_category_window
    listing = body(send(client, "2"))
    row = listing["table"]["rows"][1]
    assert "选择这门课" in listing["answer"] and "17700000000" not in listing["answer"]
    if choose == "click":
        result = body(
            send(
                client,
                f"我对《{row['name']}》感兴趣",
                selection={"tableId": listing["table"]["tableId"], "itemId": row["itemId"]},
            )
        )
    else:
        result = body(send(client, "2" if choose == "number" else row["name"]))
    assert result["courses"][0]["courseId"] == row["itemId"]
    assert result["canLeaveContact"] and "填写联系方式" in result["answer"]
    assert not result["leadCaptured"] and "例如" not in result["answer"]
    model = client.app.dependency_overrides[lazy_llm_dep]().get()
    model.calls.clear()
    fields = {
        "name": "林小雨",
        "phone": "13800008123",
        "wechat": "ABC_999",
        "remark": "请周六上午联系我",
    }
    with Session(db_engine) as db:
        assert not db.scalars(select(LeadTouch)).all()
    posted = submit_contact(client, fields, sse=True)
    data = stream_events(posted)[-1][1]["data"]
    assert data == body(submit_contact(client, fields))
    assert data["leadCaptured"] and not data["canLeaveContact"]
    assert not model.calls
    assert submit_contact(client, {**fields, "remark": "换成周日"}).status_code == 409
    with Session(db_engine) as db:
        lead, touch = db.scalars(select(Lead)).one(), db.scalars(select(LeadTouch)).one()
        assert (lead.name, lead.phone, lead.wechat) == ("林小雨", "13800008123", "abc_999")
        assert lead.remark == touch.remark == "请周六上午联系我"
        assert touch.job_id == direction.jobs[1].id and touch.course_id == row["itemId"]
        history = db.scalars(select(ConversationMessage)).all()
        assert sum(m.message == "我刚刚提交了联系方式！" for m in history) == 1
        saved = "".join(m.message + str(m.meta) for m in history)
        assert all(value not in saved + posted.text for value in fields.values())
    body(send(client, "你好"))
    assert all(value not in str(model.calls) for value in fields.values())


@pytest.mark.parametrize("choose", [False, True])
def test_single_course_category_still_requires_active_selection_before_attaching_to_form(
    runtime, choose
):
    client, db_engine = runtime
    result = body(send(client, "Java基础"))
    assert result["table"]["kind"] == "course"
    assert [r["itemId"] for r in result["table"]["rows"]] == [JAVA_SE]
    if choose:
        picked = body(_click(client, result["table"], "JavaSE 第一部分"))
        assert picked["canLeaveContact"] and "填写联系方式" in picked["answer"]
    _model_outage(client)
    assert body(submit_contact(client, {"name": "林小雨", "wechat": "Hello_001"}))["leadCaptured"]
    with Session(db_engine) as db:
        touch = db.scalars(select(LeadTouch)).one()
        assert touch.course_id == (JAVA_SE if choose else None)
        assert touch.job == "Java基础"


def test_empty_category_form_leaves_original_menu_selectable(empty_category_window, db_engine):
    client, direction, jobs, _ = empty_category_window
    result = body(submit_contact(client, {"name": "林小雨", "phone": "13800008123"}))
    assert result["continueTableId"] == jobs["tableId"]
    assert body(send(client, "2"))["job"] == direction.jobs[1].name
    with Session(db_engine) as db:
        touch = db.scalars(select(LeadTouch)).one()
        assert touch.job_id == direction.jobs[2].id and not touch.course_id


def test_explicit_request_for_form_does_not_register_before_submit(runtime):
    client, engine = runtime
    _model_outage(client)
    result = body(send(client, "我想留资"))
    assert result["canLeaveContact"] and not result["leadCaptured"]
    assert "填写联系方式" in result["answer"] and "例如" not in result["answer"]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(LeadTouch)) == 0
