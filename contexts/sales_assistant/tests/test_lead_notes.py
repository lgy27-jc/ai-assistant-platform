"""留资备注、模型中断时的明确登记意图和单组销售名单。"""

import pytest
from sqlalchemy import inspect, select

from contexts.sales_assistant.domain.models import ChatTurn, Focus
from contexts.sales_assistant.domain.rules import explicit_registration, registration_contact
from contexts.sales_assistant.infrastructure import init_demo
from contexts.sales_assistant.infrastructure.demo_tables import DEMO_REP_IDS, LeadTouch, SalesRep
from contexts.sales_assistant.infrastructure.lead_store import LeadStore
from shared.common.exception import BadRequestError
from shared.infrastructure.db.models import Lead
from shared.infrastructure.db.session import session_scope


@pytest.mark.parametrize(
    "message",
    [
        "我的手机号是 13800008123，请周六下午联系我，平时上班不方便接电话。",
        "微信号 demo_101，请登记。",
        "138-0000-8123，下午联系我。",
        "麻烦帮我登记电话 13800008123",
        "我的手机号是13800008123，请让顾问联系我",
    ],
)
def test_explicit_registration_when_model_unavailable(message):
    assert explicit_registration(message)


@pytest.mark.parametrize(
    "message",
    [
        "请联系我",
        "13800008123",
        "这是我的手机号13800008123",
        "示例：请登记我的手机号13800008123",
        "请帮我登记 17700000000",
        "请登记朋友的手机号 13800008123",
        "请登记 13800008123，这是我同事的",
        "手机号 13800008123，请不要联系我",
        "手机号 13800008123，请删除我的登记",
        "手机号 13800008123，请查询登记信息",
        "手机号 13800008123，请勿联系我",
        "手机号 13800008123，我不需要回电",
        "手机号 13800008123，能不能联系我",
        "请帮我登记 13800008123 或 13800008124",
        "请登记微信 demo_101，微信 demo_102",
        "我的手机号是13800008123，可以帮我登记吗？",
        "如何填写「请联系我，13800008123」",
    ],
)
def test_model_outage_never_turns_ambiguous_data_into_consent(message):
    assert not explicit_registration(message)


def test_remark_excludes_unrelated_text_and_personal_identifiers():
    contact = registration_contact(
        "刘女士，13800008123，微信 demo_101，学费多少？"
        "备注：周六 14:30 联系我，优先微信 demo_101，"
        "请回拨 13800008123，备注：备用邮箱 demo@example.com。"
    )
    assert "周六 14:30 联系我" in contact.remark and "优先微信" in contact.remark
    for value in ("刘女士", "13800008123", "demo_101", "demo@example.com", "学费"):
        assert value not in contact.remark


def _capture(store: LeadStore, key: str, message: str) -> str:
    turn = ChatTurn(conversationId="window", userId="visitor", clientMessageId=key, message=message)
    lead_id = store.capture(turn, key, registration_contact(message), Focus())
    store.db.flush()
    return lead_id


def test_touch_keeps_own_remark_and_latest_useful_remark_survives_empty_touch(db_session):
    init_demo.create_demo_tables(db_session.get_bind())
    store = LeadStore(db_session)
    first = "请周六下午联系我，平时上班不方便接电话"
    lead = _capture(store, "1", f"我的手机号是13800008123，{first}。")
    assert db_session.get(Lead, lead).remark == first
    assert store.get_lead(lead, "admin", admin=True).remark == first
    assert _capture(store, "2", "我的手机号是13800008123，备注：希望试听晚班。") == lead
    assert _capture(store, "3", "我的手机号是13800008123，学费多少？") == lead
    assert store.get_lead(lead, "admin", admin=True).remark == "希望试听晚班"
    touches = store.touches(lead, "admin", admin=True)
    assert [item.remark for item in touches] == [first, "希望试听晚班", None]


def test_schema_upgrade_is_idempotent_and_preserves_old_touches(db_engine):
    with db_engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE sales_demo_lead_touch (conversation_id TEXT, client_message_id TEXT,"
            " lead_id TEXT, direction_id TEXT, job_id TEXT, direction TEXT, job TEXT,"
            " course_id TEXT, wechat_conflict_lead_id TEXT, created_at DATETIME,"
            " PRIMARY KEY (conversation_id, client_message_id))"
        )
        connection.exec_driver_sql(
            "INSERT INTO sales_demo_lead_touch (conversation_id, client_message_id, lead_id)"
            " VALUES ('w', 'old', 'first-lead')"
        )
    init_demo.create_demo_tables(db_engine)
    init_demo.create_demo_tables(db_engine)
    columns = inspect(db_engine).get_columns("sales_demo_lead_touch")
    assert [c["name"] for c in columns].count("remark") == 1
    with db_engine.connect() as connection:
        assert connection.execute(select(LeadTouch.lead_id, LeadTouch.remark)).one() == (
            "first-lead",
            None,
        )


def test_explicit_roster_appends_without_reactivating_users_or_adding_demo_accounts():
    init_demo.main(["--rep", "one", "甲", "--rep", "two", "乙"])
    with session_scope() as db:
        db.get(SalesRep, "two").active = False
    init_demo.main(["--rep", "two", "改名", "--rep", "three", "丙"])
    with session_scope() as db:
        reps = db.scalars(select(SalesRep).order_by(SalesRep.position)).all()
        assert [(rep.rep_id, rep.name, rep.active) for rep in reps] == [
            ("one", "甲", True),
            ("two", "乙", False),
            ("three", "丙", True),
        ]


def test_roster_does_not_route_to_demo_reps_even_if_staff_is_offline():
    init_demo.main()
    with session_scope() as db:
        db.add(SalesRep(rep_id=DEMO_REP_IDS[0], name="历史保留账号", position=1))
        db.flush()
        store = LeadStore(db)
        old = _capture(store, "a", "13800008123")
        assert store.get_lead(old, "admin", admin=True).assigneeId is None
        store.close(old, "admin", admin=True)
    init_demo.main(["--rep", "one", "甲"])
    with session_scope() as db:
        store = LeadStore(db)
        assert _capture(store, "b", "13800008123") == old
        assert store.get_lead(old, "admin", admin=True).assigneeId is None
        new = _capture(store, "c", "13800008124")
        assert store.get_lead(new, "admin", admin=True).assigneeId == "one"
        with pytest.raises(BadRequestError):
            store.transfer(new, DEMO_REP_IDS[0], "admin", admin=True)
        db.get(SalesRep, "one").available = False
        db.flush()
        unassigned = _capture(store, "d", "13800008125")
        assert store.get_lead(unassigned, "admin", admin=True).assigneeId is None


@pytest.mark.parametrize(
    "args",
    [
        ["--rep", "one", "甲", "--rep", "one", "乙"],
        ["--rep", "staff", "  "],
        ["--rep", DEMO_REP_IDS[0], "甲"],
    ],
)
def test_roster_rejects_bad_input_before_writing(args):
    with pytest.raises(SystemExit):
        init_demo.main(args)
