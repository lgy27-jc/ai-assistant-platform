"""自练习/章节考试 API 请求模型（字段与 docs/api-contract.md §4 对齐）。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class VideoRefIn(BaseModel):
    videoId: str = Field(min_length=1)


class GeneratePracticeRequest(BaseModel):
    studentId: str = Field(min_length=1)
    courseDocument: str = ""
    videos: list[VideoRefIn] = Field(min_length=1)

    @field_validator("videos")
    @classmethod
    def _unique_videos(cls, value: list[VideoRefIn]) -> list[VideoRefIn]:
        ids = [video.videoId for video in value]
        if len(ids) != len(set(ids)):
            raise ValueError("视频不能重复选择")
        return value


class ChapterExamVideoIn(BaseModel):
    videoId: str = Field(min_length=1)
    title: str = ""
    summary: str = ""


class ChapterExamRequest(BaseModel):
    studentId: str = Field(min_length=1)
    chapterId: str = Field(min_length=1)
    courseId: str = Field(min_length=1)
    courseTitle: str = ""
    videos: list[ChapterExamVideoIn] = Field(min_length=1)

    @field_validator("videos")
    @classmethod
    def _unique_videos(cls, value: list[ChapterExamVideoIn]) -> list[ChapterExamVideoIn]:
        ids = [video.videoId for video in value]
        if len(ids) != len(set(ids)):
            raise ValueError("视频不能重复选择")
        return value


class AnswerIn(BaseModel):
    questionId: str = Field(min_length=1)
    answer: Any = None


class GradeRequest(BaseModel):
    practiceId: str = Field(min_length=1)
    # 契约请求示例没有 studentId；传了就校验归属，不传则以服务端会话为准。
    studentId: str | None = None
    answers: list[AnswerIn] = Field(default_factory=list)
