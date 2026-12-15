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
from shared.infrastructure.testing import reset_all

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


def test_mbz_upserts_real_fields_and_recommends_courses_from_the_cache(db_engine):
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
    with Session(db_engine) as db, db.begin():
        db.add(Course(courseId="c_java", title="演示 Java"))
        db.add(Course(courseId=JAVA_SE, title="上次同步标题", job="旧岗位"))
    for _ in range(2):
        with Session(db_engine) as db, db.begin():
            assert store_courses(db, courses) == 2
    with Session(db_engine) as db:
        assert set(db.scalars(select(Course.courseId))) == {JAVA_SE, MYSQL, "c_java"}
        assert db.get(Course, JAVA_SE).sortOrder == 500
        assert db.get(Course, JAVA_SE).job == "旧岗位"
        assert db.get(Course, MYSQL).job is None
        assert db.get(Course, JAVA_SE).direction is None
        assert db.get(Course, JAVA_SE).syncedAt is not None
        catalog = CourseCatalog(
            db, Settings(course_api_base_url=MBZ_BASE_URL, mbz_public_catalog_enabled=False)
        )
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
        assert catalog.lookup(MYSQL).items[0].durationMinutes is None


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


def _online(db, respond, memory=None):
    settings = Settings(course_api_base_url=MBZ_BASE_URL, mbz_public_catalog_enabled=True)
    return CourseCatalog(
        db,
        settings,
        memory,
        client=lambda: HttpClient(MBZ_BASE_URL, retries=0, transport=httpx.MockTransport(respond)),
    )


def test_public_categories_and_filtered_pages_use_real_subject_ids(db_session):
    import json

    parent, child = "1934275036251860994", "1934275036285415426"
    paths = []

    def respond(request):
        paths.append(request.url.path)
        assert "token" not in request.headers
        if request.method == "GET":
            assert request.url.path == "/eduservice/subject/getAllSubject"
            data = {
                "list": [
                    {
                        "id": parent,
                        "title": "后端开发",
                        "children": [{"id": child, "title": "Java基础"}],
                    }
                ]
            }
            return httpx.Response(200, json={"success": True, "code": 20000, "data": data})
        assert json.loads(request.content) == {"subjectParentId": parent, "subjectId": child}
        page = len(paths) - 1
        row = {
            "id": JAVA_SE if page == 1 else "1473766052782456834",
            "title": f"JavaSE {page}",
            "subjectParentId": parent,
            "subjectId": child,
        }
        return httpx.Response(200, json=_payload(page, [row]))

    catalog = _online(db_session, respond)
    tree, degraded = catalog.load_tree()
    direction, job = tree.job(child)
    assert not degraded and (direction.name, job.name) == ("后端开发", "Java基础")
    result = catalog.courses(direction, job)
    assert [item.courseId for item in result.items] == [JAVA_SE, "1473766052782456834"]
    assert not result.degraded and len(paths) == 3


def test_public_search_uses_complete_list_once_and_verifies_detail_by_id(db_session):
    from shared.infrastructure.memory.in_memory import InMemoryStore

    paths = []
    titles = ["Java", "Java SE", "Java SE", "C++ 基础", "每章作业详解", "MySQL_100%"]
    rows = [{"id": str(1507211985778499582 + i), "title": title} for i, title in enumerate(titles)]
    selected = rows[4]["id"]

    def respond(request):
        paths.append(request.url.path)
        if request.method == "POST":
            assert request.content == b"{}"
            return httpx.Response(200, json=_payload(1, rows, pages=1, total=len(rows)))
        assert request.url.path == f"/eduservice/coursefront/getFrontCourseInfo/{selected}"
        data = {
            "courseWebVo": {**rows[4], "duration": 90, "description": "<p>作业 &amp; 答疑</p>"},
            "videoList": [{"courseDocument": "内部讲义"}],
        }
        return httpx.Response(200, json={"success": True, "code": 20000, "data": data})

    catalog = _online(db_session, respond, InMemoryStore())
    assert len(catalog.lookup(None).items) == 6
    assert len(catalog.lookup("Ｊａｖａ").items) == 1
    assert len(catalog.lookup("javaSE").items) == 2
    assert len(catalog.lookup("jav").items) == 3
    assert catalog.lookup("C++").items[0].title == "C++ 基础"
    assert len(catalog.lookup("%").items) == len(catalog.lookup("_").items) == 1
    assert catalog.lookup("每章作业").items[0].courseId == selected
    assert not catalog.lookup("  ").items
    detail = catalog.lookup(selected)
    assert detail.items[0].durationMinutes == 2
    assert detail.items[0].description == "作业 & 答疑"
    assert "内部讲义" not in detail.model_dump_json()
    assert len(paths) == 2


@pytest.mark.parametrize("source", ["cached", "local", "renamed", "different_id"])
def test_detail_only_supplements_missing_intro_for_same_public_course(db_session, source):
    from shared.infrastructure.memory import InMemoryStore

    original = {
        "id": JAVA_SE if source == "different_id" else MYSQL,
        "title": "旧标题" if source == "renamed" else "数据库课程",
        "description": "<p>练习创建数据库与设计表结构。</p>",
        "duration": 7200,
    }
    if source != "cached":
        store_courses(db_session, (sync_catalog.MbzCourse(**original),))

    def respond(request):
        if request.method == "POST":
            return httpx.Response(200, json=_payload(1, [original], total=1, pages=1))
        data = {"courseWebVo": {"id": MYSQL, "title": "数据库课程", "description": " "}}
        return httpx.Response(200, json={"success": True, "code": 20000, "data": data})

    catalog = _online(db_session, respond, InMemoryStore())
    if source == "cached":
        catalog.lookup(None)
    detail = catalog.lookup(MYSQL, by_id=True).items[0]
    if source in {"cached", "local"}:
        assert detail.description == "练习创建数据库与设计表结构。"
    else:
        assert detail.description is None
    assert detail.durationMinutes is None


@pytest.mark.parametrize("empty", ["list", "removed", "not_found"])
def test_public_empty_never_resurrects_cached_results(db_session, empty):
    store_courses(db_session, (sync_catalog.MbzCourse(id=JAVA_SE, title="旧课"),))

    def respond(request):
        if empty == "list":
            return httpx.Response(200, json=_payload(1, [], pages=0, total=0))
        if empty == "not_found":
            return httpx.Response(404)
        return httpx.Response(
            200, json={"code": 20000, "success": True, "data": {"courseWebVo": None}}
        )

    catalog = _online(db_session, respond)
    result = catalog.lookup("旧课" if empty == "list" else JAVA_SE)
    assert not result.items and not result.degraded


def test_failed_lookup_filters_demos_and_previous_sync_batches(db_session):
    from contexts.sales_assistant.infrastructure.sync_catalog import MbzCourse

    db_session.add(Course(courseId="c_python", title="Python 基础"))
    db_session.flush()
    catalog = _online(db_session, lambda _: httpx.Response(503))
    assert catalog.lookup("Python").degraded and not catalog.lookup("Python").items
    store_courses(db_session, (MbzCourse(id=JAVA_SE, title="旧课"),))
    store_courses(db_session, (MbzCourse(id=MYSQL, title="MYSQL技术", duration=None),))
    latest = catalog.lookup(None)
    assert latest.degraded and [course.courseId for course in latest.items] == [MYSQL]
    assert catalog.lookup("MYSQL").items[0].durationMinutes is None
    assert not catalog.lookup(JAVA_SE).items and not catalog.lookup("Python").items
    assert db_session.get(Course, JAVA_SE).title == "旧课"


def test_remote_detail_id_mismatch_never_returns_the_other_course(db_session):
    def wrong_course(request):
        data = {"courseWebVo": {"id": MYSQL, "title": "MYSQL技术"}}
        return httpx.Response(200, json={"success": True, "code": 20000, "data": data})

    result = _online(db_session, wrong_course).lookup(JAVA_SE, by_id=True)
    assert result.degraded and not result.items


def test_removed_id_stays_hidden_on_cached_search_and_outage(db_session):
    from shared.infrastructure.memory import InMemoryStore

    course = {"id": JAVA_SE, "title": "JavaSE 第一部分"}
    store_courses(db_session, (sync_catalog.MbzCourse(**course),))
    requests = []

    def respond(request):
        requests.append(request.url.path)
        if request.method == "POST":
            return httpx.Response(200, json=_payload(1, [course], total=1, pages=1))
        if len(requests) == 2:
            return httpx.Response(404)
        return httpx.Response(503)

    memory = InMemoryStore()
    assert _online(db_session, respond, memory).lookup("Java").items
    assert not _online(db_session, respond, memory).lookup(JAVA_SE, by_id=True).items
    assert not _online(db_session, respond, memory).lookup("Java").items
    fallback = _online(db_session, respond, memory).lookup(JAVA_SE, by_id=True)
    assert fallback.degraded and fallback.items == ()
    assert len(requests) == 3


def test_verified_full_list_is_used_when_detail_times_out(db_session):
    from shared.infrastructure.memory import InMemoryStore

    course = {"id": JAVA_SE, "title": "JavaSE 第一部分", "duration": 34026}

    def respond(request):
        if request.method == "POST":
            return httpx.Response(200, json=_payload(1, [course], total=1, pages=1))
        raise httpx.ReadTimeout("timeout", request=request)

    catalog = _online(db_session, respond, InMemoryStore())
    assert catalog.lookup("JavaSE").items[0].title == course["title"]
    result = catalog.lookup(JAVA_SE)
    assert result.degraded and result.items[0].durationMinutes == 567
