"""登录后同步 student / student_course / chapter：upsert 幂等、不触网。"""

from __future__ import annotations

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from shared.infrastructure.auth.mbz_sync import sync_after_login
from shared.infrastructure.config import get_settings
from shared.infrastructure.db.models import Chapter, Student, StudentCourse
from shared.infrastructure.http import HttpClient

TOKEN = "t-123"
STUDENT = "2130590589504368641"
CID = "1947866074820304898"
CH1 = "1949536597392482305"


def _client() -> HttpClient:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        assert request.headers.get("token") == TOKEN
        if "getUsersCourseList" in path:
            return httpx.Response(200, json={"success": True, "code": 20000, "data": {"items": [{"id": CID, "title": "课1"}], "pages": 1}})
        if "getFrontCourseInfo" in path:
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "code": 20000,
                    "data": {
                        "videoList": [
                            {
                                "id": "v1", "chapterId": CH1, "courseId": CID,
                                "title": "第1节", "docTitle": "第一章",
                                "courseDocument": "正文A", "sort": 1,
                            },
                            {
                                "id": "v2", "chapterId": CH1, "courseId": CID,
                                "title": "第2节", "docTitle": "第一章",
                                "courseDocument": "正文B", "sort": 2,
                            },
                        ]
                    },
                },
            )
        raise AssertionError(f"unexpected path {path}")

    return HttpClient("https://www.mbz-edu.cn", transport=httpx.MockTransport(handler))


def _run(db: Session):
    return sync_after_login(
        db, _client(), get_settings(), token=TOKEN, student_id=STUDENT,
        nickname="测试学员", is_vip=True,
    )


def test_sync_writes_three_tables(db_session: Session):
    result = _run(db_session)
    assert (result.student, result.purchased, result.chapters) == (1, 1, 1)

    student = db_session.scalar(select(Student).where(Student.studentId == STUDENT))
    assert student is not None and student.name == "测试学员" and student.isVip is True

    purchases = db_session.scalars(select(StudentCourse)).all()
    assert len(list(purchases)) == 1 and next(iter(purchases)).courseId == CID

    chapter = db_session.scalar(select(Chapter).where(Chapter.chapterId == CH1))
    assert chapter is not None and chapter.courseId == CID and chapter.title == "第一章"
    assert "正文A" in chapter.contentMd and "正文B" in chapter.contentMd


def test_sync_is_idempotent(db_session: Session):
    """重复登录同步不产生重复行（upsert 幂等）。"""
    _run(db_session)
    _run(db_session)
    assert db_session.scalar(select(func.count()).select_from(Student)) == 1
    assert db_session.scalar(select(func.count()).select_from(StudentCourse)) == 1
    assert db_session.scalar(select(func.count()).select_from(Chapter)) == 1
