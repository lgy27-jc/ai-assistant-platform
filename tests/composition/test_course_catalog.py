"""公共 MBZ 课程目录适配器测试（MockTransport，不触网）。"""

import httpx
import pytest

from composition.course_catalog import PublicMbzCourseCatalog
from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import Settings
from shared.infrastructure.http.client import HttpClient

BASE = "https://mbz.test"


def _course_page(page: int, *, total: int = 2, size: int = 12) -> dict:
    start = (page - 1) * size
    items = [
        {
            "id": f"c{i}",
            "title": f"课程{i}",
            "cover": "https://img.test/x.jpg",
            "description": "<p>课程<i>简介</i></p>",
            "duration": 120.4,
            "lessonNum": 1,
        }
        for i in range(start + 1, min(start + size, total) + 1)
    ]
    return {
        "success": True,
        "code": 20000,
        "data": {"items": items, "total": total, "pages": 1, "hasNext": False},
    }


def _detail(course_id: str) -> dict:
    return {
        "success": True,
        "code": 20000,
        "data": {
            "courseWebVo": {"title": course_id},
            "videoList": [
                {
                    "id": f"v-{course_id}",
                    "courseId": course_id,
                    "chapterId": "ch-1",
                    "title": "第一节",
                    "duration": 431.019,
                    "summary": "知识点摘要",
                    "courseDocument": "# 课件正文\n```python\nx = 1\n```",
                    "sort": 1,
                }
            ],
        },
    }


def _handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if "/getFrontCourseList/" in path:
        page = int(path.rstrip("/").split("/")[-3])
        return httpx.Response(200, json=_course_page(page))
    if "/getFrontCourseInfo/" in path:
        return httpx.Response(200, json=_detail(path.rstrip("/").split("/")[-1]))
    return httpx.Response(404, json={"message": "not found"})


@pytest.fixture()
def catalog() -> PublicMbzCourseCatalog:
    return PublicMbzCourseCatalog(
        Settings(course_api_base_url=BASE, course_api_timeout=1, course_api_retries=0),
        http=HttpClient(base_url=BASE, transport=httpx.MockTransport(_handler)),
        cache_ttl=60,
    )


def test_courses_and_videos_share_one_snapshot(catalog):
    courses = list(catalog.list_purchased_courses())
    videos = list(catalog.list_purchased_videos())

    assert [c.course_id for c in courses] == ["c1", "c2"]
    assert courses[0].title == "课程1"
    assert courses[0].description.replace(" ", "") == "课程简介"
    assert courses[0].duration_seconds == 120  # 浮点秒四舍五入
    assert courses[0].video_count == 1
    assert courses[0].chapter_count == 1
    assert len(videos) == 2
    assert videos[0].duration_seconds == 431
    assert "课件正文" in videos[0].content_md
    assert videos[0].summary == "知识点摘要"
    assert videos[0].course_id == "c1"


def test_cache_avoids_second_network_call(catalog):
    calls = []

    def counting(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return _handler(request)

    catalog._http = HttpClient(base_url=BASE, transport=httpx.MockTransport(counting))
    catalog.list_purchased_courses()
    first = len(calls)
    catalog.list_purchased_videos()
    assert len(calls) == first


def test_clear_cache_forces_refresh(catalog):
    catalog.list_purchased_courses()
    catalog.clear_cache()
    catalog.list_purchased_videos()
    assert len(list(catalog.list_purchased_videos())) == 2


def test_external_failure_raises_domain_error():
    def boom(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"message": "down"})

    catalog = PublicMbzCourseCatalog(
        Settings(course_api_base_url=BASE),
        http=HttpClient(base_url=BASE, transport=httpx.MockTransport(boom)),
    )
    with pytest.raises(ExternalServiceError):
        catalog.list_purchased_courses()
