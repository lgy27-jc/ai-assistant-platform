"""会话仓储：落库、列表聚合、分页、归属隔离、删除。"""

from datetime import datetime, timedelta

from contexts.teaching_assistant.domain.models import MessageRecord
from contexts.teaching_assistant.infrastructure.conversation_repository import (
    SqlConversationRepository,
)

BASE = datetime(2026, 12, 10, 4, 0, 0)
SOURCES = [
    {
        "chapterId": "ch_py_2",
        "chapterTitle": "面向对象编程",
        "headingPath": "面向对象编程 > 多态",
        "score": 0.82,
    }
]


def _messages(conversation_id: str, student_id: str, start: datetime) -> list[MessageRecord]:
    return [
        MessageRecord(
            message_id=f"{conversation_id}-u",
            conversation_id=conversation_id,
            student_id=student_id,
            role="user",
            message="什么是多态？",
            create_time=start,
        ),
        MessageRecord(
            message_id=f"{conversation_id}-a",
            conversation_id=conversation_id,
            student_id=student_id,
            role="assistant",
            message="多态指同一接口在不同类型上有不同实现。",
            create_time=start + timedelta(seconds=1),
            sources=SOURCES,
        ),
    ]


def test_list_conversations_aggregates_and_orders_by_recent(db_session):
    repo = SqlConversationRepository(db_session)
    repo.append(_messages("conv_a", "stu_1", BASE))
    repo.append(_messages("conv_b", "stu_1", BASE + timedelta(minutes=5)))

    page = repo.list_conversations("stu_1", page=1, page_size=20)

    assert page.total == 2
    assert [item.conversation_id for item in page.items] == ["conv_b", "conv_a"]
    first = page.items[0]
    assert first.message_count == 2
    assert first.last_message == "什么是多态？"
    assert first.updated_at == BASE + timedelta(minutes=5, seconds=1)


def test_conversation_title_uses_first_question_not_last_answer(db_session):
    """多轮会话的标题必须是第一句提问。

    旧实现按时间倒序取「第一条」，实际拿到的是最后一条消息——通常是整段答案，
    列表里被 CSS 截成一行，屏幕阅读器却会读全文。
    """
    repo = SqlConversationRepository(db_session)
    records = _messages("conv_multi", "stu_1", BASE)
    records.extend(
        [
            MessageRecord(
                message_id="conv_multi-u2",
                conversation_id="conv_multi",
                student_id="stu_1",
                role="user",
                message="它和封装有什么区别？",
                create_time=BASE + timedelta(seconds=2),
            ),
            MessageRecord(
                message_id="conv_multi-a2",
                conversation_id="conv_multi",
                student_id="stu_1",
                role="assistant",
                message="资料中未出现「封装」这一概念……",
                create_time=BASE + timedelta(seconds=3),
            ),
        ]
    )
    repo.append(records)

    page = repo.list_conversations("stu_1", page=1, page_size=20)

    assert page.items[0].last_message == "什么是多态？"
    assert page.items[0].message_count == 4


def test_conversations_are_isolated_by_student(db_session):
    repo = SqlConversationRepository(db_session)
    repo.append(_messages("conv_a", "stu_1", BASE))
    repo.append(_messages("conv_c", "stu_2", BASE))

    page = repo.list_conversations("stu_1", page=1, page_size=20)

    assert page.total == 1
    assert [item.conversation_id for item in page.items] == ["conv_a"]


def test_list_conversations_paginates(db_session):
    repo = SqlConversationRepository(db_session)
    for index in range(3):
        repo.append(_messages(f"conv_{index}", "stu_1", BASE + timedelta(minutes=index)))

    page = repo.list_conversations("stu_1", page=2, page_size=2)

    assert page.total == 3
    assert len(page.items) == 1
    assert page.items[0].conversation_id == "conv_0"


def test_list_messages_returns_time_order_and_total(db_session):
    repo = SqlConversationRepository(db_session)
    repo.append(_messages("conv_a", "stu_1", BASE))

    messages, total = repo.list_messages("conv_a", "stu_1", page=1, page_size=20)

    assert total == 2
    assert [m.role for m in messages] == ["user", "assistant"]
    assert messages[1].sources == SOURCES


def test_list_messages_ignores_other_students(db_session):
    repo = SqlConversationRepository(db_session)
    repo.append(_messages("conv_a", "stu_1", BASE))

    messages, total = repo.list_messages("conv_a", "stu_2", page=1, page_size=20)

    assert (messages, total) == ([], 0)


def test_delete_conversation_removes_only_own_messages(db_session):
    repo = SqlConversationRepository(db_session)
    repo.append(_messages("conv_a", "stu_1", BASE))

    assert repo.delete_conversation("conv_a", "stu_2") == 0
    assert repo.delete_conversation("conv_a", "stu_1") == 2
    assert repo.list_messages("conv_a", "stu_1", page=1, page_size=20) == ([], 0)
