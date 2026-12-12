"""售前 API v1.4 请求字段。本地联调扩展，正式接口字段由组长确认。"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from contexts.sales_assistant.domain.models import ChatTurn, Selection

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class SelectionRequest(BaseModel):
    """本地联调扩展，正式接口字段由组长确认。"""

    tableId: Identifier
    itemId: Identifier


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    conversationId: Identifier
    userId: Identifier
    message: Message
    direction: Identifier | None = None
    job: Identifier | None = None
    # 本地联调扩展，旧客户端可以省略。正式接口字段由组长确认。
    clientMessageId: Identifier | None = None
    selection: SelectionRequest | None = None

    def to_turn(self) -> ChatTurn:
        return ChatTurn(
            conversationId=self.conversationId,
            userId=self.userId,
            message=self.message,
            direction=self.direction,
            job=self.job,
            clientMessageId=self.clientMessageId,
            selection=Selection(**self.selection.model_dump()) if self.selection else None,
        )
