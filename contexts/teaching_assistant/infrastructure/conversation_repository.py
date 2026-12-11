"""助教会话仓储：读写 `conversation_message`（source=teaching）。

两个实现细节值得记住：

1. **归属过滤靠 `userId`**。表里没有 `studentId` 列，学员身份存在 `user_id`，
   因此所有查询都带 `userId == student_id`，越权访问等价于「不存在」。
2. **会话列表用两次查询**而不是窗口函数：先聚合出「会话 → 最后时间 / 条数」，
   再一次性取这些会话的全部消息取最后一条。两次查询在 pageSize ≤ 100 时完全够用，
   而且 SQLite / MySQL 行为一致（窗口函数在老版本 SQLite 上不可用）。
"""

from sqlalchemy import delete, distinct, func, select
from sqlalchemy.orm import Session

from shared.infrastructure.db.models.business import ConversationMessage
from shared.infrastructure.web.pagination import paginate_query

from ..domain.models import (
    SOURCE_TEACHING,
    ConversationPage,
    ConversationSummary,
    MessageRecord,
)


class SqlConversationRepository:
    """`ConversationRepositoryPort` 的 SQLAlchemy 实现。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    # ---- 写 ----
    def append(self, messages: list[MessageRecord]) -> None:
        for message in messages:
            self._session.add(
                ConversationMessage(
                    messageId=message.message_id,
                    conversationId=message.conversation_id,
                    userId=message.student_id,
                    role=message.role,
                    message=message.message,
                    source=SOURCE_TEACHING,
                    sources=message.sources,
                    meta=None,
                    createTime=message.create_time,
                )
            )
        self._session.commit()

    # ---- 读 ----
    def list_conversations(
        self, student_id: str, *, page: int, page_size: int
    ) -> ConversationPage:
        filters = (
            ConversationMessage.source == SOURCE_TEACHING,
            ConversationMessage.userId == student_id,
        )

        total = int(
            self._session.scalar(
                select(func.count(distinct(ConversationMessage.conversationId))).where(
                    *filters
                )
            )
            or 0
        )
        if total == 0:
            return ConversationPage(items=[], total=0, page=page, page_size=page_size)

        # 这里手写 offset/limit，而不是用 shared 的 `paginate_query`：
        # 那个函数内部走 `session.scalars(statement)`，遇到多列 select
        # （这里是 会话 ID + max(createTime) + count()）只会返回第一列，
        # `last_time` 和 `message_count` 会被静默丢掉，列表就会缺最后一条消息和时间。
        # 要复用得先让公共分页支持多列，那是公共层的改动；在此之前这里保持显式。
        last_time = func.max(ConversationMessage.createTime).label("last_time")
        statement = (
            select(
                ConversationMessage.conversationId,
                last_time,
                func.count().label("message_count"),
            )
            .where(*filters)
            .group_by(ConversationMessage.conversationId)
            .order_by(last_time.desc())
            .offset(max((page - 1) * page_size, 0))
            .limit(page_size)
        )
        rows = self._session.execute(statement).all()
        if not rows:
            return ConversationPage(items=[], total=total, page=page, page_size=page_size)

        conversation_ids = [row[0] for row in rows]
        messages = self._session.scalars(
            select(ConversationMessage)
            .where(ConversationMessage.conversationId.in_(conversation_ids), *filters)
            .order_by(
                ConversationMessage.createTime.desc(),
                ConversationMessage.messageId.desc(),
            )
        ).all()

        last_message: dict[str, str] = {}
        for message in messages:
            last_message.setdefault(message.conversationId, message.message)

        items = [
            ConversationSummary(
                conversation_id=row[0],
                last_message=last_message.get(row[0], ""),
                message_count=int(row[2]),
                updated_at=row[1],
            )
            for row in rows
        ]
        return ConversationPage(items=items, total=total, page=page, page_size=page_size)

    def list_messages(
        self, conversation_id: str, student_id: str, *, page: int, page_size: int
    ) -> tuple[list[MessageRecord], int]:
        statement = (
            select(ConversationMessage)
            .where(
                ConversationMessage.source == SOURCE_TEACHING,
                ConversationMessage.conversationId == conversation_id,
                ConversationMessage.userId == student_id,
            )
            .order_by(
                ConversationMessage.createTime.asc(),
                ConversationMessage.messageId.asc(),
            )
        )
        rows, total = paginate_query(
            self._session, statement, page=page, page_size=page_size
        )
        return [self._to_record(row) for row in rows], total

    def list_recent(
        self, conversation_id: str, student_id: str, *, limit: int
    ) -> list[MessageRecord]:
        """从尾部取最近 N 条，返回时翻回时间正序。

        先 `desc + limit` 再 `reversed`，等价于「取最后 N 条」；
        直接 `asc + limit` 会拿到会话开头几条，追问时上下文就断了。
        """
        rows = self._session.scalars(
            select(ConversationMessage)
            .where(
                ConversationMessage.source == SOURCE_TEACHING,
                ConversationMessage.conversationId == conversation_id,
                ConversationMessage.userId == student_id,
            )
            .order_by(
                ConversationMessage.createTime.desc(),
                ConversationMessage.messageId.desc(),
            )
            .limit(limit)
        ).all()
        return [self._to_record(row) for row in reversed(rows)]

    def delete_conversation(self, conversation_id: str, student_id: str) -> int:
        result = self._session.execute(
            delete(ConversationMessage).where(
                ConversationMessage.source == SOURCE_TEACHING,
                ConversationMessage.conversationId == conversation_id,
                ConversationMessage.userId == student_id,
            )
        )
        self._session.commit()
        return int(result.rowcount or 0)

    # ---- 内部 ----
    @staticmethod
    def _to_record(row: ConversationMessage) -> MessageRecord:
        return MessageRecord(
            message_id=row.messageId,
            conversation_id=row.conversationId,
            student_id=row.userId or "",
            role=row.role,
            message=row.message,
            create_time=row.createTime,
            sources=row.sources,
        )
