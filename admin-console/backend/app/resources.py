"""后台可管理的资源定义（字段、筛选、排序、关联校验）。

前端通过 /admin-api/meta 获取这些定义，动态渲染列表、筛选和表单，
因此新增一张表时通常只需要在这里补一个 Resource。
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dataclass_field
from typing import Any


class _Now:
    """默认值标记：创建时用当前 UTC 时间填充。"""

    def __repr__(self) -> str:  # pragma: no cover
        return "NOW"


NOW = _Now()
UNSET: Any = object()


@dataclass(frozen=True)
class Field:
    key: str
    column: str
    label: str
    type: str = "text"
    required: bool = False
    readonly: bool = False
    hidden: bool = False
    in_list: bool = True
    options: tuple[dict[str, str], ...] = ()
    options_from: dict[str, Any] | None = None
    default: Any = UNSET
    help: str = ""
    width: int | None = None
    rows: int = 4


@dataclass(frozen=True)
class Filter:
    key: str
    label: str
    type: str = "text"  # text | select | boolean
    columns: tuple[str, ...] = ()  # text/keyword 模式：LIKE 匹配的列
    column: str | None = None  # select/boolean 模式：等值匹配的列
    options: tuple[dict[str, str], ...] = ()
    options_from: dict[str, Any] | None = None


@dataclass(frozen=True)
class Ref:
    """删除主记录前需要检查的关联表。"""

    table: str
    column: str
    label: str
    json_list: bool = False


@dataclass(frozen=True)
class Resource:
    key: str
    table: str
    title: str
    group: str
    pk_field: str
    pk_column: str
    id_prefix: str
    fields: tuple[Field, ...] = dataclass_field(default_factory=tuple)
    filters: tuple[Filter, ...] = dataclass_field(default_factory=tuple)
    order_by: tuple[tuple[str, str], ...] = dataclass_field(default_factory=tuple)
    lookup_fields: tuple[str, ...] = dataclass_field(default_factory=tuple)
    refs: tuple[Ref, ...] = dataclass_field(default_factory=tuple)
    touch_field: str | None = None
    # 分组展示：同一取值的记录在列表中合并为一组（值为字段 key）
    group_by: str | None = None

    def get_field(self, key: str) -> Field | None:
        for item in self.fields:
            if item.key == key:
                return item
        return None


def opt(label: str, value: str) -> dict[str, str]:
    return {"label": label, "value": value}


def from_res(resource: str, *label_fields: str) -> dict[str, Any]:
    return {"resource": resource, "labelFields": list(label_fields)}


SESSION_TYPE_OPTIONS = (opt("练习", "practice"), opt("章节考试", "chapter_exam"))
SESSION_STATUS_OPTIONS = (
    opt("进行中", "in_progress"),
    opt("提交中", "submitting"),
    opt("已提交", "submitted"),
)
QUESTION_TYPE_OPTIONS = (
    opt("多选", "indefinite"),
    opt("论述", "essay"),
    opt("代码填空", "code"),
    opt("情境", "scenario"),
)
GRADING_STATUS_OPTIONS = (
    opt("自动判分", "auto"),
    opt("转人工", "manual"),
    opt("批改失败", "failed"),
)
LEAD_STATUS_OPTIONS = (
    opt("新线索", "new"),
    opt("已关闭", "closed"),
    opt("已结束", "ended"),
    opt("跟进结束", "follow_up_ended"),
)


COURSES = Resource(
    key="courses",
    table="course",
    title="课程管理",
    group="教学内容",
    pk_field="courseId",
    pk_column="course_id",
    id_prefix="c_",
    fields=(
        Field("courseId", "course_id", "课程 ID", width=180),
        Field("title", "title", "课程名称", required=True, width=220),
        Field("direction", "direction", "方向", width=120),
        Field("job", "job", "岗位", width=140),
        Field("durationMinutes", "duration_minutes", "总时长(分钟)", type="number", width=120),
        Field("sortOrder", "sort_order", "排序", type="number", default=0, width=90),
        Field("coverUrl", "cover_url", "封面地址", in_list=False),
        Field("description", "description", "课程描述", type="longtext", in_list=False, rows=6),
        Field("syncedAt", "synced_at", "同步时间", type="datetime", readonly=True, width=170),
    ),
    filters=(
        Filter("keyword", "关键词", columns=("title", "course_id", "description")),
        Filter("direction", "方向", columns=("direction",)),
        Filter("job", "岗位", columns=("job",)),
    ),
    order_by=(("sort_order", "asc"), ("course_id", "asc")),
    lookup_fields=("title", "courseId"),
    refs=(
        Ref("chapter", "course_id", "章节"),
        Ref("video", "course_id", "视频"),
        Ref("student_course", "course_id", "选课记录"),
        Ref("practice_session", "course_id", "练习会话"),
    ),
)

CHAPTERS = Resource(
    key="chapters",
    table="chapter",
    title="章节管理",
    group="教学内容",
    pk_field="chapterId",
    pk_column="chapter_id",
    id_prefix="ch_",
    fields=(
        Field("chapterId", "chapter_id", "章节 ID", width=180),
        Field("courseId", "course_id", "所属课程", type="select", options_from=from_res("courses", "title", "courseId"), width=220),
        Field("title", "title", "章节标题", required=True, width=220),
        Field("documentId", "document_id", "文档 ID", in_list=False),
        Field("sortOrder", "sort_order", "排序", type="number", default=0, width=90),
        Field("contentMd", "content_md", "章节内容 (Markdown)", type="longtext", in_list=False, rows=12),
        Field("syncedAt", "synced_at", "同步时间", type="datetime", readonly=True, width=170),
    ),
    filters=(
        Filter("keyword", "关键词", columns=("title", "chapter_id", "document_id")),
        Filter("courseId", "所属课程", type="select", column="course_id", options_from=from_res("courses", "title")),
    ),
    order_by=(("sort_order", "asc"), ("chapter_id", "asc")),
    lookup_fields=("title", "chapterId"),
    refs=(
        Ref("video", "chapter_id", "视频"),
        Ref("video_annotation", "chapter_id", "视频标注"),
        Ref("student_video_progress", "chapter_id", "学习进度"),
        Ref("practice_session", "chapter_id", "练习会话"),
    ),
)

VIDEOS = Resource(
    key="videos",
    table="video",
    title="视频管理",
    group="教学内容",
    pk_field="videoId",
    pk_column="video_id",
    id_prefix="v_",
    fields=(
        Field("videoId", "video_id", "视频 ID", width=180),
        Field("courseId", "course_id", "所属课程", type="select", options_from=from_res("courses", "title"), width=200),
        Field("chapterId", "chapter_id", "所属章节", type="select", options_from=from_res("chapters", "title"), width=200),
        Field("title", "title", "视频标题", required=True, width=220),
        Field("durationSeconds", "duration_seconds", "时长(秒)", type="number", default=0, width=110),
        Field("sortOrder", "sort_order", "排序", type="number", default=0, width=90),
        Field("mp4Url", "mp4_url", "视频地址", in_list=False),
        Field("summary", "summary", "视频摘要", type="longtext", in_list=False, rows=4),
        Field("contentMd", "content_md", "视频内容 (Markdown)", type="longtext", in_list=False, rows=10),
        Field("syncedAt", "synced_at", "同步时间", type="datetime", readonly=True, width=170),
    ),
    filters=(
        Filter("keyword", "关键词", columns=("title", "video_id")),
        Filter("courseId", "所属课程", type="select", column="course_id", options_from=from_res("courses", "title")),
        Filter("chapterId", "所属章节", type="select", column="chapter_id", options_from=from_res("chapters", "title")),
    ),
    order_by=(("course_id", "asc"), ("chapter_id", "asc"), ("sort_order", "asc"), ("video_id", "asc")),
    lookup_fields=("title", "videoId"),
    refs=(
        Ref("video_annotation", "video_id", "视频标注"),
        Ref("student_video_progress", "video_id", "学习进度"),
        Ref("practice_question", "video_id", "题目"),
        Ref("practice_session", "video_ids", "练习会话（视频列表）", json_list=True),
    ),
)

VIDEO_ANNOTATIONS = Resource(
    key="video_annotations",
    table="video_annotation",
    title="视频标注",
    group="教学内容",
    pk_field="annotationId",
    pk_column="annotation_id",
    id_prefix="ann_",
    fields=(
        Field("annotationId", "annotation_id", "标注 ID", width=180),
        Field("videoId", "video_id", "所属视频", type="select", required=True, options_from=from_res("videos", "title"), width=220),
        Field("chapterId", "chapter_id", "所属章节", type="select", options_from=from_res("chapters", "title"), width=200),
        Field("startSentence", "start_sentence", "起始句", in_list=False),
        Field("endSentence", "end_sentence", "结束句", in_list=False),
        Field("fallbackStart", "fallback_start", "兜底起始", in_list=False),
        Field("fallbackEnd", "fallback_end", "兜底结束", in_list=False),
        Field("syncedAt", "synced_at", "同步时间", type="datetime", readonly=True, width=170),
    ),
    filters=(
        Filter("videoId", "所属视频", type="select", column="video_id", options_from=from_res("videos", "title")),
        Filter("chapterId", "所属章节", type="select", column="chapter_id", options_from=from_res("chapters", "title")),
    ),
    order_by=(("annotation_id", "asc"),),
    lookup_fields=("annotationId", "videoId"),
)

STUDENTS = Resource(
    key="students",
    table="student",
    title="学员管理",
    group="学员与学习",
    pk_field="studentId",
    pk_column="student_id",
    id_prefix="stu_",
    fields=(
        Field("studentId", "student_id", "学员 ID", width=180),
        Field("name", "name", "姓名", width=160),
        Field("isVip", "is_vip", "VIP 学员", type="switch", default=False, width=100),
        Field("syncedAt", "synced_at", "同步时间", type="datetime", readonly=True, width=170),
    ),
    filters=(
        Filter("keyword", "关键词", columns=("name", "student_id")),
        Filter("isVip", "是否 VIP", type="boolean", column="is_vip"),
    ),
    order_by=(("student_id", "asc"),),
    lookup_fields=("name", "studentId"),
    refs=(
        Ref("student_course", "student_id", "选课记录"),
        Ref("student_video_progress", "student_id", "学习进度"),
        Ref("practice_session", "student_id", "练习会话"),
        Ref("practice_answer", "student_id", "答题记录"),
    ),
)

STUDENT_COURSES = Resource(
    key="student_courses",
    table="student_course",
    title="选课记录",
    group="学员与学习",
    pk_field="id",
    pk_column="id",
    id_prefix="sc_",
    fields=(
        Field("id", "id", "记录 ID", width=180),
        Field("studentId", "student_id", "学员", type="select", required=True, options_from=from_res("students", "name", "studentId"), width=200),
        Field("courseId", "course_id", "课程", type="select", required=True, options_from=from_res("courses", "title"), width=220),
        Field("purchasedAt", "purchased_at", "购买时间", type="datetime", width=170),
        Field("syncedAt", "synced_at", "同步时间", type="datetime", readonly=True, width=170),
    ),
    filters=(
        Filter("studentId", "学员", type="select", column="student_id", options_from=from_res("students", "name", "studentId")),
        Filter("courseId", "课程", type="select", column="course_id", options_from=from_res("courses", "title")),
    ),
    order_by=(("purchased_at", "desc"), ("id", "asc")),
    lookup_fields=("id", "studentId", "courseId"),
)

VIDEO_PROGRESS = Resource(
    key="video_progress",
    table="student_video_progress",
    title="学习进度",
    group="学员与学习",
    pk_field="id",
    pk_column="id",
    id_prefix="svp_",
    fields=(
        Field("id", "id", "记录 ID", width=180),
        Field("studentId", "student_id", "学员", type="select", required=True, options_from=from_res("students", "name", "studentId"), width=200),
        Field("videoId", "video_id", "视频", type="select", required=True, options_from=from_res("videos", "title"), width=220),
        Field("chapterId", "chapter_id", "章节", type="select", options_from=from_res("chapters", "title"), width=200),
        Field("completedAt", "completed_at", "完成时间", type="datetime", width=170),
        Field("syncedAt", "synced_at", "同步时间", type="datetime", readonly=True, width=170),
    ),
    filters=(
        Filter("studentId", "学员", type="select", column="student_id", options_from=from_res("students", "name", "studentId")),
        Filter("videoId", "视频", type="select", column="video_id", options_from=from_res("videos", "title")),
        Filter("chapterId", "章节", type="select", column="chapter_id", options_from=from_res("chapters", "title")),
    ),
    order_by=(("completed_at", "desc"), ("id", "asc")),
    lookup_fields=("id", "studentId", "videoId"),
)

PRACTICE_SESSIONS = Resource(
    key="practice_sessions",
    table="practice_session",
    title="练习会话",
    group="学员与学习",
    pk_field="practiceId",
    pk_column="practice_id",
    id_prefix="pr_",
    fields=(
        Field("practiceId", "practice_id", "练习 ID", width=190),
        Field("studentId", "student_id", "学员", type="select", required=True, options_from=from_res("students", "name", "studentId"), width=180),
        Field("courseId", "course_id", "课程 ID", type="select", options_from=from_res("courses", "title"), in_list=False),
        Field("courseTitle", "course_title", "课程名称", width=200),
        Field("chapterId", "chapter_id", "章节", type="select", options_from=from_res("chapters", "title"), in_list=False),
        Field("sessionType", "session_type", "类型", type="select", required=True, options=SESSION_TYPE_OPTIONS, default="practice", width=110),
        Field("status", "status", "状态", type="select", required=True, options=SESSION_STATUS_OPTIONS, default="in_progress", width=110),
        Field("startedAt", "started_at", "开始时间", type="datetime", default=NOW, width=170),
        Field("submittedAt", "submitted_at", "提交时间", type="datetime", in_list=False),
        Field("videoIds", "video_ids", "视频 ID 列表", type="json", default=list, in_list=False, rows=4, help="JSON 数组，例如 [\"v1\", \"v2\"]"),
        Field("totalScore", "total_score", "总分", type="number", width=90),
        Field("fullScore", "full_score", "满分", type="number", in_list=False),
        Field("correctCount", "correct_count", "正确数", type="number", in_list=False),
        Field("questionCount", "question_count", "题目数", type="number", in_list=False),
        Field("submitStartedAt", "submit_started_at", "提交锁时间", type="datetime", readonly=True, hidden=True),
    ),
    filters=(
        Filter("keyword", "关键词", columns=("practice_id", "course_title")),
        Filter("studentId", "学员", type="select", column="student_id", options_from=from_res("students", "name", "studentId")),
        Filter("courseId", "课程", type="select", column="course_id", options_from=from_res("courses", "title")),
        Filter("status", "状态", type="select", column="status", options=SESSION_STATUS_OPTIONS),
        Filter("sessionType", "类型", type="select", column="session_type", options=SESSION_TYPE_OPTIONS),
    ),
    order_by=(("started_at", "desc"), ("practice_id", "desc")),
    lookup_fields=("practiceId", "courseTitle"),
    refs=(
        Ref("practice_question", "practice_id", "题目"),
        Ref("practice_answer", "practice_id", "答题记录"),
        Ref("practice_review", "practice_id", "批改回顾"),
    ),
)

PRACTICE_QUESTIONS = Resource(
    key="practice_questions",
    table="practice_question",
    title="题目管理",
    group="学员与学习",
    pk_field="questionId",
    pk_column="question_id",
    id_prefix="q_",
    fields=(
        Field("questionId", "question_id", "题目 ID", width=190),
        Field("practiceId", "practice_id", "所属练习", type="select", required=True, options_from=from_res("practice_sessions", "practiceId", "courseTitle"), width=220),
        Field("videoId", "video_id", "关联视频", type="select", options_from=from_res("videos", "title"), width=200),
        Field("questionType", "question_type", "题型", type="select", required=True, options=QUESTION_TYPE_OPTIONS, width=110),
        Field("points", "points", "分值", type="number", default=0, width=90),
        Field("status", "status", "状态", default="active", width=100),
        Field("content", "content", "题目内容 (JSON)", type="json", required=True, in_list=False, rows=10, help="JSON 对象，例如 {\"stem\": \"...\", \"options\": [...]}"),
        Field("referenceAnswer", "reference_answer", "参考答案 (JSON)", type="json", required=True, in_list=False, rows=6, help="JSON，例如 [0, 1] 或 \"参考答案文本\""),
        Field("explanation", "explanation", "解析", type="longtext", in_list=False, rows=5),
        Field("createdAt", "created_at", "创建时间", type="datetime", default=NOW, width=170),
    ),
    filters=(
        Filter("keyword", "关键词", columns=("question_id",)),
        Filter("practiceId", "所属练习", type="select", column="practice_id", options_from=from_res("practice_sessions", "practiceId", "courseTitle")),
        Filter("questionType", "题型", type="select", column="question_type", options=QUESTION_TYPE_OPTIONS),
        Filter("status", "状态", column="status"),
    ),
    order_by=(("created_at", "desc"), ("question_id", "asc")),
    lookup_fields=("questionId", "questionType"),
    group_by="practiceId",
    refs=(
        Ref("practice_answer", "question_id", "答题记录"),
        Ref("practice_review", "question_id", "批改回顾"),
    ),
)

PRACTICE_ANSWERS = Resource(
    key="practice_answers",
    table="practice_answer",
    title="答题记录",
    group="学员与学习",
    pk_field="answerId",
    pk_column="answer_id",
    id_prefix="a_",
    fields=(
        Field("answerId", "answer_id", "作答 ID", width=190),
        Field("practiceId", "practice_id", "所属练习", type="select", required=True, options_from=from_res("practice_sessions", "practiceId", "courseTitle"), width=200),
        Field("questionId", "question_id", "题目", type="select", required=True, options_from=from_res("practice_questions", "questionId", "questionType"), width=200),
        Field("studentId", "student_id", "学员", type="select", required=True, options_from=from_res("students", "name", "studentId"), width=160),
        Field("isCorrect", "is_correct", "判对", type="switch", default=False, width=90),
        Field("score", "score", "得分", type="number", width=90),
        Field("maxScore", "max_score", "满分", type="number", width=90),
        Field("gradingStatus", "grading_status", "批改状态", type="select", default="auto", options=GRADING_STATUS_OPTIONS, width=110),
        Field("answeredAt", "answered_at", "作答时间", type="datetime", default=NOW, width=170),
        Field("answerContent", "answer_content", "作答内容 (JSON)", type="json", required=True, in_list=False, rows=6, help="JSON，例如 [0, 2] 或 \"文本作答\""),
        Field("feedback", "feedback", "批改反馈", type="longtext", in_list=False, rows=5),
        Field("rubricResult", "rubric_result", "逐项批改证据 (JSON)", type="json", in_list=False, rows=8, help="原项目内部审计记录：规则版本、模型尝试与逐项裁决；旧库无该列时自动忽略"),
    ),
    filters=(
        Filter("practiceId", "所属练习", type="select", column="practice_id", options_from=from_res("practice_sessions", "practiceId", "courseTitle")),
        Filter("studentId", "学员", type="select", column="student_id", options_from=from_res("students", "name", "studentId")),
        Filter("gradingStatus", "批改状态", type="select", column="grading_status", options=GRADING_STATUS_OPTIONS),
        Filter("isCorrect", "是否判对", type="boolean", column="is_correct"),
    ),
    order_by=(("answered_at", "desc"), ("answer_id", "asc")),
    lookup_fields=("answerId", "practiceId"),
    group_by="practiceId",
    refs=(Ref("practice_review", "answer_id", "批改回顾"),),
)

PRACTICE_REVIEWS = Resource(
    key="practice_reviews",
    table="practice_review",
    title="批改回顾",
    group="学员与学习",
    pk_field="reviewId",
    pk_column="review_id",
    id_prefix="rv_",
    fields=(
        Field("reviewId", "review_id", "回顾 ID", width=190),
        Field("operationId", "operation_id", "操作 ID", required=True, in_list=False),
        Field("answerId", "answer_id", "作答 ID", type="select", required=True, options_from=from_res("practice_answers", "answerId", "practiceId"), width=190),
        Field("practiceId", "practice_id", "练习 ID", type="select", required=True, options_from=from_res("practice_sessions", "practiceId", "courseTitle"), in_list=False),
        Field("questionId", "question_id", "题目 ID", type="select", required=True, options_from=from_res("practice_questions", "questionId", "questionType"), in_list=False),
        Field("reviewer", "reviewer", "批改人", required=True, width=120),
        Field("hostUser", "host_user", "主机用户", required=True, in_list=False),
        Field("scoreBefore", "score_before", "改前分数", type="number", width=100),
        Field("scoreAfter", "score_after", "改后分数", type="number", required=True, width=100),
        Field("statusBefore", "status_before", "改前状态", type="select", required=True, options=GRADING_STATUS_OPTIONS, in_list=False),
        Field("statusAfter", "status_after", "改后状态", type="select", required=True, options=GRADING_STATUS_OPTIONS, in_list=False),
        Field("reviewedAt", "reviewed_at", "批改时间", type="datetime", default=NOW, width=170),
        Field("reason", "reason", "改分原因", type="longtext", required=True, in_list=False, rows=5),
    ),
    filters=(
        Filter("keyword", "关键词", columns=("review_id", "operation_id", "reviewer")),
        Filter("practiceId", "练习 ID", type="select", column="practice_id", options_from=from_res("practice_sessions", "practiceId", "courseTitle")),
        Filter("answerId", "作答 ID", type="select", column="answer_id", options_from=from_res("practice_answers", "answerId", "practiceId")),
    ),
    order_by=(("reviewed_at", "desc"), ("review_id", "asc")),
    lookup_fields=("reviewId", "operationId"),
)

LEADS = Resource(
    key="leads",
    table="lead",
    title="线索管理",
    group="售前与线索",
    pk_field="leadId",
    pk_column="lead_id",
    id_prefix="lead_",
    fields=(
        Field("leadId", "lead_id", "线索 ID", width=190),
        Field("name", "name", "姓名", width=120),
        Field("phone", "phone", "手机号", width=140),
        Field("wechat", "wechat", "微信", width=140),
        Field("direction", "direction", "方向", width=120),
        Field("job", "job", "岗位", width=140),
        Field("status", "status", "状态", type="select", options=LEAD_STATUS_OPTIONS, default="new", width=120),
        Field("source", "source", "来源", default="sales", width=100),
        Field("conversationId", "conversation_id", "会话 ID", in_list=False),
        Field("vipReported", "vip_reported", "VIP 上报", type="switch", default=False, in_list=False),
        Field("createdAt", "created_at", "创建时间", type="datetime", default=NOW, in_list=False),
        Field("updatedAt", "updated_at", "更新时间", type="datetime", default=NOW, width=170),
        Field("remark", "remark", "备注", type="longtext", in_list=False, rows=5),
    ),
    filters=(
        Filter("keyword", "关键词", columns=("name", "phone", "wechat", "lead_id")),
        Filter("status", "状态", type="select", column="status", options=LEAD_STATUS_OPTIONS),
        Filter("direction", "方向", columns=("direction",)),
        Filter("source", "来源", columns=("source",)),
    ),
    order_by=(("updated_at", "desc"), ("lead_id", "asc")),
    lookup_fields=("name", "phone", "leadId"),
    touch_field="updated_at",
)

CONVERSATION_MESSAGES = Resource(
    key="conversation_messages",
    table="conversation_message",
    title="会话记录",
    group="售前与线索",
    pk_field="messageId",
    pk_column="message_id",
    id_prefix="msg_",
    fields=(
        Field("messageId", "message_id", "消息 ID", width=190),
        Field("conversationId", "conversation_id", "会话 ID", required=True, width=200),
        Field("userId", "user_id", "用户 ID", width=160),
        Field("role", "role", "角色", type="select", required=True, options=(opt("用户", "user"), opt("助手", "assistant")), width=100),
        Field("source", "source", "来源", type="select", required=True, options=(opt("售前", "sales"), opt("助教", "teaching")), width=100),
        Field("createTime", "create_time", "时间", type="datetime", default=NOW, width=170),
        Field("message", "message", "消息内容", type="longtext", required=True, in_list=False, rows=8),
        Field("sources", "sources", "溯源结果 (JSON)", type="json", in_list=False, rows=4, help="JSON 数组，可为空"),
        Field("meta", "metadata", "上下文 (JSON)", type="json", in_list=False, rows=4, help="JSON 对象，可为空"),
    ),
    filters=(
        Filter("keyword", "关键词", columns=("message", "conversation_id", "user_id")),
        Filter("source", "来源", type="select", column="source", options=(opt("售前", "sales"), opt("助教", "teaching"))),
        Filter("role", "角色", type="select", column="role", options=(opt("用户", "user"), opt("助手", "assistant"))),
        Filter("conversationId", "会话 ID", columns=("conversation_id",)),
    ),
    order_by=(("create_time", "desc"), ("message_id", "asc")),
    lookup_fields=("conversationId", "userId"),
    group_by="conversationId",
)


RESOURCES: tuple[Resource, ...] = (
    COURSES,
    CHAPTERS,
    VIDEOS,
    VIDEO_ANNOTATIONS,
    STUDENTS,
    STUDENT_COURSES,
    VIDEO_PROGRESS,
    PRACTICE_SESSIONS,
    PRACTICE_QUESTIONS,
    PRACTICE_ANSWERS,
    PRACTICE_REVIEWS,
    LEADS,
    CONVERSATION_MESSAGES,
)

RESOURCE_MAP: dict[str, Resource] = {item.key: item for item in RESOURCES}


def _field_meta(item: Field) -> dict[str, Any]:
    data: dict[str, Any] = {
        "key": item.key,
        "column": item.column,
        "label": item.label,
        "type": item.type,
        "required": item.required,
        "readonly": item.readonly,
        "hidden": item.hidden,
        "inList": item.in_list,
        "options": list(item.options),
        "help": item.help,
        "rows": item.rows,
    }
    if item.options_from:
        data["optionsFrom"] = item.options_from
    if item.width:
        data["width"] = item.width
    if item.default is not UNSET:
        if item.default is NOW:
            data["default"] = None
            data["defaultMode"] = "now"
        elif callable(item.default):
            data["default"] = item.default()
        else:
            data["default"] = item.default
    return data


def _filter_meta(item: Filter) -> dict[str, Any]:
    data: dict[str, Any] = {
        "key": item.key,
        "label": item.label,
        "type": item.type,
        "columns": list(item.columns),
        "column": item.column,
        "options": list(item.options),
    }
    if item.options_from:
        data["optionsFrom"] = item.options_from
    return data


def resource_meta(item: Resource) -> dict[str, Any]:
    return {
        "key": item.key,
        "table": item.table,
        "title": item.title,
        "group": item.group,
        "pk": item.pk_field,
        "pkColumn": item.pk_column,
        "idPrefix": item.id_prefix,
        "groupBy": item.group_by,
        "fields": [_field_meta(field) for field in item.fields],
        "filters": [_filter_meta(flt) for flt in item.filters],
        "orderBy": [{"column": column, "direction": direction} for column, direction in item.order_by],
    }


def all_meta() -> dict[str, Any]:
    groups: list[dict[str, Any]] = []
    for item in RESOURCES:
        if not groups or groups[-1]["name"] != item.group:
            groups.append({"name": item.group, "resources": []})
        groups[-1]["resources"].append(item.key)
    return {
        "resources": [resource_meta(item) for item in RESOURCES],
        "groups": groups,
        "lookups": [
            {
                "resource": item.key,
                "labelFields": list(item.lookup_fields),
            }
            for item in RESOURCES
        ],
    }
