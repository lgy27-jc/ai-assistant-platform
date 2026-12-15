"""咨询、历史存储和销售跟进的端口。"""

from typing import Protocol

from contexts.sales_assistant.domain.models import (
    CatalogCourses,
    ChatResult,
    ChatTurn,
    ChoiceTable,
    Contact,
    Conversation,
    CourseTree,
    Direction,
    FaqEntry,
    Focus,
    HistoryMessage,
    Job,
    LeadView,
    TouchView,
)


class Catalog(Protocol):
    def known_tree(self) -> CourseTree:
        """只读缓存或随项目分发的分类快照，供意图识别使用。"""
        ...

    def load_tree(self) -> tuple[CourseTree, bool]: ...

    def courses(
        self, direction: Direction, job: Job, *, use_local: bool = False
    ) -> CatalogCourses: ...

    def lookup(self, query: str | None, *, by_id: bool = False) -> CatalogCourses:
        """不带分类限制查询公开课。None 列出全部，快照选择只允许精确 ID。"""
        ...


class FaqSearch(Protocol):
    def search(self, query: str) -> tuple[FaqEntry, ...]: ...


class ConversationRepository(Protocol):
    def version(self, conversation_id: str, user_id: str) -> int: ...

    def load(
        self, conversation_id: str, user_id: str, *, history_turns: int = 1
    ) -> Conversation: ...

    def table(self, conversation_id: str, user_id: str, table_id: str) -> ChoiceTable | None: ...

    def replay(self, turn: ChatTurn) -> ChatResult | None: ...

    def save(
        self,
        *,
        turn: ChatTurn,
        before: Conversation,
        focus: Focus,
        user_text: str,
        result: ChatResult,
        contact: Contact | None = None,
    ) -> ChatResult: ...


class SalesLeadRepository(Protocol):
    def get_lead(self, lead_id: str, actor_id: str, *, admin: bool = False) -> LeadView: ...

    def touches(
        self, lead_id: str, actor_id: str, *, admin: bool = False
    ) -> tuple[TouchView, ...]: ...

    def lead_history(
        self, lead_id: str, actor_id: str, *, admin: bool = False
    ) -> tuple[HistoryMessage, ...]: ...

    def close_lead(self, lead_id: str, actor_id: str, *, admin: bool = False) -> None: ...

    def transfer(
        self, lead_id: str, assignee_id: str, actor_id: str, *, admin: bool = False
    ) -> None: ...
