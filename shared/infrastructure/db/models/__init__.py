"""SQLAlchemy 模型汇总。导入本模块即可让 Base.metadata 感知全部表。"""

from shared.infrastructure.db.models.business import (
    ConversationMessage,
    Lead,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)
from shared.infrastructure.db.models.sync_cache import (
    Chapter,
    Course,
    Student,
    StudentCourse,
    StudentVideoProgress,
    Video,
    VideoAnnotation,
)

__all__ = [
    "Lead",
    "PracticeSession",
    "PracticeQuestion",
    "PracticeAnswer",
    "ConversationMessage",
    "Course",
    "Chapter",
    "Video",
    "VideoAnnotation",
    "Student",
    "StudentCourse",
    "StudentVideoProgress",
]
