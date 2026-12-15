"""售前 API v1.4 请求字段。本地联调扩展，正式接口字段由组长确认。"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from contexts.sales_assistant.domain.models import ChatTurn, LeadForm, Selection

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class SelectionRequest(BaseModel):
    """本地联调扩展，正式接口字段由组长确认。"""

    tableId: Identifier
    itemId: Identifier


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", hide_input_in_errors=True)

    conversationId: Identifier
    userId: Identifier
    message: Message
    direction: Identifier | None = None
    job: Identifier | None = None
    # 本地联调扩展，旧客户端可以省略。正式接口字段由组长确认。
    clientMessageId: Identifier | None = None
    selection: SelectionRequest | None = None
    leadForm: LeadForm | None = Field(
        None, repr=False, description="主动留资时姓名必填，手机号或微信至少一项，不能同时提交选项。"
    )

    @model_validator(mode="after")
    def check_submission(self):
        if self.leadForm is not None:
            if self.selection is not None:
                raise ValueError("请分别提交联系方式和课程选择")
            if self.message != "提交联系方式":
                raise ValueError("留资表单的消息正文须为「提交联系方式」")
        return self

    def to_turn(self) -> ChatTurn:
        return ChatTurn(
            conversationId=self.conversationId,
            userId=self.userId,
            message=self.message,
            direction=self.direction,
            job=self.job,
            clientMessageId=self.clientMessageId,
            selection=Selection(**self.selection.model_dump()) if self.selection else None,
            leadForm=self.leadForm,
        )
