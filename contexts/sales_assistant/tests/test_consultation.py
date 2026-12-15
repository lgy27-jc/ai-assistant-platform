"""指南要求先验证的五行选择与留资重发场景。"""

import json
from copy import deepcopy

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from contexts.sales_assistant.application.service import SalesService
from contexts.sales_assistant.domain.models import (
    CatalogCourses,
    ChatTurn,
    CourseInfo,
    CourseTree,
    Direction,
    Job,
    Selection,
)
from contexts.sales_assistant.domain.rules import mentioned_job
from contexts.sales_assistant.infrastructure.demo_tables import (
    DemoBase,
    LeadTouch,
    SalesRep,
    SalesWindow,
)
from contexts.sales_assistant.infrastructure.repositories import SalesRepository
from contexts.sales_assistant.tests.model_stub import planning_model
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models import ConversationMessage, Lead
from shared.infrastructure.llm.fake import FakeLLMAdapter


class FiveCourseCatalog:
    items = tuple(CourseInfo(courseId=f"c_{i}", title=f"实战课程 {i}") for i in range(1, 6))
    tree = CourseTree(
        directions=(
            Direction(
                id="backend",
                name="后端开发",
                jobs=(
                    Job(
                        id="be_python",
                        name="Python 后端工程师",
                        courseIds=tuple(c.courseId for c in items),
                    ),
                ),
            ),
        ),
    )

    def known_tree(self):
        return self.tree

    def load_tree(self):
        return self.tree, False

    def courses(self, direction, job, *, use_local=False):
        return CatalogCourses(items=self.items)

    def lookup(self, query, *, by_id=False):
        return CatalogCourses(
            items=tuple(
                c
                for c in self.items
                if query == c.courseId or not by_id and (not query or query in c.title)
            )
        )


class EmptyFaq:
    def search(self, query):
        return ()


@pytest.fixture
def demo_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'sales.db'}", hide_parameters=True)
    Base.metadata.create_all(engine)
    DemoBase.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                SalesRep(rep_id="a", name="销售 A", position=1),
                SalesRep(rep_id="b", name="销售 B", position=2),
            ]
        )
        db.commit()
        yield db
    engine.dispose()


def service(db):
    return SalesService(
        SalesRepository(db),
        FiveCourseCatalog(),
        EmptyFaq(),
        planning_model(),
    )


def test_category_matching_requires_unambiguous_names_and_respects_word_boundaries():
    first = Direction(id="a", name="基础", jobs=(Job(id="j1", name="Go"),))
    second = Direction(id="b", name="进阶", jobs=(Job(id="j2", name="Go"),))
    tree = CourseTree(directions=(first, second))
    assert mentioned_job(tree, "有哪些 Go 课程？") is None
    assert mentioned_job(tree, "进阶方向有 Google 相关课程吗？") is None
    assert mentioned_job(tree, "进阶方向有哪些 GO 课程？") == (second, second.jobs[0])


def turn(message, *, window="w1", key=None, selection=None):
    return ChatTurn(
        conversationId=window,
        userId="visitor",
        message=message,
        clientMessageId=key,
        selection=selection,
    )


def test_browsing_rechecks_previous_job_and_direction(demo_db):
    app = service(demo_db)
    app.chat(turn("Python 后端工程师"))
    updated = Direction(id="backend", name="后端开发", jobs=(Job(id="new", name="新分类"),))
    app.catalog.tree = CourseTree(directions=(updated,))
    jobs = app.chat(turn("有什么课程？"))
    assert jobs.direction == "后端开发" and jobs.job is None and jobs.courses == ()
    assert jobs.table.kind == "job" and [row.name for row in jobs.table.rows] == ["新分类"]
    app.catalog.tree = CourseTree(directions=(Direction(id="other", name="新方向"),))
    fresh = app.chat(turn("有哪些课？"))
    assert fresh.direction is fresh.job is None
    assert fresh.table.kind == "direction" and fresh.table.rows[0].name == "新方向"


def test_model_list_request_for_current_direction_does_not_reset_it(demo_db):
    app = service(demo_db)
    app.chat(turn("后端开发"))
    app.agent.llm = FakeLLMAdapter(['{"action":"list_courses"}', '{"action":"respond"}'])
    reply = app.chat(turn("这个方向的所有课程都能给我看看吗？"))
    assert reply.direction == "后端开发" and reply.job is None
    assert reply.courses == () and reply.table.kind == "job"


def test_empty_direction_keeps_original_direction_numbers(demo_db):
    app = service(demo_db)
    (available,) = app.catalog.tree.directions
    empty = Direction(id="new", name="新方向")
    app.catalog.tree = CourseTree(directions=(empty, available))
    menu = app.chat(turn("你好")).table
    result = app.chat(turn("1"))
    assert empty.name in result.answer and "手机号" not in result.answer
    assert app.repository.load("w1", "visitor").focus.lastTableId == menu.tableId
    app.catalog.tree = CourseTree(directions=(available, empty))
    alternative = app.chat(turn("2"))
    assert alternative.direction == available.name and alternative.table.kind == "job"


def test_removed_job_does_not_fall_through_to_replacement_at_same_number(demo_db):
    app = service(demo_db)
    parent = app.catalog.tree.directions[0]
    app.chat(turn(parent.name))
    replacement = Job(id="replacement", name="新分类")
    updated = parent.model_copy(update={"jobs": (replacement,)})
    app.catalog.tree = CourseTree(directions=(updated,))
    expired = app.chat(turn("1"))
    assert not expired.courses and expired.job is None and "重新选择" in expired.answer
    refreshed = app.chat(turn(parent.name))
    assert refreshed.table.rows[0].itemId == replacement.id


@pytest.mark.parametrize("legacy", [False, True])
def test_switch_uses_displayed_job_ids_even_when_catalog_changes(demo_db, legacy):
    class ChangingCatalog(FiveCourseCatalog):
        def courses(self, direction, job, *, use_local=False):
            return self.lookup(job.courseIds[0], by_id=True) if job.courseIds else CatalogCourses()

    app = service(demo_db)
    app.catalog = ChangingCatalog()
    empty = Job(id="j-empty", name="摄影")
    available = Job(id="j-full", name="动画", courseIds=("c_4",))
    parent = Direction(id="art", name="设计", jobs=(empty, available))
    app.catalog.tree = CourseTree(directions=(parent,))
    app.chat(turn("你好"))
    menu = app.chat(turn("设计")).table
    assert menu.rows[1].itemId == available.id
    assert not app.chat(turn("1")).courses
    if legacy:
        # 旧版在没有课程时仍写入 jobId，并丢弃最后展示的选项表引用。
        window = demo_db.get(SalesWindow, "w1")
        window.focus = {**window.focus, "jobId": empty.id, "job": empty.name, "lastTableId": None}
        demo_db.commit()
    renamed = available.model_copy(update={"name": "数字动画"})
    updated = parent.model_copy(update={"jobs": (renamed, empty)})
    app.catalog.tree = CourseTree(directions=(updated,))
    chosen = app.chat(turn("2"))
    assert chosen.job == renamed.name and chosen.courses[0].courseId == "c_4"
    assert app.chat(turn("设计")).table.rows[0].name == renamed.name


def test_history_is_bounded_redacted_and_shared_by_planner_and_responder(demo_db, monkeypatch):
    from contexts.sales_assistant.infrastructure import repositories
    from contexts.sales_assistant.infrastructure.faq import MarkdownFaq

    # 模拟多次提交落在同一数据库时间精度内，问答仍须按轮次配对。
    now = repositories.utcnow()
    monkeypatch.setattr(repositories, "utcnow", lambda: now)
    app = service(demo_db)
    app.faq = MarkdownFaq()
    app.agent.policy = app.agent.policy.model_copy(update={"history_turns": 2})
    app.chat(turn("你好"))
    app.chat(turn("我的手机号是13800008123"))
    app.chat(turn("申请试听"))
    app.agent.llm.calls.clear()
    app.chat(turn("怎么申请"))
    prompts = [json.loads(call["prompt"]) for call in app.agent.llm.calls]
    assert {p["phase"] for p in prompts} == {"decision", "answer"}
    history = prompts[0]["history"]
    assert all(p["history"] == history for p in prompts)
    assert [item["role"] for item in history] == ["user", "assistant"] * 2
    assert [item["text"] for item in history[::2]] == ["我的手机号是[手机号已隐藏]", "申请试听"]
    assert "13800008123" not in json.dumps(prompts)


@pytest.mark.parametrize("method", ("number", "name", "click"))
def test_fifth_course_selection_uses_displayed_snapshot(demo_db, method):
    app = service(demo_db)
    opened = app.chat(turn("Python 后端工程师", key="show"))
    table = opened.table
    assert table and len(table.rows) == 5
    fifth = table.rows[4]
    selection = Selection(tableId=table.tableId, itemId=fifth.itemId) if method == "click" else None
    message = "5" if method == "number" else fifth.name
    reopened = service(demo_db).chat(turn(message, key="choose", selection=selection))
    assert [course.courseId for course in reopened.courses] == ["c_5"]


@pytest.mark.parametrize(
    "no_match",
    ('{"action":"course_detail","course":"未知课程"}', '{"action":"catalog","job":"未知岗位"}'),
)
@pytest.mark.parametrize("declined", (False, True))
def test_unmatched_lookup_replaces_previous_course_results(demo_db, no_match, declined):
    model = FakeLLMAdapter(
        [
            '{"action":"catalog","job":"be_python"}',
            no_match,
            '{"action":"respond","declined_contact":true}' if declined else '{"action":"respond"}',
            '{"answer":"这是之前查到的课程。"}',
        ]
    )
    app = SalesService(SalesRepository(demo_db), FiveCourseCatalog(), EmptyFaq(), model)
    result = app.chat(turn("查询未知课程"))

    assert result.courses == () and result.table is None
    assert "暂时没有找到匹配的课程" in result.answer
    assert ("填写联系方式" in result.answer) is not declined
    assert ("手机号或微信号" in result.answer) is not declined
    assert "17700000000" not in result.answer
    assert SalesRepository(demo_db).load("w1", "visitor").focus.lastTableId is None


@pytest.mark.parametrize("method", ["click", "number", "name"])
def test_single_course_includes_intro_and_its_own_invitation(demo_db, method):
    app = service(demo_db)
    course = CourseInfo(
        courseId="c_5",
        title="第八模块：国产大模型算力架构设计",
        durationMinutes=543,
        description="比较 GPU 和 NPU，学习模型的训练与推理部署。",
    )
    app.catalog.items = (*app.catalog.items[:4], course)
    listing = app.chat(turn("Python 后端工程师"))
    assert "「Python 后端工程师」有 5 门课程" in listing.answer
    assert course.title not in listing.answer and course.description not in listing.answer
    assert listing.courses[-1] == course
    assert listing.table.rows[-1].name == course.title
    assert all(row.description is None for row in listing.table.rows)
    assert "填写联系方式" in listing.answer and "17700000000" not in listing.answer

    selection = Selection(tableId=listing.table.tableId, itemId=course.courseId)
    app.agent.llm.calls.clear()
    selected = app.chat(
        turn(
            "5" if method == "number" else course.title,
            selection=selection if method == "click" else None,
        )
    )
    assert app.agent.llm.calls == []
    assert selected.table is None and selected.courses == (course,)
    assert selected.answer.startswith(f"好呀，我们来看看《{course.title}》。")
    assert selected.answer.count(course.title) == 1
    assert "1 门课程" not in selected.answer
    assert "9 小时 3 分钟" not in selected.answer and course.description in selected.answer
    assert selected.courses[0].durationMinutes == 543
    assert selected.answer.count("手机号或微信号") == 1 and not selected.leadCaptured
    assert "17700000000" not in selected.answer  # 邀请使用表单，无示例号码
    reply = app.chat(turn("课程内容"))
    assert reply.courses == (course,) and reply.answer == course.description


def test_single_course_without_duration_and_direct_query(demo_db):
    app = service(demo_db)
    course = CourseInfo(
        courseId="c_2", title="数据建模", description="学习如何设计表结构，使用索引优化查询。"
    )
    app.catalog.items = (course,)
    message = turn("查课 数据建模", key="single")
    selected = app.chat(message)
    assert app.chat(message) == selected
    assert course.title in selected.answer and course.description in selected.answer
    assert "分钟" not in selected.answer and "小时" not in selected.answer
    assert "手机号或微信号" not in selected.answer and not selected.leadCaptured
    assert "手机号" not in app.chat(turn("查课 数据建模")).answer
    assert app.chat(turn("刘先生，13800008811")).leadCaptured
    assert demo_db.scalars(select(LeadTouch)).one().course_id == course.courseId
    app.catalog.items = (
        CourseInfo(courseId="c_3", title="数据分析", description="学习数据透视表。"),
    )
    next_course = app.chat(turn("查课 数据分析"))
    assert "学习数据透视表" in next_course.answer and "手机号" not in next_course.answer


def test_course_invitation_is_per_course_and_respects_decline(demo_db):
    app = service(demo_db)
    app.chat(turn("Python 后端工程师"))
    assert "手机号或微信号" in app.chat(turn("1")).answer
    assert "手机号或微信号" in app.chat(turn("2")).answer
    assert "手机号" not in app.chat(turn("1")).answer
    app.chat(turn("暂时不留"))
    declined = app.chat(turn("3"))
    assert "实战课程 3" in declined.answer and "手机号" not in declined.answer
    assert not demo_db.scalars(select(Lead)).all()


def test_missing_advisor_phone_does_not_request_visitor_contact(demo_db):
    app = service(demo_db)
    app.agent.policy = app.agent.policy.model_copy(update={"support_phone": None})
    reply = app.chat(turn("我要联系顾问"))
    assert reply.answer == "暂时无法提供顾问电话，您可以继续在这里咨询。"
    assert not reply.canLeaveContact and not reply.leadCaptured


def test_decline_uses_configured_advisor_phone_without_requesting_a_callback(demo_db):
    app = service(demo_db)
    app.chat(turn("Python 后端工程师"))
    app.chat(turn("1"))
    phone = "400-000-1234"
    app.agent.policy = app.agent.policy.model_copy(update={"support_phone": phone})
    app.agent.llm = FakeLLMAdapter(['{"action":"respond","declined_contact":true}'])
    reply = app.chat(turn("我先自己看看，暂时不提供个人资料了"))
    assert reply.answer.count(phone) == 1 and "顾问" in reply.answer
    assert "实战课程" not in reply.answer and "手机号" not in reply.answer
    assert reply.handoffAvailable and not reply.handoffRecorded and not reply.leadCaptured
    assert not demo_db.scalars(select(LeadTouch)).all()


def test_decline_with_a_separate_question_still_answers_it(demo_db):
    app = service(demo_db)
    app.agent.llm = FakeLLMAdapter(
        [
            '{"action":"duration","course":"c_1","duration_mode":"course_time","declined_contact":true}',
            '{"action":"respond","declined_contact":true}',
            '{"answer":"这门课共 90 分钟。"}',
        ]
    )
    app.catalog.items = (CourseInfo(courseId="c_1", title="程序设计", durationMinutes=90),)
    answer = app.chat(turn("先不留联系方式，程序设计这门课有多长？"))
    assert answer.answer == "这门课共 90 分钟。" and not answer.leadCaptured
    assert app.repository.load("w1", "visitor").focus.declinedContact


def test_multiple_courses_point_to_all_materials_without_recommending_one(demo_db):
    app = service(demo_db)
    app.catalog.items = tuple(
        CourseInfo(courseId=f"c_{i}", title=f"Java 第 {i} 讲", description=f"第 {i} 讲的内容。")
        for i in range(1, 7)
    )
    result = app.chat(turn("全部课程"))
    assert result.answer.startswith("一共有 6 门课程，我帮您整理好啦。")
    assert "选择这门课" in result.answer
    assert result.courses == app.catalog.items and len(result.table.rows) == 6
    assert all(
        c.title not in result.answer and c.description not in result.answer for c in result.courses
    )
    assert all(
        json.loads(call["prompt"])["phase"] != "recommendation" for call in app.agent.llm.calls
    )


def test_long_course_intro_is_bounded_and_preserves_verified_content(demo_db):
    app = service(demo_db)
    limit = app.agent.policy.course_guide.intro_chars
    description = "掌握数据库基础。" + "模块练习，" * limit + "最后完成项目。学习索引与查询优化。"
    course = CourseInfo(courseId="c_2", title="数据库设计", description=description)
    app.catalog.items = (course,)
    # 推荐服务超时仍按长度限制保留简介首尾。
    app.agent.llm = FakeLLMAdapter(
        ['{"action":"course_detail","course":"数据库设计"}', '{"action":"respond"}']
    )
    selected = app.chat(turn("查课 数据库设计"))
    intro = selected.answer.split("\n", 1)[1].split("\n\n")[0]
    assert "掌握数据库基础。" in intro and "学习索引与查询优化。" in intro
    assert len(intro) <= limit and selected.courses[0].description == description
    assert not selected.canLeaveContact


def test_missing_intro_does_not_invent_course_details_or_request_contact(demo_db):
    app = service(demo_db)
    app.catalog.items = (CourseInfo(courseId="c_2", title="数据库设计"),)
    result = app.chat(turn("查课 数据库设计"))
    assert app.agent.policy.course_guide.missing_intro in result.answer
    assert "手机号或微信号" not in result.answer and "分钟" not in result.answer


def test_specific_course_question_preserves_targeted_answer(demo_db):
    app = service(demo_db)
    app.agent.llm = FakeLLMAdapter(
        [
            '{"action":"course_detail","course":"实战课程 1","detail_mode":"question"}',
            '{"action":"respond"}',
            '{"answer":"暂时没有资料能确认是否包含这个项目。"}',
        ]
    )
    result = app.chat(turn("实战课程 1 包含这个项目吗？"))
    assert result.answer == "暂时没有资料能确认是否包含这个项目。"


@pytest.mark.parametrize(
    ("message", "name"),
    [("刘先生，13800008811", "刘先生"), ("欧阳女士，微信号 demo_001", "欧阳女士")],
)
def test_contact_salutation_is_kept_on_lead_only(demo_db, message, name):
    app = service(demo_db)
    assert app.chat(turn(message)).leadCaptured
    assert demo_db.scalars(select(Lead)).one().name == name
    assert all(name not in call["prompt"] for call in app.agent.llm.calls)
    assert all(name not in row.message for row in demo_db.scalars(select(ConversationMessage)))


def test_two_active_submissions_and_one_retry(demo_db):
    app = service(demo_db)
    first_turn = turn("我的手机号是13800008123", key="send-one")
    first = app.chat(first_turn)
    assert first.leadCaptured
    assert app.chat(deepcopy(first_turn)) == first
    app.chat(turn("Python 后端工程师", window="w2", key="topic"))
    second = app.chat(turn("13800008123", window="w2", key="send-two"))
    assert second.leadCaptured and second.leadId == first.leadId
    assert len(demo_db.scalars(select(Lead)).all()) == 1
    touches = demo_db.scalars(select(LeadTouch).order_by(LeadTouch.created_at)).all()
    assert [touch.job_id for touch in touches] == [None, "be_python"]
    assistant = demo_db.scalars(
        select(ConversationMessage).where(
            ConversationMessage.conversationId == "w1", ConversationMessage.role == "assistant"
        )
    ).all()
    assert len(assistant) == 1 and "已经帮您登记好啦" in assistant[0].message


def test_sales_rotation_wechat_conflict_and_follow_up(demo_db):
    from contexts.sales_assistant.application.leads import LeadService
    from contexts.sales_assistant.infrastructure.demo_tables import SalesLeadEvent
    from shared.common.exception import ForbiddenError

    app = service(demo_db)
    notes = LeadService(SalesRepository(demo_db))
    ids = []
    for index, message in enumerate(
        ("13800008811", "微信: xiaob_22", "13800008833", "13800008844")
    ):
        ids.append(app.chat(turn(message, window=f"lead-{index}", key="send")).leadId)
    owners = [notes.detail(lead, "admin", admin=True)[0].assigneeId for lead in ids]
    assert owners == ["a", "b", "a", "b"]
    result = app.chat(turn("13800008811 微信: xiaob_22", window="conflict", key="send"))
    assert result.leadId == ids[0]
    assert notes.detail(ids[0], "a")[1][-1].wechatConflict
    assert len(notes.detail(ids[1], "b")[1]) == 1
    with pytest.raises(ForbiddenError):
        notes.detail(ids[0], "b")
    notes.close(ids[0], "a")
    again = app.chat(turn("13800008811", window="reopen", key="send"))
    assert again.leadId == ids[0]
    assert notes.detail(ids[0], "a")[0].status == "new"
    notes.close(ids[0], "a")
    demo_db.get(SalesRep, "a").active = False
    demo_db.commit()
    app.chat(turn("13800008811", window="reopen-again", key="send"))
    assert notes.detail(ids[0], "admin", admin=True)[0].assigneeId is None
    notes.transfer(ids[0], "b", "admin", admin=True)
    assert notes.detail(ids[0], "b")[0].maskedPhone == "138****8811"
    events = demo_db.scalars(
        select(SalesLeadEvent).where(SalesLeadEvent.lead_id == ids[0]).order_by(SalesLeadEvent.id)
    ).all()
    assert [event.action for event in events] == [
        "created",
        "closed",
        "reopened",
        "closed",
        "reopened",
        "transferred",
    ]


def test_commit_error_never_acknowledges_and_same_message_can_retry(demo_db, monkeypatch):
    from sqlalchemy.exc import OperationalError

    from shared.common.exception import InternalError

    app = service(demo_db)
    message = turn("13800008899", key="same")
    with monkeypatch.context() as patch:

        def fail():
            raise OperationalError("COMMIT", {}, RuntimeError("simulation"))

        patch.setattr(demo_db, "commit", fail)
        with pytest.raises(InternalError):
            app.chat(message)
    assert demo_db.scalars(select(Lead)).all() == []
    assert demo_db.scalars(select(LeadTouch)).all() == []
    assert app.chat(message).leadCaptured
    assert app.chat(message).leadCaptured
    assert len(demo_db.scalars(select(LeadTouch)).all()) == 1


def test_concurrent_resubmits_share_one_receipt(demo_db):
    from concurrent.futures import ThreadPoolExecutor

    engine = demo_db.get_bind()
    with ThreadPoolExecutor(max_workers=4) as executor:

        def send_once(index):
            with Session(engine) as db:
                return service(db).chat(turn("13800008101", window=f"same-{index % 2}", key="same"))

        results = list(executor.map(send_once, range(4)))
    assert len({result.leadId for result in results}) == 1
    assert len(demo_db.scalars(select(LeadTouch)).all()) == 2
    assert len(demo_db.scalars(select(Lead)).all()) == 1


class DirectCatalog(FiveCourseCatalog):
    """模拟分类服务不可用时，公开课程查询仍可使用。"""

    items = (
        CourseInfo(courseId="1534780243352064002", title="C++ 实战", durationMinutes=60),
        CourseInfo(courseId="1507211985778499586", title="每章作业详解", durationMinutes=90),
        CourseInfo(courseId="1585545070953107457", title="每章作业详解", durationMinutes=120),
    )

    def load_tree(self):
        pytest.fail("明确查课和历史课程选择不能调用分类服务")

    def courses(self, direction, job, *, use_local=False):
        pytest.fail("不应根据旧岗位过滤课程")


def test_direct_query_replaces_old_job_and_keeps_refusal_in_lead(demo_db):
    app = service(demo_db)
    app.chat(turn("Python 后端工程师"))
    app.chat(turn("暂时不留"))
    app.catalog = DirectCatalog()
    result = app.chat(turn("查课 C++"))
    assert [item.courseId for item in result.courses] == ["1534780243352064002"]
    assert result.job is result.direction is None
    assert "手机号" not in result.answer
    assert "2 天" in app.chat(turn("每天能学 30 分钟")).answer
    assert app.repository.load("w1", "visitor").focus.declinedContact
    assert app.chat(turn("13800008899")).leadCaptured
    touch = demo_db.scalars(select(LeadTouch)).one()
    assert touch.job_id is touch.direction_id is None
    assert touch.course_id == result.courses[0].courseId


@pytest.mark.parametrize("method", ["click", "number"])
def test_duplicate_titles_resolve_by_snapshot_id_even_when_reordered(demo_db, method):
    app = service(demo_db)
    catalog = DirectCatalog()
    app.catalog = catalog
    result = app.chat(turn("查课 每章作业详解"))
    table = result.table
    assert table.kind == "course" and table.jobId is None
    assert [row.itemId for row in table.rows] == ["1507211985778499586", "1585545070953107457"]
    catalog.items = tuple(reversed(catalog.items))
    selection = Selection(tableId=table.tableId, itemId=table.rows[1].itemId)
    chosen = app.chat(turn("2") if method == "number" else turn("其他名称", selection=selection))
    assert [item.courseId for item in chosen.courses] == ["1585545070953107457"]
    assert "4 天" in app.chat(turn("每天能学 30 分钟")).answer
    assert app.chat(turn("1534780243352064002")).courses[0].title == "C++ 实战"
    catalog.items = catalog.items[1:]
    stale = app.chat(turn("C++ 实战", selection=selection))
    assert stale.courses == () and "重新选择" in stale.answer
    assert app.repository.load("w1", "visitor").focus.courseId == "1534780243352064002"


def test_faq_outage_keeps_original_redacted_question_across_turns(demo_db):
    from shared.common.exception import ExternalServiceError

    class FailedFaq:
        def search(self, query):
            raise ExternalServiceError()

    repo = SalesRepository(demo_db)
    model = FakeLLMAdapter(
        [
            '{"action":"faq","query":"退款政策"}',
            '{"action":"respond"}',
            '{"answer":"可以无条件退款。"}',
        ]
    )
    app = SalesService(repo, FiveCourseCatalog(), FailedFaq(), model)
    result = app.chat(turn("请问退款时能否换手机号13800008811？"))
    assert "暂时无法核实" in result.answer and result.handoffAvailable
    assert not result.faqSources and not result.leadCaptured
    service(demo_db).chat(turn("帮我写一封请假信"))
    assert service(demo_db).chat(turn("转人工")).handoffRecorded
    assert repo.load("w1", "visitor").focus.unresolved == ("请问退款时能否换手机号[手机号已隐藏]?",)


def test_faq_miss_does_not_hand_off_an_unrelated_follow_up(demo_db):
    app = service(demo_db)
    assert "暂时没查到" in app.chat(turn("全额退款政策是什么？")).answer
    app.chat(turn("可以帮我写请假信吗"))
    assert app.chat(turn("转人工")).handoffRecorded
    assert app.repository.load("w1", "visitor").focus.unresolved == ("全额退款政策是什么?",)


@pytest.mark.parametrize(
    "message",
    [
        "示例号码 13800008811，请登记我的 13800008822",
        "刘先生/女士，17700000000",
        "刘女士，177 0000 0000",
        "13800008811 或者 13800008822",
        "请登记朋友的手机号13800008811",
        "不用登记，手机号是13800008811",
        "微信 abcdefgh，微信 xiaob_22",
    ],
)
def test_ambiguous_contacts_cannot_be_registered_even_if_model_requests_it(demo_db, message):
    model = FakeLLMAdapter(
        [
            '{"action":"capture_lead"}',
            '{"action":"respond"}',
            '{"answer":"请确认您本人的联系方式。"}',
        ]
    )
    app = SalesService(SalesRepository(demo_db), FiveCourseCatalog(), EmptyFaq(), model)
    result = app.chat(turn(message))
    assert not result.leadCaptured and demo_db.scalars(select(Lead)).all() == []
    assert all("138000088" not in call["prompt"] for call in model.calls)


@pytest.mark.parametrize("lead", [True, False])
@pytest.mark.parametrize("phase", ["decision", "answer"])
def test_timeout_preserves_only_verified_actions_and_replay(demo_db, lead, phase):
    import json

    def respond(prompt, **kwargs):
        request = json.loads(prompt)
        if not request["observations"]:
            return '{"action":"capture_lead"}' if lead else '{"action":"catalog","job":"be_python"}'
        if request["phase"] == phase:
            raise TimeoutError()
        return '{"action":"respond"}'

    app = SalesService(
        SalesRepository(demo_db), FiveCourseCatalog(), EmptyFaq(), FakeLLMAdapter(responder=respond)
    )
    message = turn("13800008811" if lead else "Python 后端工程师", key="timeout")
    result = app.chat(message)
    assert app.chat(message) == result
    assert result.leadCaptured == lead
    if lead:
        assert "已经帮您登记好啦" in result.answer
        assert len(demo_db.scalars(select(LeadTouch)).all()) == 1
    else:
        assert len(result.table.rows) == len(result.courses) == 5
        assert "点开课名就能看详情" in result.answer and "选择这门课" in result.answer


@pytest.mark.parametrize("excerpt", ["毕业后一定能找到工作。", "这门课共 9 小时，售价 100 元。"])
def test_recommendation_drops_unverified_or_price_and_time_excerpts(demo_db, excerpt):
    app = service(demo_db)
    app.catalog.items = (
        CourseInfo(
            courseId="c_1",
            title="数据分析",
            description="学习数据透视表。这门课共 9 小时，售价 100 元。",
            durationMinutes=540,
        ),
    )
    app.agent.llm = FakeLLMAdapter(
        [
            '{"action":"course_detail","course":"数据分析"}',
            '{"action":"respond"}',
            json.dumps({"courseId": "c_1", "excerpt": excerpt}, ensure_ascii=False),
        ]
    )
    result = app.chat(turn("查课 数据分析"))
    assert result.answer == "我帮您找到了《数据分析》。\n学习数据透视表。"
    assert result.courses[0].durationMinutes == 540
    assert json.loads(app.agent.llm.calls[-1]["prompt"])["phase"] == "recommendation"
