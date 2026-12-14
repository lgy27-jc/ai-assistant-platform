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
        # 该函数内部走 `session.scalars(statement)`，只适配 `select(Model)` 单实体；
        # 这里是 会话 ID + max(createTime) + count() 的多列聚合，用它只会返回第一列，
        # `last_time` 和 `message_count` 会被静默丢掉。
        # 这一点已由公共层在 `shared/infrastructure/web/pagination.py` 的文档中确认：
        # 「聚合/多列分页请在调用方手写 offset/limit，不要依赖本函数」。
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
        # 列表标题要的是「学生第一个问题」，不是最后一条答案——答案动辄几百字，
        # 单行容器里显示不全，还会被屏幕阅读器整段念出来。
        # 按时间正序取每个会话的第一条 user 消息；会话里还没有 user 消息时留空。
        messages = self._session.scalars(
            select(ConversationMessage)
            .where(ConversationMessage.conversationId.in_(conversation_ids), *filters)
            .order_by(
                ConversationMessage.createTime.asc(),
                ConversationMessage.messageId.asc(),
            )
        ).all()

        first_question: dict[str, str] = {}
        for message in messages:
            if message.role != "user":
                continue
            first_question.setdefault(message.conversationId, message.message)

        items = [
            ConversationSummary(
                conversation_id=row[0],
                last_message=first_question.get(row[0], ""),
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

    def owner_of(self, conversation_id: str) -> str | None:
        """按 `conversationId` 查归属学员，**故意不过滤 `userId`**。

        取该会话最早一条消息的 `userId`：同一会话的消息必然属于同一学员
        （写入前已校验归属），取任意一条都等价，取最早是为了结果稳定。
        返回 `None` 表示这个会话 ID 从未被写入过。
        """
        owner = self._session.scalar(
            select(ConversationMessage.userId)
            .where(
                ConversationMessage.source == SOURCE_TEACHING,
                ConversationMessage.conversationId == conversation_id,
            )
            .order_by(
                ConversationMessage.createTime.asc(),
                ConversationMessage.messageId.asc(),
            )
            .limit(1)
        )
        return owner or None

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
