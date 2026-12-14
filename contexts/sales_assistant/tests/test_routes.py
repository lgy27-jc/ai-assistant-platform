"""SQLite 演示路由与本地联调扩展。正式接口字段由组长确认。"""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.main import create_app
from contexts.sales_assistant.application.agent import agent_policy
from contexts.sales_assistant.domain.rules import redact_contacts
from contexts.sales_assistant.infrastructure.catalog import CourseCatalog
from contexts.sales_assistant.infrastructure.demo_tables import DemoBase, LeadTouch, SalesRep
from contexts.sales_assistant.tests.model_stub import planning_model
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.db.models import ConversationMessage, Course, Lead
from shared.infrastructure.db.session import reset_engine
from shared.infrastructure.dependencies import (
    db_dep,
    llm_dep,
    reset_llm_cache,
    reset_memory,
    settings_dep,
)
from shared.infrastructure.http import HttpClient
from shared.infrastructure.llm.fake import FakeLLMAdapter
from shared.infrastructure.testing import build_test_engine


@pytest.fixture
def runtime(monkeypatch):
    monkeypatch.setenv("SALES_FAQ_MODE", "markdown")
    monkeypatch.setenv("DOMAIN_AUTO_MOUNT", "true")
    get_settings.cache_clear()
    engine = build_test_engine("sqlite://")
    DemoBase.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                Course(
                    courseId="c_python",
                    title="Python 基础",
                    durationMinutes=120,
                    description="从环境安装到面向对象。",
                ),
                Course(courseId="c_frontend", title="前端工程化", description="页面与交互。"),
                SalesRep(rep_id="a", name="销售 A", position=1),
                SalesRep(rep_id="b", name="销售 B", position=2),
            ]
        )
        db.commit()

    def override_db():
        with Session(engine) as db:
            yield db

    application = create_app()
    application.dependency_overrides[settings_dep] = lambda: Settings(
        environment="dev", database_url="sqlite://", course_api_base_url=""
    )
    application.dependency_overrides[db_dep] = override_db
    model = planning_model()
    application.dependency_overrides[llm_dep] = lambda: model
    # 直接使用 TestClient，避免启动钩子接触开发库。每次请求使用上面的测试会话。
    client = TestClient(application, raise_server_exceptions=False)
    try:
        yield client, engine
    finally:
        client.close()
        engine.dispose()
        reset_memory()
        get_settings.cache_clear()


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
        application.dependency_overrides[llm_dep] = planning_model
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
@pytest.mark.parametrize("sse", (False, True))
def test_demo_disabled_before_using_database_or_model(runtime, environment, url, sse):
    client, _ = runtime
    calls = []

    def unavailable():
        calls.append("dependency requested")
        pytest.fail("禁用的接口不应请求数据库或模型")

    client.app.dependency_overrides[settings_dep] = lambda: Settings(
        environment=environment, database_url=url
    )
    client.app.dependency_overrides[db_dep] = unavailable
    client.app.dependency_overrides[llm_dep] = unavailable

    response = send(client, "你好", sse=sse)

    assert response.status_code == 404 and response.json()["code"] == 40400
    assert response.json()["traceId"] == response.headers["x-trace-id"]
    assert calls == []


def test_swagger_provides_a_runnable_greeting_example(runtime):
    client, _ = runtime
    route = "/api/v1/sales/chat"
    operation = client.get("/openapi.json").json()["paths"][route]["post"]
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
    model = client.app.dependency_overrides[llm_dep]()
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


@pytest.mark.usefixtures("synthetic_course_tree")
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
    row = jobs["table"]["rows"][1]
    choice = {"tableId": jobs["table"]["tableId"], "itemId": row["itemId"]}
    response = send(client, row["name"], key="choose", selection=choice, sse=True)
    events = stream_events(response)
    assert events[0] == ("meta", {"traceId": response.headers["x-trace-id"]})
    assert events[-1][0] == "done"
    same = body(send(client, row["name"], key="choose", selection=choice))
    assert events[-1][1]["data"] == same
    assert "".join(data["text"] for event, data in events if event == "delta") == same["answer"]
    assert same["courses"][0]["courseId"] == "c_python" and "手机号" in same["answer"]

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


@pytest.mark.usefixtures("synthetic_course_tree")
def test_faq_followup_invite_decline_handoff_and_new_window(runtime):
    client, _ = runtime
    demo = body(send(client, "可以试听吗？"))
    assert "3 天" in demo["answer"] and demo["faqSources"]
    assert "123456789" in demo["answer"] and not demo["handoffRecorded"]
    followup = body(send(client, "你刚才说几天？怎么申请？"))
    assert "3 天" in followup["answer"] and "顾问" in followup["answer"]
    same_number_in_fresh_window = body(send(client, "5", window="new-window"))
    assert "还没有可以选的项目" in same_number_in_fresh_window["answer"]
    body(send(client, "后端开发"))
    first = body(send(client, "Python 后端工程师"))
    assert "留下您的手机号或微信哦" in first["answer"]
    outside = body(send(client, "帮我写一封请假信"))
    assert outside["job"] == "Python 后端工程师" and "课程和报名" in outside["answer"]
    body(send(client, "暂时不留"))
    same_job = body(send(client, "Python 后端工程师"))
    assert "留下您的手机号或微信哦" not in same_job["answer"]
    unknown = body(send(client, "全额退款政策是什么？"))
    assert unknown["handoffAvailable"] and not unknown["faqSources"]
    assert "暂时没查到" in unknown["answer"]
    request = body(send(client, "转人工"))
    assert request["handoffRecorded"] and "123456789" in request["answer"]


@pytest.mark.parametrize(
    "message", ["人工电话是多少？", "怎么联系人工顾问？", "可以转人工吗？", "人工客服怎么联系？"]
)
def test_phone_queries_return_human_support_without_recording_a_lead(runtime, message):
    client, _ = runtime
    result = body(send(client, message))
    assert result["handoffRecorded"] and not result["leadCaptured"]
    assert "拨打 123456789 联系人工顾问" in result["answer"]


def test_contact_and_handoff_in_one_message_return_registration_and_phone(runtime):
    client, _ = runtime
    message = "我要转人工，我的手机号是13800008012"
    response = send(client, message, key="combined", sse=True)
    result = stream_events(response)[-1][1]["data"]
    assert result == body(send(client, message, key="combined"))
    assert result["leadCaptured"] and result["handoffRecorded"]
    assert result["answer"] == "已经帮您登记好啦！您可以拨打 123456789 联系人工顾问。"
    assert "13800008012" not in response.text


def test_explicit_handoff_is_saved_even_when_model_skips_the_tool(runtime):
    client, engine = runtime
    model = FakeLLMAdapter(['{"action":"respond"}', '{"answer":"小聪可以帮您。"}'])
    client.app.dependency_overrides[llm_dep] = lambda: model

    result = body(send(client, "请转人工", key="human"))

    assert result["handoffRecorded"] and not result["leadCaptured"]
    assert "拨打 123456789 联系人工顾问" in result["answer"]
    with Session(engine) as db:
        saved = db.scalar(
            select(ConversationMessage).where(ConversationMessage.role == "assistant")
        )
        assert saved.meta["handoffRecorded"] is True


@pytest.mark.parametrize("failed_path", ("/getAllSubject", "/getFrontCourseList"))
def test_course_fallback_is_consistent_in_json_and_sse(
    runtime, monkeypatch, failed_path, synthetic_course_tree
):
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
        assert request.url.path == "/getAllSubject"
        tree = synthetic_course_tree.model_dump(mode="json")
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
    listing = body(send(client, "Python 后端工程师", key="list"))
    response = send(client, "Python 基础有多少分钟？", key="duration", sse=True)
    events = stream_events(response)
    duration = events[-1][1]["data"]

    assert listing["courses"][0]["courseId"] == duration["courses"][0]["courseId"] == "c_python"
    assert "课程信息稍后同步" in listing["answer"] and "课程信息稍后同步" in duration["answer"]
    assert "120 分钟" in duration["answer"]
    assert "".join(data["text"] for event, data in events if event == "delta") == duration["answer"]
    assert duration == body(send(client, "Python 基础有多少分钟？", key="duration"))
    assert failed_path in paths
    if failed_path == "/getAllSubject":
        assert "/getFrontCourseList" not in paths


@pytest.mark.usefixtures("real_course_catalog")
@pytest.mark.parametrize("sse", [False, True])
def test_unknown_job_from_real_catalog_returns_no_courses(runtime, sse):
    client, _ = runtime
    # The stub deliberately asks for an unknown job. The real snapshot supplies the lookup.
    model = FakeLLMAdapter([
        '{"action":"catalog","job":"未知岗位"}',
        '{"action":"respond"}',
        '{"answer":"稍等。"}',
    ])
    client.app.dependency_overrides[llm_dep] = lambda: model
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
    course = body(send(client, "Python 基础有多少分钟？", key="duration"))
    assert course["courses"][0]["courseId"] == "c_python"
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
    assert "不包就业" in result["answer"] and not result["faqSources"]
    assert "模拟面试" not in result["answer"]
    followed = body(send(client, "有简历修改和模拟面试吗？"))
    assert followed["faqSources"]
    assert "简历修改" in followed["answer"] and "模拟面试" in followed["answer"]


def test_model_uses_only_previous_turn_and_new_window_starts_empty(runtime):
    client, engine = runtime
    model = client.app.dependency_overrides[llm_dep]()
    body(send(client, "你好", key="one"))
    previous = body(send(client, "可以试听吗？", key="two"))
    body(send(client, "刚才说几天？怎么申请？", key="three"))
    prompt = json.loads(model.calls[-1]["prompt"])
    assert prompt["history"] == [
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
    model = client.app.dependency_overrides[llm_dep]()
    first = body(send(client, "你好", key="fixed"))
    calls = len(model.calls)
    assert body(send(client, "你好", key="fixed")) == first
    assert send(client, "你好", user="intruder", key="fixed").status_code == 403
    assert send(client, "另一条消息", key="fixed").status_code == 409
    assert len(model.calls) == calls


def test_only_verified_selection_ids_are_sent_to_model(runtime):
    client, _ = runtime
    model = client.app.dependency_overrides[llm_dep]()
    table = body(send(client, "你好"))["table"]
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
    body(send(client, "选择项目", selection=known))
    assert json.loads(model.calls[0]["prompt"])["selected_option"] == {"valid": True, **known}


def test_only_model_decision_can_trigger_lead_registration(runtime):
    client, engine = runtime
    model = FakeLLMAdapter(['{"action":"clarify"}', '{"answer":"您希望小聪帮您登记这条信息吗？"}'])
    client.app.dependency_overrides[llm_dep] = lambda: model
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
    client.app.dependency_overrides[llm_dep] = lambda: model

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

    def fail(self, turn):
        raise RuntimeError("internal-diagnostic-do-not-display")

    monkeypatch.setattr(SalesService, "chat", fail)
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


def test_model_failure_during_lead_wording_does_not_commit(runtime):
    client, engine = runtime
    working_model = client.app.dependency_overrides[llm_dep]()
    broken_model = FakeLLMAdapter(
        [
            '{"action":"capture_lead"}',
            '{"action":"respond"}',
            "invalid answer",
            "invalid retry",
        ]
    )
    client.app.dependency_overrides[llm_dep] = lambda: broken_model
    message = "13800008023"
    failed = send(client, message, key="retry-lead")
    assert failed.status_code == 503 and failed.json()["code"] == 50001
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Lead)) == 0
        assert db.scalar(select(func.count()).select_from(ConversationMessage)) == 0
    client.app.dependency_overrides[llm_dep] = lambda: working_model
    assert body(send(client, message, key="retry-lead"))["leadCaptured"]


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
    client.app.dependency_overrides[llm_dep] = lambda: model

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
        (
            '{"action":"respond","declined_contact":true}',
            '{"answer":"请留下联系方式。","invited_contact":true}',
        ),
    ],
)
def test_invalid_model_reply_is_never_streamed_or_saved(runtime, plan, answer):
    client, engine = runtime
    model = FakeLLMAdapter([plan, answer])
    client.app.dependency_overrides[llm_dep] = lambda: model

    response = send(client, "继续咨询", key="invalid-reply", sse=True)
    events = stream_events(response)
    assert [event for event, _ in events] == ["meta", "error"]
    assert events[-1][1]["code"] == 50001
    assert events[-1][1]["traceId"] == response.headers["x-trace-id"]
    assert json.loads(answer)["answer"] not in response.text
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(ConversationMessage)) == 0
