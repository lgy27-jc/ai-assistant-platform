"""售前咨询的值对象。传输和适配器都使用稳定的目录 ID。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Intent = Literal["direction_guide", "course_intro", "enrollment_faq", "study_faq", "lead_capture"]
ItemKind = Literal["direction", "job", "course"]


class Value(BaseModel):
    model_config = ConfigDict(frozen=True)


class Job(Value):
    id: str
    name: str
    courseIds: tuple[str, ...] = ()


class Direction(Value):
    id: str
    name: str
    jobs: tuple[Job, ...] = ()


class CourseTree(Value):
    directions: tuple[Direction, ...]

    def direction(self, item_id: str | None) -> Direction | None:
        return next((item for item in self.directions if item.id == item_id), None)

    def job(self, item_id: str | None) -> tuple[Direction, Job] | None:
        for direction in self.directions:
            for job in direction.jobs:
                if job.id == item_id:
                    return direction, job
        return None


class CourseInfo(Value):
    courseId: str
    title: str
    durationMinutes: int | None = None
    description: str | None = None
    coverUrl: str | None = None


class CatalogCourses(Value):
    items: tuple[CourseInfo, ...] = ()
    degraded: bool = False


class FaqEntry(Value):
    question: str
    answer: str
    title: str
    version: str


class Selection(Value):
    tableId: str
    itemId: str


class TableRow(Value):
    number: int
    itemId: str
    name: str
    description: str | None = None


class ChoiceTable(Value):
    tableId: str
    kind: ItemKind
    rows: tuple[TableRow, ...]
    directionId: str | None = None
    jobId: str | None = None


class LeadForm(Value):
    """访客主动填写的联系方式，仅用于留资，不进入问答上下文。"""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    name: str | None = Field(None, max_length=64, pattern=r"^\p{L}[\p{L} ·.'’-]*$", repr=False)
    phone: str | None = Field(None, max_length=32, repr=False)
    wechat: str | None = Field(None, pattern=r"^[A-Za-z][A-Za-z0-9_-]{5,19}$", repr=False)
    remark: str | None = Field(None, max_length=2000, repr=False)

    @field_validator("name", "phone", "wechat", "remark", mode="before")
    @classmethod
    def clean_fields(cls, value: object) -> object:
        from contexts.sales_assistant.domain.rules import clean_text

        return (clean_text(value) or None) if isinstance(value, str) else value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        from contexts.sales_assistant.domain.rules import form_phone

        return form_phone(value) if value else None

    @field_validator("wechat")
    @classmethod
    def normalize_wechat(cls, value: str | None) -> str | None:
        return value.lower() if value else None

    @model_validator(mode="after")
    def require_contact(self):
        if not self.phone and not self.wechat:
            raise ValueError("请至少填写手机号或微信号中的一项")
        return self

    def to_contact(self) -> "Contact":
        from contexts.sales_assistant.domain.rules import redact_remark

        remark = redact_remark(self.remark, self.wechat) if self.remark else None
        if remark and self.name:
            remark = remark.replace(self.name, "[称呼已隐藏]")
        return Contact(name=self.name, phone=self.phone, wechat=self.wechat, remark=remark)


class ChatTurn(Value):
    conversationId: str
    userId: str
    message: str
    direction: str | None = None
    job: str | None = None
    # 本地联调扩展，正式接口字段由组长确认。
    clientMessageId: str | None = None
    selection: Selection | None = None
    leadForm: LeadForm | None = Field(None, repr=False)


class ChatResult(Value):
    conversationId: str
    intent: Intent
    direction: str | None = None
    job: str | None = None
    courses: tuple[CourseInfo, ...] = ()
    answer: str
    leadCaptured: bool = False
    leadId: str | None = None
    # 本地联调扩展，正式接口字段由组长确认。
    table: ChoiceTable | None = None
    handoffAvailable: bool = False
    handoffRecorded: bool = False
    retryable: bool = False
    canLeaveContact: bool = False
    continueTableId: str | None = None
    faqSources: tuple[str, ...] = ()


class CategoryInterest(Value):
    """已确认无课的咨询意向。仅供留资或交接使用，不参与选课解析。"""

    directionId: str
    jobId: str
    job: str


class Focus(Value):
    directionId: str | None = None
    direction: str | None = None
    jobId: str | None = None
    job: str | None = None
    courseId: str | None = None
    courseTitle: str | None = None
    goal: str | None = None
    lastTableId: str | None = None
    emptyInterest: CategoryInterest | None = None
    invitedJobId: str | None = None
    invitedCourseIds: tuple[str, ...] = ()
    awaitingContact: bool = False
    contactCaptured: bool = False
    declinedContact: bool = False
    faqTopic: str | None = None
    unresolved: tuple[str, ...] = ()

    def for_contact(self) -> "Focus":
        saved = self.emptyInterest
        if saved and self.directionId == saved.directionId and not (self.jobId or self.courseId):
            return self.model_copy(update={"jobId": saved.jobId, "job": saved.job})
        return self


class HistoryMessage(Value):
    role: Literal["user", "assistant"]
    text: str
    table: ChoiceTable | None = Field(default=None, exclude=True)


class Conversation(Value):
    version: int = 0
    focus: Focus = Field(default_factory=Focus)
    history: tuple[HistoryMessage, ...] = ()


class Contact(Value):
    name: str | None = Field(default=None, repr=False)
    phone: str | None = Field(default=None, repr=False)
    wechat: str | None = Field(default=None, repr=False)
    remark: str | None = Field(default=None, repr=False)


class LeadView(Value):
    leadId: str
    status: str
    assigneeId: str | None
    maskedPhone: str | None
    remark: str | None = None


class TouchView(Value):
    conversationId: str
    clientMessageId: str
    directionId: str | None
    jobId: str | None
    direction: str | None
    job: str | None
    courseId: str | None
    wechatConflict: bool
    remark: str | None = None
    createdAt: datetime
