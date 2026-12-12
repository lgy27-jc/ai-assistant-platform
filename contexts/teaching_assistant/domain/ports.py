"""领域端口：应用层只依赖这两个 Protocol，具体实现放在 infrastructure。

这样做的实际好处：单元测试可以注入内存实现，不必起向量库和数据库；
将来把「向量检索」换成「向量 + 关键词混合检索」时，只改 infrastructure。
"""

from typing import Protocol, runtime_checkable

from .models import (
    ConversationPage,
    MessageRecord,
    RetrievedChunk,
)


@runtime_checkable
class ChunkRetrieverPort(Protocol):
    """课件切片检索。"""

    def search(
        self, query: str, *, top_k: int, score_threshold: float
    ) -> list[RetrievedChunk]:
        """返回按相似度降序、且分数不低于阈值的切片。"""
        ...


@runtime_checkable
class ConversationRepositoryPort(Protocol):
    """助教会话记录仓储（读写 `conversation_message`）。"""

    def append(self, messages: list[MessageRecord]) -> None:
        """按顺序写入若干消息（一次 ask 写 user + assistant 两条）。"""
        ...

    def list_conversations(
        self, student_id: str, *, page: int, page_size: int
    ) -> ConversationPage:
        """按学员分页列出会话，最近更新的在前。"""
        ...

    def list_messages(
        self, conversation_id: str, student_id: str, *, page: int, page_size: int
    ) -> tuple[list[MessageRecord], int]:
        """按会话分页列出消息（时间正序），并返回总数。

        会话不存在或不属于该学员时返回 `([], 0)`，由应用层决定抛什么错。
        """
        ...

    def list_recent(
        self, conversation_id: str, student_id: str, *, limit: int
    ) -> list[MessageRecord]:
        """取该会话**最近**的若干条消息，按时间正序返回。

        与 `list_messages` 的区别是「从尾部取」：多轮上下文只关心最后几轮，
        翻到第 1 页去拿开头反而拿不到刚才聊的内容。
        会话不存在或不属于该学员时返回 `[]`。
        """
        ...

    def delete_conversation(self, conversation_id: str, student_id: str) -> int:
        """删除该学员的整个会话，返回删除的消息条数（0 表示不存在）。"""
        ...

    def owner_of(self, conversation_id: str) -> str | None:
        """返回该会话的归属学员 ID；会话不存在时返回 `None`。

        与其它读取方法的关键区别：**不过滤 `student_id`**。
        `ask` 写入前要区分「会话不存在」（按新会话处理）和「存在但属于别人」
        （404，不写消息），带归属过滤的查询会把这两种情况都压成「查无数据」，
        从而把 A 的消息写进 B 的 conversationId。
        """
        ...
