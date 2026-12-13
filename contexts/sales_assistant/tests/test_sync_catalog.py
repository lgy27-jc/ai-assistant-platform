import json

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from contexts.sales_assistant.infrastructure import sync_catalog
from contexts.sales_assistant.infrastructure.catalog import DATA_DIR, CourseCatalog, local_tree
from contexts.sales_assistant.infrastructure.sync_catalog import (
    MBZ_BASE_URL,
    fetch_courses,
    store_courses,
)
from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import Settings
from shared.infrastructure.db.models import Course
from shared.infrastructure.db.session import session_scope
from shared.infrastructure.http import HttpClient
from shared.infrastructure.testing import build_test_engine, reset_all

JAVA_SE = "1473766052560158722"
JAVA_SUBJECT = "1934275036285415426"
MYSQL = "1928275357156421633"


def _payload(current, items, *, total=2, pages=2):
    return {
        "success": True,
        "code": 20000,
        "message": "成功",
        "data": {
            "current": current,
            "total": total,
            "pages": pages,
            "size": 100,
            "hasPrevious": current > 1,
            "hasNext": current < pages,
            "items": items,
        },
    }


@pytest.mark.usefixtures("real_course_catalog")
def test_local_mbz_catalog_snapshot_contract():
    snapshot = json.loads((DATA_DIR / "course_tree.json").read_text(encoding="utf-8"))
    assert type(snapshot["version"]) is int and snapshot["version"] > 0
    assert snapshot["source"] == "https://www.mbz-edu.cn"
    directions = local_tree().directions
    assert directions and len({direction.id for direction in directions}) == len(directions)
    assert len(snapshot["directions"]) == len(directions)
    jobs = [job for direction in directions for job in direction.jobs]
    assert jobs and len({job.id for job in jobs}) == len(jobs)
    for raw, direction in zip(snapshot["directions"], directions, strict=True):
        assert direction.id.isascii() and direction.id.isdecimal() and direction.name.strip()
        for raw_job, job in zip(raw["jobs"], direction.jobs, strict=True):
            assert job.id.isascii() and job.id.isdecimal() and job.name.strip()
            assert isinstance(raw_job["courseIds"], list)
            assert len(set(job.courseIds)) == len(job.courseIds)
            assert all(course.isascii() and course.isdecimal() for course in job.courseIds)


@pytest.mark.usefixtures("real_course_catalog")
def test_mbz_upserts_real_fields_and_recommends_courses_from_the_cache():
    java = {
        "id": JAVA_SE,
        "title": "JavaSE 第一部分",
        "subjectParentId": "1934275036251860994",
        "subjectId": JAVA_SUBJECT,
        "duration": 34026.0,
        "description": "<p>Java&nbsp;语法</p><p>集合 &amp; 循环</p>",
        "cover": "https://example.test/java.jpg",
        "paixu": 500,
        "lessonNum": 42,
    }
    mysql = {
        "id": MYSQL,
        "title": "MYSQL技术",
        "subjectParentId": "1934275036495130625",
        "duration": None,
        "lessonNum": 20,
    }
    requests = []

    def respond(request):
        requests.append(request.url.path)
        assert request.method == "POST" and request.content == b"{}"
        page = len(requests)
        return httpx.Response(200, json=_payload(page, [java] if page == 1 else [java, mysql]))

    with HttpClient(MBZ_BASE_URL, transport=httpx.MockTransport(respond)) as client:
        courses = fetch_courses(client)
    assert requests == [
        "/eduservice/coursefront/getFrontCourseList/1/100/undefined",
        "/eduservice/coursefront/getFrontCourseList/2/100/undefined",
    ]
    engine = build_test_engine()
    try:
        with Session(engine) as db, db.begin():
            db.add(Course(courseId="c_java", title="演示 Java"))
            db.add(Course(courseId=JAVA_SE, title="上次同步标题"))
        for _ in range(2):
            with Session(engine) as db, db.begin():
                assert store_courses(db, courses) == 2
        with Session(engine) as db:
            assert set(db.scalars(select(Course.courseId))) == {JAVA_SE, MYSQL, "c_java"}
            assert db.get(Course, JAVA_SE).sortOrder == 500
            assert db.get(Course, JAVA_SE).syncedAt is not None
            catalog = CourseCatalog(db, Settings(course_api_base_url=MBZ_BASE_URL))
            assert catalog.load_tree() == (local_tree(), False)
            match = local_tree().job(JAVA_SUBJECT)
            assert match is not None
            result = catalog.courses(*match)
            assert [item.model_dump() for item in result.items] == [
                {
                    "courseId": JAVA_SE,
                    "title": "JavaSE 第一部分",
                    "durationMinutes": 567,
                    "description": "Java 语法 集合 & 循环",
                    "coverUrl": java["cover"],
                }
            ]
            assert catalog.lookup(MYSQL)[0].durationMinutes is None
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "failure",
    ["success_flag", "envelope", "partial", "wrong_page", "wrong_has_next", "changed_total"],
)
def test_mbz_refuses_incomplete_or_invalid_course_snapshots(failure):
    def respond(request):
        page = int(request.url.path.split("/")[-3])
        payload = _payload(page, [{"id": JAVA_SE, "title": "JavaSE"}])
        if failure == "success_flag":
            payload["success"] = False
        if failure == "envelope":
            payload["code"] = 0
        if failure == "wrong_page":
            payload["data"]["current"] = page + 1
        if failure == "wrong_has_next":
            payload["data"]["hasNext"] = False
        if failure == "changed_total" and page == 2:
            payload["data"]["total"] = 3
        return httpx.Response(200, json=payload)

    with HttpClient(MBZ_BASE_URL, transport=httpx.MockTransport(respond)) as client:
        with pytest.raises(ExternalServiceError):
            fetch_courses(client)


def test_sync_command_keeps_previous_cache_if_later_page_fails(monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("COURSE_API_RETRIES", "0")
    reset_all()
    attempts = []
    fail_second_page = False

    def respond(request):
        page = int(request.url.path.split("/")[-3])
        attempts.append(page)
        if not fail_second_page:
            items = [{"id": JAVA_SE, "title": "上一份目录", "description": "<p> </p>"}]
            return httpx.Response(200, json=_payload(page, items, total=1, pages=1))
        if page == 1:
            items = [{"id": JAVA_SE, "title": "尚未同步"}, {"id": MYSQL, "title": "新课程"}]
            return httpx.Response(200, json=_payload(page, items, total=3))
        return httpx.Response(503)

    monkeypatch.setattr(
        sync_catalog,
        "HttpClient",
        lambda *args, **kwargs: HttpClient(*args, **kwargs, transport=httpx.MockTransport(respond)),
    )

    try:
        with session_scope() as db:
            Course.__table__.create(db.connection())
        sync_catalog.main()
        assert "已同步 1 门" in capsys.readouterr().out

        fail_second_page = True
        with pytest.raises(SystemExit, match="外部服务异常"):
            sync_catalog.main()

        assert attempts == [1, 1, 2]
        with session_scope() as db:
            saved = db.scalars(select(Course)).one()
            assert (saved.courseId, saved.title, saved.description) == (JAVA_SE, "上一份目录", None)
    finally:
        reset_all()
