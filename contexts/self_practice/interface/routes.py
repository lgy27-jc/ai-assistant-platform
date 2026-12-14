"""自主练习 / 章节考试 REST 入口。

路径以 docs/api-contract.md §4 为准：
- GET  /courses、/available-videos、/history、/{practiceId}
- POST /generate、/grade、/chapter-exam

注意：静态路径必须写在 ``/{practiceId}`` 之前，否则 ``history`` / ``courses`` 会被
当成 practiceId（docs/integration.md §10）。
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query

from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.interface.dependencies import (
    get_grading_service,
    get_identity,
    get_practice_service,
    get_read_service,
    resolve_student_id,
)
from contexts.self_practice.interface.schemas import (
    ChapterExamRequest,
    GeneratePracticeRequest,
    GradeRequest,
)
from contracts.practice import VideoRef, VideoSummary
from shared.infrastructure.auth.mbz_identity import MbzIdentity
from shared.infrastructure.web import ok

router = APIRouter()


@router.get("/courses")
def courses(
    identity: MbzIdentity = Depends(get_identity),
    studentId: str | None = Query(default=None),
    service: PracticeService = Depends(get_read_service),
) -> dict[str, Any]:
    """已购课程列表（FR-010 / FR-036 第一步）。

    数据来自既有课程系统（`getUsersCourseList`），credential 由后端配置；
    实际身份取自 token，`studentId` 仅用于兼容旧调用且必须与 token 一致。
    """
    return ok(service.list_courses(resolve_student_id(identity, studentId))).model_dump()


@router.get("/available-videos")
def available_videos(
    identity: MbzIdentity = Depends(get_identity),
    studentId: str | None = Query(default=None),
    courseId: str | None = Query(default=None),
    scope: Literal["completed", "course"] = Query(
        default="completed",
        description=(
            "completed=自主练习可选视频（默认全部视为已看完）；"
            "course=课程全部视频（章节考试）"
        ),
    ),
    service: PracticeService = Depends(get_read_service),
) -> dict[str, Any]:
    return ok(
        service.available_videos(
            resolve_student_id(identity, studentId), courseId, scope=scope
        )
    ).model_dump()


@router.get("/unfinished")
def unfinished(
    identity: MbzIdentity = Depends(get_identity),
    studentId: str | None = Query(default=None),
    sessionType: Literal["practice", "chapter_exam"] = Query(...),
    service: PracticeService = Depends(get_read_service),
) -> dict[str, Any]:
    return ok(
        service.unfinished(
            student_id=resolve_student_id(identity, studentId),
            session_type=sessionType,
        )
    ).model_dump()


@router.get("/{practiceId}/resume")
def resume(
    practiceId: str,
    identity: MbzIdentity = Depends(get_identity),
    studentId: str | None = Query(default=None),
    service: PracticeService = Depends(get_read_service),
) -> dict[str, Any]:
    return ok(
        service.resume(
            practice_id=practiceId,
            student_id=resolve_student_id(identity, studentId),
        )
    ).model_dump()


@router.get("/history")
def history(
    identity: MbzIdentity = Depends(get_identity),
    studentId: str | None = Query(default=None),
    sessionType: Literal["practice", "chapter_exam"] | None = Query(default=None),
    service: PracticeService = Depends(get_read_service),
) -> dict[str, Any]:
    return ok(
        service.history(
            student_id=resolve_student_id(identity, studentId),
            session_type=sessionType,
        )
    ).model_dump()


@router.post("/generate")
def generate(
    payload: GeneratePracticeRequest,
    identity: MbzIdentity = Depends(get_identity),
    service: PracticeService = Depends(get_practice_service),
) -> dict[str, Any]:
    return ok(
        service.generate_practice(
            student_id=resolve_student_id(identity, payload.studentId),
            course_id=payload.courseId,
            course_document=payload.courseDocument,
            videos=[VideoRef(videoId=video.videoId) for video in payload.videos],
        )
    ).model_dump()


@router.post("/grade")
def grade(
    payload: GradeRequest,
    identity: MbzIdentity = Depends(get_identity),
    service: PracticeService = Depends(get_grading_service),
) -> dict[str, Any]:
    return ok(
        service.grade(
            practice_id=payload.practiceId,
            student_id=resolve_student_id(identity, payload.studentId),
            answers=[(answer.questionId, answer.answer) for answer in payload.answers],
        )
    ).model_dump()


@router.post("/chapter-exam")
def chapter_exam(
    payload: ChapterExamRequest,
    identity: MbzIdentity = Depends(get_identity),
    service: PracticeService = Depends(get_practice_service),
) -> dict[str, Any]:
    return ok(
        service.generate_chapter_exam(
            student_id=resolve_student_id(identity, payload.studentId),
            chapter_id=payload.chapterId,
            course_id=payload.courseId,
            course_title=payload.courseTitle,
            videos=[
                VideoSummary(
                    videoId=video.videoId,
                    title=video.title,
                    summary=video.summary,
                )
                for video in payload.videos
            ],
        )
    ).model_dump()


@router.get("/{practiceId}")
def detail(
    practiceId: str,
    identity: MbzIdentity = Depends(get_identity),
    studentId: str | None = Query(default=None),
    service: PracticeService = Depends(get_read_service),
) -> dict[str, Any]:
    return ok(
        service.get_detail(
            practice_id=practiceId,
            student_id=resolve_student_id(identity, studentId),
        )
    ).model_dump()
