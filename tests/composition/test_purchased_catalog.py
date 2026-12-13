"""真实已购目录适配器测试（MockTransport，不触网）。"""

import httpx
import pytest

from composition.purchased_catalog import PurchasedMbzCourseCatalog
from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import Settings
from shared.infrastructure.http.client import HttpClient

BASE = "https://mbz.test"


def _handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith("/educenter/member/login"):
        return httpx.Response(200, json={"code": 20000, "data": {"token": "tok-1"}})
    if "/getUsersCourseList/" in path:
        return httpx.Response(
            200,
            json={
                "code": 20000,
                "data": {
                    "items": [
                        {
                            "id": "c1",
                            "title": "课程1",
                            "description": "<p>简介</p>",
                            "duration": 120.6,
                            "lessonNum": 1,
                            "cover": "https://img.test/a.jpg",
                        }
                    ],
                    "total": 1,
                    "hasNext": False,
                },
            },
        )
    if "/getFrontCourseInfo/" in path:
        return httpx.Response(
            200,
            json={
                "code": 20000,
                "data": {
                    "videoList": [
                        {
                            "id": "v1",
                            "courseId": "c1",
                            "chapterId": "ch1",
                            "title": "视频1",
                            "duration": 431.019,
                            "summary": "摘要",
                            "courseDocument": "# 正文",
                            "sort": 1,
                        }
                    ]
                },
            },
        )
    return httpx.Response(404, json={"message": "not found"})


@pytest.fixture()
def catalog() -> PurchasedMbzCourseCatalog:
    return PurchasedMbzCourseCatalog(
        Settings(
            mbz_base_url=BASE,
            mbz_member_mobile="13800000000",
            mbz_member_password="pwd",
            mbz_page_size=8,
        ),
        http=HttpClient(base_url=BASE, transport=httpx.MockTransport(_handler)),
    )


def test_purchased_flow_with_one_login(catalog):
    calls = []

    def counting(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        return _handler(request)

    catalog._http = HttpClient(base_url=BASE, transport=httpx.MockTransport(counting))

    courses = list(catalog.list_purchased_courses())
    videos = list(catalog.list_purchased_videos())

    assert len(courses) == 1
    assert courses[0].course_id == "c1"
    assert courses[0].duration_seconds == 121
    assert len(videos) == 1
    assert videos[0].video_id == "v1"
    assert videos[0].duration_seconds == 431
    assert videos[0].content_md == "# 正文"
    assert videos[0].summary == "摘要"
    logins = [call for call in calls if call[1].endswith("/login")]
    assert len(logins) == 1


def test_login_failure_raises_external_service_error():
    def bad(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": 40001, "message": "账号或密码错误"})

    catalog = PurchasedMbzCourseCatalog(
        Settings(mbz_base_url=BASE, mbz_member_mobile="1", mbz_member_password="2"),
        http=HttpClient(base_url=BASE, transport=httpx.MockTransport(bad)),
    )
    with pytest.raises(ExternalServiceError, match="登录失败"):
        catalog.list_purchased_courses()


def test_clear_cache_clears_token(catalog):
    catalog.list_purchased_courses()
    assert catalog._token == "tok-1"
    catalog.clear_cache()
    assert catalog._token == ""
