"""接口层请求/响应模型（字段名与 `docs/api-contract.md` §2 严格一致）。"""

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    """`POST /teaching/ask` 请求体。"""

    conversationId: str | None = Field(
        default=None, max_length=64, description="会话 ID；不传则新建会话"
    )
    # 身份以登录 token 为准；这个字段只为兼容旧调用保留，传了必须与 token 一致。
    # `pattern` 挡纯空格：空白不能被当成"没传"而静默用 token 身份，前端 bug 会被藏住。
    studentId: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"\S",
        description="学员 ID（兼容旧调用）：须与登录身份一致，不传则取 token 身份",
    )
    question: str = Field(min_length=1, max_length=2000, description="学员问题")


class SourceItem(BaseModel):
    """溯源条目：前端据此展示「出自哪一章哪一节」。"""

    chapterId: str
    chapterTitle: str
    headingPath: str
    score: float


class AskData(BaseModel):
    conversationId: str
    answer: str
    sources: list[SourceItem]


class ConversationItem(BaseModel):
    conversationId: str
    lastMessage: str
    messageCount: int
    # 契约示例里这个时间必然存在（会话至少有一条消息）；声明成可空会让
    # 「忘了格式化」退化成静默 null，前端排不出序。
    updatedAt: str


class ConversationListData(BaseModel):
    items: list[ConversationItem]
    total: int
    page: int
    pageSize: int


class MessageItem(BaseModel):
    messageId: str
    role: str
    message: str
    sources: list[SourceItem] | None = None
    # 同上：库里 create_time 是 NOT NULL，对外必须带时区，不允许空。
    createTime: str


class MessageListData(BaseModel):
    items: list[MessageItem]
    total: int
    page: int
    pageSize: int


class DeleteData(BaseModel):
    conversationId: str
    deleted: bool
