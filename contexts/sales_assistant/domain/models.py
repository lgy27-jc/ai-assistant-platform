"""售前咨询的值对象。传输和适配器都使用稳定的目录 ID。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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


class ChatTurn(Value):
    conversationId: str
    userId: str
    message: str
    direction: str | None = None
    job: str | None = None
    # 本地联调扩展，正式接口字段由组长确认。
    clientMessageId: str | None = None
    selection: Selection | None = None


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
    faqSources: tuple[str, ...] = ()


class Focus(Value):
    directionId: str | None = None
    direction: str | None = None
    jobId: str | None = None
    job: str | None = None
    courseId: str | None = None
    courseTitle: str | None = None
    goal: str | None = None
    lastTableId: str | None = None
    invitedJobId: str | None = None
    invitedCourseIds: tuple[str, ...] = ()
    contactCaptured: bool = False
    declinedContact: bool = False
    faqTopic: str | None = None
    unresolved: tuple[str, ...] = ()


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


class LeadView(Value):
    leadId: str
    status: str
    assigneeId: str | None
    maskedPhone: str | None


class TouchView(Value):
    conversationId: str
    clientMessageId: str
    directionId: str | None
    jobId: str | None
    direction: str | None
    job: str | None
    courseId: str | None
    wechatConflict: bool
    createdAt: datetime
