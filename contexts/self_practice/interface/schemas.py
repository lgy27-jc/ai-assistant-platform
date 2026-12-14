"""自练习/章节考试 API 请求模型（字段与 docs/api-contract.md §4 对齐）。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class VideoRefIn(BaseModel):
    videoId: str = Field(min_length=1)


class GeneratePracticeRequest(BaseModel):
    studentId: str = Field(default="", description="可选；实际身份取自 token")
    courseId: str = ""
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
    studentId: str = Field(default="", description="可选；实际身份取自 token")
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
    studentId: str = Field(default="", description="可选；实际身份取自 token")
    answers: list[AnswerIn]
    confirmBlank: bool = Field(default=False, deprecated=True, description="已停用，不能提交空卷")
