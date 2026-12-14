"""复用共享会话与线索。事务扩展为 SQLite 演示专用，正式迁移由组长确认。"""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import case, select, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.models import (
    ChatResult,
    ChatTurn,
    ChoiceTable,
    Contact,
    Conversation,
    Focus,
    HistoryMessage,
)
from contexts.sales_assistant.domain.rules import redact_contacts
from contexts.sales_assistant.infrastructure.demo_tables import LeadTouch, SalesTurn, SalesWindow
from contexts.sales_assistant.infrastructure.lead_store import LeadStore
from shared.common.exception import ConflictError, ForbiddenError, InternalError
from shared.common.util import new_id
from shared.infrastructure.db.base import utcnow
from shared.infrastructure.db.models import ConversationMessage
from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)
# 模型的短期记忆只读取一组已完成的问答。
HISTORY_LIMIT = 2


def _messages(conversation_id: str):
    return select(ConversationMessage).where(
        ConversationMessage.source == "sales", ConversationMessage.conversationId == conversation_id
    )


def _digest(turn: ChatTurn) -> str:
    return hashlib.sha256(turn.model_dump_json().encode()).hexdigest()


def _history(rows) -> tuple[HistoryMessage, ...]:
    return tuple(
        HistoryMessage(role=row.role, text=redact_contacts(row.message))
        for row in rows
        if row.role in {"user", "assistant"}
    )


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

    def load(self, conversation_id: str, user_id: str) -> Conversation:
        window = self._known_window(conversation_id, user_id)
        rows = self.db.scalars(
            _messages(conversation_id)
            .where(ConversationMessage.userId == user_id)
            .order_by(
                ConversationMessage.createTime.desc(),
                case((ConversationMessage.role == "assistant", 0), else_=1),
                ConversationMessage.messageId.desc(),
            )
            .limit(HISTORY_LIMIT)
        ).all()
        legacy = next((row.meta for row in rows if row.role == "assistant" and row.meta), {})
        focus = (
            Focus.model_validate(window.focus)
            if window
            else Focus(direction=legacy.get("direction"), job=legacy.get("job"))
        )
        return Conversation(
            version=window.version if window else 0, focus=focus, history=_history(reversed(rows))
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
        data = (row.meta or {}).get("table") if row else None
        if not data or data.get("tableId") != table_id:
            return None
        return ChoiceTable.model_validate(data)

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
        return ChatResult.model_validate(saved.response)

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
                lead_id = self.leads.capture(turn, key, contact, focus)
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
            self._append_messages(turn, key, user_text, result, focus)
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
        self, turn: ChatTurn, key: str, user_text: str, result: ChatResult, focus: Focus
    ) -> None:
        fields = dict(
            conversationId=turn.conversationId,
            userId=turn.userId,
            source="sales",
            createTime=utcnow(),
        )
        assistant_meta = {
            "clientMessageId": key,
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
                    meta={"clientMessageId": key},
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
