"""从外部课程系统同步的只读缓存表。

本系统只写入自己的 MySQL（不改动外部数据源）；这些表由同步任务写入，
业务上下文通过仓储读取。字段命名约定同 `business.py`：属性 camelCase、列 snake_case。

注意：FR-026 允许后台在**本系统**内编辑章节/视频内容，因此这里叫「同步缓存」而不是
「完全只读」——后台改的是本地副本。
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from shared.infrastructure.db.base import Base, LongText


class Course(Base):
    """课程。"""

    __tablename__ = "course"

    courseId: Mapped[str] = mapped_column("course_id", String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(128))
    direction: Mapped[str | None] = mapped_column(String(64), index=True)
    job: Mapped[str | None] = mapped_column(String(64), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    coverUrl: Mapped[str | None] = mapped_column("cover_url", String(512))
    durationMinutes: Mapped[int | None] = mapped_column("duration_minutes", Integer)
    sortOrder: Mapped[int] = mapped_column("sort_order", Integer, default=0)
    syncedAt: Mapped[datetime | None] = mapped_column("synced_at", DateTime)


class Chapter(Base):
    """大章节，对应一份 PDF 转出的 Markdown。"""

    __tablename__ = "chapter"

    chapterId: Mapped[str] = mapped_column("chapter_id", String(64), primary_key=True)
    courseId: Mapped[str | None] = mapped_column("course_id", String(64), index=True)
    documentId: Mapped[str | None] = mapped_column("document_id", String(64))
    title: Mapped[str] = mapped_column(String(128))
    contentMd: Mapped[str | None] = mapped_column("content_md", LongText)
    sortOrder: Mapped[int] = mapped_column("sort_order", Integer, default=0)
    syncedAt: Mapped[datetime | None] = mapped_column("synced_at", DateTime)


class Video(Base):
    """章节下的教学视频元数据。

    甲方不提供视频内容/观看进度；`contentMd` 仅作为可选缓存，缺失时由前端
    `courseDocument` 兜底。`videoId` 仍用于来源/章节关联。
    """

    __tablename__ = "video"

    videoId: Mapped[str] = mapped_column("video_id", String(64), primary_key=True)
    chapterId: Mapped[str | None] = mapped_column("chapter_id", String(64), index=True)
    courseId: Mapped[str | None] = mapped_column("course_id", String(64), index=True)
    title: Mapped[str] = mapped_column(String(128))
    durationSeconds: Mapped[int] = mapped_column("duration_seconds", Integer, default=0)
    mp4Url: Mapped[str | None] = mapped_column("mp4_url", String(512))
    sortOrder: Mapped[int] = mapped_column("sort_order", Integer, default=0)
    contentMd: Mapped[str | None] = mapped_column("content_md", LongText)
    summary: Mapped[str | None] = mapped_column(LongText)
    syncedAt: Mapped[datetime | None] = mapped_column("synced_at", DateTime)


class VideoAnnotation(Base):
    """视频相对章节 Markdown 的锚点标注（兼容旧的切片出题方式）。"""

    __tablename__ = "video_annotation"

    annotationId: Mapped[str] = mapped_column("annotation_id", String(64), primary_key=True)
    videoId: Mapped[str] = mapped_column("video_id", String(64), index=True)
    chapterId: Mapped[str | None] = mapped_column("chapter_id", String(64))
    startSentence: Mapped[str | None] = mapped_column("start_sentence", Text)
    endSentence: Mapped[str | None] = mapped_column("end_sentence", Text)
    fallbackStart: Mapped[str | None] = mapped_column("fallback_start", Text)
    fallbackEnd: Mapped[str | None] = mapped_column("fallback_end", Text)
    syncedAt: Mapped[datetime | None] = mapped_column("synced_at", DateTime)


class Student(Base):
    """学员。"""

    __tablename__ = "student"

    studentId: Mapped[str] = mapped_column("student_id", String(64), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(64))
    isVip: Mapped[bool] = mapped_column("is_vip", Boolean, default=False)
    syncedAt: Mapped[datetime | None] = mapped_column("synced_at", DateTime)


class StudentCourse(Base):
    """学员已购课程。"""

    __tablename__ = "student_course"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    studentId: Mapped[str] = mapped_column("student_id", String(64), index=True)
    courseId: Mapped[str] = mapped_column("course_id", String(64), index=True)
    purchasedAt: Mapped[datetime | None] = mapped_column("purchased_at", DateTime)
    syncedAt: Mapped[datetime | None] = mapped_column("synced_at", DateTime)


class StudentVideoProgress(Base):
    """学员视频学习进度（历史兼容表）。

    甲方不提供观看进度/是否看完，v1.5 起练习可用视频默认视为已看完，
    不再用本表过滤；保留表仅为旧数据/后台兼容。
    """

    __tablename__ = "student_video_progress"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    studentId: Mapped[str] = mapped_column("student_id", String(64), index=True)
    videoId: Mapped[str] = mapped_column("video_id", String(64), index=True)
    chapterId: Mapped[str | None] = mapped_column("chapter_id", String(64), index=True)
    completedAt: Mapped[datetime | None] = mapped_column("completed_at", DateTime)
    syncedAt: Mapped[datetime | None] = mapped_column("synced_at", DateTime)
