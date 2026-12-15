"""复用共享会话与线索，在 SQLite 事务中保存售前咨询回执。"""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager

from pydantic import ValidationError
from sqlalchemy import case, select, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.models import (
    CategoryInterest,
    ChatResult,
    ChatTurn,
    ChoiceTable,
    Contact,
    Conversation,
    Focus,
    HistoryMessage,
)
from contexts.sales_assistant.domain.rules import clean_saved_answer, redact_contacts
from contexts.sales_assistant.infrastructure.demo_tables import LeadTouch, SalesTurn, SalesWindow
from contexts.sales_assistant.infrastructure.lead_store import LeadStore
from shared.common.exception import ConflictError, ForbiddenError, InternalError
from shared.common.util import new_id
from shared.infrastructure.db.base import utcnow
from shared.infrastructure.db.models import ConversationMessage
from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)


def _messages(conversation_id: str):
    return select(ConversationMessage).where(
        ConversationMessage.source == "sales", ConversationMessage.conversationId == conversation_id
    )


def _digest(turn: ChatTurn) -> str:
    # 老客户端没有 leadForm 字段，空表单不改变其历史请求摘要。
    payload = turn.model_dump_json(exclude={"leadForm"} if turn.leadForm is None else None)
    return hashlib.sha256(payload.encode()).hexdigest()


def _message_table(row: ConversationMessage) -> ChoiceTable | None:
    if row.role != "assistant" or not isinstance(row.meta, dict):
        return None
    data = row.meta.get("table")
    if not isinstance(data, dict) or data.get("tableId") != row.messageId:
        return None
    try:
        return ChoiceTable.model_validate(data)
    except ValidationError:
        # 旧消息中不兼容的表格不能作为选项，也不应阻断后续问答。
        return None


def _history(rows, *, include_tables: bool = False) -> tuple[HistoryMessage, ...]:
    return tuple(
        HistoryMessage(
            role=row.role,
            text=redact_contacts(
                clean_saved_answer(row.message) if row.role == "assistant" else row.message
            ),
            table=_message_table(row) if include_tables else None,
        )
        for row in rows
        if row.role in {"user", "assistant"}
    )


def _restore_legacy_menu(focus: Focus, history: tuple[HistoryMessage, ...]) -> Focus:
    """旧版空分类只留下岗位。仅在最后一张表与该岗位和父方向均吻合时恢复。"""
    if not focus.jobId or focus.courseId or focus.lastTableId:
        return focus
    menu = next((item.table for item in reversed(history) if item.table), None)
    if (
        menu
        and menu.kind == "job"
        and menu.directionId == focus.directionId
        and any(row.itemId == focus.jobId for row in menu.rows)
    ):
        saved = focus.emptyInterest
        if focus.directionId and focus.job:
            saved = CategoryInterest(
                directionId=focus.directionId, jobId=focus.jobId, job=focus.job
            )
        return focus.model_copy(
            update={"jobId": None, "job": None, "lastTableId": menu.tableId, "emptyInterest": saved}
        )
    return focus


class SalesRepository:
    def __init__(self, db: Session):
        self.db = db
        self.leads = LeadStore(db)

    def _known_window(self, conversation_id: str, user_id: str) -> SalesWindow | None:
        window = self.db.get(SalesWindow, conversation_id)
        if window is not None:
            if window.user_id != user_id:
                raise ForbiddenError()
        else:
            owner = self.db.scalar(
                _messages(conversation_id)
                .with_only_columns(ConversationMessage.userId)
                .where(ConversationMessage.userId.is_not(None))
                .order_by(ConversationMessage.createTime, ConversationMessage.messageId)
                .limit(1)
            )
            if owner is not None and owner != user_id:
                raise ForbiddenError()
        return window

    def version(self, conversation_id: str, user_id: str) -> int:
        window = self._known_window(conversation_id, user_id)
        return window.version if window else 0

    def load(self, conversation_id: str, user_id: str, *, history_turns: int = 1) -> Conversation:
        window = self._known_window(conversation_id, user_id)
        rows = self.db.scalars(
            _messages(conversation_id)
            .where(
                ConversationMessage.userId == user_id,
                ConversationMessage.role.in_(("user", "assistant")),
            )
            .order_by(
                ConversationMessage.createTime.desc(),
                ConversationMessage.meta["turnVersion"].as_integer().desc(),
                case((ConversationMessage.role == "assistant", 0), else_=1),
                ConversationMessage.messageId.desc(),
            )
            # 每次提交在同一事务内写入一条问题和一条答复。
            .limit(2 * history_turns)
        ).all()
        legacy = next((row.meta for row in rows if row.role == "assistant" and row.meta), {})
        focus = (
            Focus.model_validate(window.focus)
            if window
            else Focus(direction=legacy.get("direction"), job=legacy.get("job"))
        )
        history = _history(reversed(rows), include_tables=True)
        return Conversation(
            version=window.version if window else 0,
            focus=_restore_legacy_menu(focus, history),
            history=history,
        )

    def table(self, conversation_id: str, user_id: str, table_id: str) -> ChoiceTable | None:
        # 助手消息 ID 即为 tableId。按查到的原始快照解析旧按钮。
        row = self.db.scalar(
            _messages(conversation_id).where(
                ConversationMessage.messageId == table_id,
                ConversationMessage.role == "assistant",
                ConversationMessage.userId == user_id,
            )
        )
        return _message_table(row) if row else None

    def replay(self, turn: ChatTurn) -> ChatResult | None:
        if not turn.clientMessageId:
            return None
        self._known_window(turn.conversationId, turn.userId)
        return self._receipt(turn)

    def _receipt(self, turn: ChatTurn) -> ChatResult | None:
        """调用者已在本次事务中校验会话归属。"""
        saved = self.db.get(SalesTurn, (turn.conversationId, turn.clientMessageId))
        if saved is None:
            return None
        if saved.request_digest != _digest(turn):
            raise ConflictError()
        result = ChatResult.model_validate(saved.response)
        return result.model_copy(update={"answer": clean_saved_answer(result.answer)})

    @contextmanager
    def _write(self) -> Iterator[None]:
        # 用完读取事务后开短写事务，不在 LLM 或课程系统返回前持有写锁。
        self.db.rollback()
        try:
            if self.db.get_bind().dialect.name != "sqlite":
                raise InternalError()
            self.db.execute(text("BEGIN IMMEDIATE"))
            yield
            self.db.commit()
        except OperationalError as exc:
            self.db.rollback()
            logger.warning("sales database operation failed", error_type=type(exc.orig).__name__)
            raise InternalError() from None
        except SQLAlchemyError as exc:
            self.db.rollback()
            logger.warning("sales database write failed", error_type=type(exc).__name__)
            raise InternalError() from None
        except Exception:
            self.db.rollback()
            raise

    def save(
        self,
        *,
        turn: ChatTurn,
        before: Conversation,
        focus: Focus,
        user_text: str,
        result: ChatResult,
        contact: Contact | None = None,
    ) -> ChatResult:
        with self._write():
            window = self._known_window(turn.conversationId, turn.userId)
            replayed = self._receipt(turn) if turn.clientMessageId else None
            if replayed is not None:
                return replayed
            if (window.version if window else 0) != before.version:
                raise ConflictError()
            key = turn.clientMessageId or new_id("turn", length=24)
            if contact is not None:
                lead_id = self.leads.capture(turn, key, contact, focus.for_contact())
                result = result.model_copy(
                    update={
                        "leadId": lead_id,
                        "leadCaptured": True,
                        "answer": f"已经帮您登记好啦！{result.answer}",
                    }
                )
            if window is None:
                window = SalesWindow(conversation_id=turn.conversationId, user_id=turn.userId)
                self.db.add(window)
            window.version = before.version + 1
            window.focus = focus.model_dump(mode="json")
            self._append_messages(turn, key, user_text, result, focus, window.version)
            if turn.clientMessageId:
                self.db.add(
                    SalesTurn(
                        conversation_id=turn.conversationId,
                        client_message_id=key,
                        request_digest=_digest(turn),
                        response=result.model_dump(mode="json"),
                    )
                )
        return result

    def _append_messages(
        self,
        turn: ChatTurn,
        key: str,
        user_text: str,
        result: ChatResult,
        focus: Focus,
        version: int,
    ) -> None:
        fields = dict(
            conversationId=turn.conversationId,
            userId=turn.userId,
            source="sales",
            createTime=utcnow(),
        )
        # 时间戳相同时，仍按原子提交的会话版本先后排列整轮问答。
        turn_meta = {"clientMessageId": key, "turnVersion": version}
        assistant_meta = {
            **turn_meta,
            "intent": result.intent,
            "focus": focus.model_dump(mode="json"),
            "leadId": result.leadId,
            "handoffRecorded": result.handoffRecorded,
        }
        if result.table:
            assistant_meta["table"] = result.table.model_dump(mode="json")
        self.db.add_all(
            [
                ConversationMessage(
                    messageId=new_id("msg", length=24),
                    role="user",
                    message=user_text,
                    meta=turn_meta,
                    **fields,
                ),
                ConversationMessage(
                    messageId=result.table.tableId if result.table else new_id("msg", length=24),
                    role="assistant",
                    message=result.answer,
                    meta=assistant_meta,
                    sources=list(result.faqSources),
                    **fields,
                ),
            ]
        )

    def get_lead(self, lead_id: str, actor_id: str, *, admin: bool = False):
        return self.leads.get_lead(lead_id, actor_id, admin=admin)

    def touches(self, lead_id: str, actor_id: str, *, admin: bool = False):
        return self.leads.touches(lead_id, actor_id, admin=admin)

    def lead_history(
        self, lead_id: str, actor_id: str, *, admin: bool = False
    ) -> tuple[HistoryMessage, ...]:
        lead, _ = self.leads.authorized(lead_id, actor_id, admin)
        windows = set(
            self.db.scalars(select(LeadTouch.conversation_id).where(LeadTouch.lead_id == lead_id))
        )
        if lead.conversationId:
            windows.add(lead.conversationId)
        if not admin:
            mixed = self.db.scalars(
                select(LeadTouch.conversation_id).where(
                    LeadTouch.conversation_id.in_(windows), LeadTouch.lead_id != lead_id
                )
            )
            windows.difference_update(mixed)
        rows = self.db.scalars(
            select(ConversationMessage)
            .where(
                ConversationMessage.source == "sales",
                ConversationMessage.conversationId.in_(windows),
            )
            .order_by(
                ConversationMessage.createTime,
                case((ConversationMessage.role == "user", 0), else_=1),
                ConversationMessage.messageId,
            )
        )
        return _history(rows)

    def close_lead(self, lead_id: str, actor_id: str, *, admin: bool = False) -> None:
        with self._write():
            self.leads.close(lead_id, actor_id, admin)

    def transfer(
        self, lead_id: str, assignee_id: str, actor_id: str, *, admin: bool = False
    ) -> None:
        with self._write():
            self.leads.transfer(lead_id, assignee_id, actor_id, admin)
