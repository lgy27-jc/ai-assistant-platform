"""智能助教的领域模型：课件切块、检索命中、溯源与问答结果。

本模块只依赖标准库，便于在测试里脱离数据库/向量库单独验证规则。
"""

from dataclasses import dataclass, field
from datetime import datetime

# 契约（docs/api-contract.md §2）规定的固定兜底文案，不要改成别的措辞：
# 前端与验收用例按这句话判断「未命中」。
FALLBACK_ANSWER = "暂时无法回答，建议看视频或转人工"

# 「学员个人数据」类问题（我买了哪些课 / 我的进度 / 我的成绩）的固定回答。
# 为什么要单独一条文案：助教只有课件检索与会话仓储两个端口（domain/ports.py），
# 没有任何学员账号、选课、成绩的数据通道。这类问题检索一定会落到课件里的示例数组
# （rag 课的 `courses = [...]`、`users = [...]`），模型照着念就会把招生项目、示例学员
# 当成用户自己的数据（2026-12-14 实测：「我有哪些课程」答出 9 个新加坡留学项目）。
# 所以既不检索也不调模型，直接说「查不到」并指到真正有数据的页面。
PERSONAL_DATA_ANSWER = (
    "助教只根据课件内容回答，查不到你的账号数据。"
    "已购课程请看「我的课程」页，学习进度和成绩请看「学情」页。"
)

# 会话记录归属哪个上下文（ConversationMessage.source）
SOURCE_TEACHING = "teaching"


@dataclass(frozen=True)
class Chunk:
    """一个课件切片。

    `heading_path` 是溯源定位的最小单位，例如 `Python 基础 > 变量与数据类型`。
    切片一旦带上它，检索命中的每一条都能反查回课件位置（需求 §7.3 溯源）。
    """

    text: str
    chapter_id: str
    chapter_title: str
    heading_path: str

    def metadata(self) -> dict[str, str]:
        """转成向量库 metadata（字段名与契约 sources 对齐）。"""
        return {
            "chapterId": self.chapter_id,
            "chapterTitle": self.chapter_title,
            "headingPath": self.heading_path,
        }


@dataclass(frozen=True)
class RetrievedChunk:
    """检索命中：切片 + 相似度分数。"""

    chunk: Chunk
    score: float


@dataclass(frozen=True)
class SourceRef:
    """返回给前端的溯源条目。"""

    chapter_id: str
    chapter_title: str
    heading_path: str
    score: float

    def to_dict(self) -> dict[str, object]:
        return {
            "chapterId": self.chapter_id,
            "chapterTitle": self.chapter_title,
            "headingPath": self.heading_path,
            "score": round(float(self.score), 4),
        }

    @classmethod
    def from_chunk(cls, hit: RetrievedChunk) -> "SourceRef":
        return cls(
            chapter_id=hit.chunk.chapter_id,
            chapter_title=hit.chunk.chapter_title,
            heading_path=hit.chunk.heading_path,
            score=hit.score,
        )


@dataclass(frozen=True)
class AnswerResult:
    """一次提问产生的结果：会话 ID + 回答正文 + 溯源条目。

    这里**不出现** `conversationId` 这类对外字段名 —— 那是接口层的职责。
    应用层只说「这次问答产生了什么」，路由层再翻译成契约里的 JSON。
    """

    conversation_id: str
    answer: str
    sources: list[SourceRef] = field(default_factory=list)


@dataclass(frozen=True)
class MessageRecord:
    """待落库的一条会话消息（领域对象，不含 ORM）。"""

    message_id: str
    conversation_id: str
    student_id: str
    role: str
    message: str
    create_time: datetime
    sources: list[dict[str, object]] | None = None


@dataclass(frozen=True)
class ConversationSummary:
    """会话列表项。

    `last_message` 沿用了旧字段名（对外契约 `lastMessage` 不变），但取的是
    **该会话第一条学员提问**，不是最后一条消息——列表标题显示答案既截不全
    也没意义。改名要动契约，这里只在仓储实现里注明。
    """

    conversation_id: str
    last_message: str
    message_count: int
    updated_at: datetime


@dataclass(frozen=True)
class ConversationPage:
    """会话列表的一页（与契约 `{items,total,page,pageSize}` 对应）。"""

    items: list[ConversationSummary] = field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20
