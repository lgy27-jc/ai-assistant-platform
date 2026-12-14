"""组长维护：码帮主学院「真实已购课程」适配器（修复组员客户端的响应假设）。

实测（2026-12-12，账号登录一次）：

- ``POST /educenter/member/login`` 成功，token 在 ``data.token``；
- ``POST /eduservice/coursefront/getUsersCourseList/1/8`` 返回 ``data.items``，
  每行是**课程级**对象（id/title/duration/lessonNum/cover/description），
  **不是**视频行；组员客户端假设的 ``data.videoList`` 已不成立，导致
  ``list_purchased_courses()=0``、``list_purchased_videos()`` 把课程当视频且
  summary/courseDocument 为空。
- 课程视频须再调 ``GET /eduservice/coursefront/getFrontCourseInfo/{courseId}``，
  其 ``data.videoList`` 才含 duration(秒) / summary / courseDocument。

因此本适配器：登录一次 → 课程列表 → 逐课程详情；token 进程内缓存 30 分钟，
避免多次登录触发风控。不修改组员代码，只在组合根注入。
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Mapping, Sequence
from typing import Any

from contexts.self_practice.domain.course import (
    CourseCatalogPort,
    PurchasedCourse,
    PurchasedVideo,
)
from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.http.client import HttpClient
from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)

LOGIN_PATH = "/educenter/member/login"
PURCHASED_PATH = "/eduservice/coursefront/getUsersCourseList/{page}/{size}"
DETAIL_PATH = "/eduservice/coursefront/getFrontCourseInfo/{courseId}"
_TOKEN_KEYS = ("token", "gj_token", "gjToken", "accessToken", "access_token")
_TAG_RE = re.compile(r"<[^>]+>")


def _clean(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(_TAG_RE.sub(" ", value).replace("&nbsp;", " ").split()).strip()


def _text(row: Mapping[str, Any], keys: Sequence[str]) -> str:
    for key in keys:
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, int) and not isinstance(value, bool):
            return str(value)
    return ""


def _int(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return int(round(value))
    if isinstance(value, str):
        try:
            return int(round(float(value.strip())))
        except ValueError:
            return 0
    return 0


def _list(payload: Any, keys: Sequence[str]) -> list[Mapping[str, Any]]:
    data = payload.get("data") if isinstance(payload, Mapping) else payload
    if not isinstance(data, Mapping):
        return []
    for key in keys:
        value = data.get(key)
        if isinstance(value, list):
            return [row for row in value if isinstance(row, Mapping)]
    return []


class PurchasedMbzCourseCatalog(CourseCatalogPort):
    """真实已购课程：登录一次并缓存 token，逐课程拉视频详情。"""

    # 真实已购目录是出题/考试的授权来源。
    purchase_authoritative = True

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        http: HttpClient | None = None,
        cache_minutes: int | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        base_url = (self._settings.mbz_base_url or "").strip() or "https://www.mbz-edu.cn"
        self._http = http or HttpClient(
            base_url=base_url,
            timeout=self._settings.course_api_timeout,
            retries=self._settings.course_api_retries,
        )
        self._token_header = (self._settings.mbz_token_header or "token").strip() or "token"
        self._token_ttl = max((self._settings.mbz_token_ttl_minutes or 30) * 60, 0)
        self._cache_ttl = max(
            (
                cache_minutes
                if cache_minutes is not None
                else self._settings.mbz_public_catalog_cache_minutes
            )
            * 60,
            0,
        )
        self._lock = threading.Lock()
        self._token = (self._settings.mbz_token or "").strip()
        self._token_at = time.monotonic() if self._token else 0.0
        self._snapshot_at = 0.0
        self._courses: tuple[PurchasedCourse, ...] = ()
        self._videos: tuple[PurchasedVideo, ...] = ()

    # -------------------------------------------------------------------- port
    def list_purchased_courses(self) -> Sequence[PurchasedCourse]:
        self._ensure_snapshot()
        return self._courses

    def list_purchased_videos(self) -> Sequence[PurchasedVideo]:
        self._ensure_snapshot()
        return self._videos

    # ------------------------------------------------------------------ helpers
    def _ensure_token(self) -> str:
        with self._lock:
            if self._token and time.monotonic() - self._token_at < self._token_ttl:
                return self._token
            mobile = (self._settings.mbz_member_mobile or "").strip()
            password = (self._settings.mbz_member_password or "").strip()
            if not (mobile and password):
                raise ExternalServiceError(
                    "已购课程接口未配置登录凭据，请设置 MBZ_MEMBER_MOBILE / "
                    "MBZ_MEMBER_PASSWORD 或 MBZ_TOKEN"
                )
        # 网络请求不持锁；并发首请求最多重复登录一次，可接受（凭据错误会立即失败）。
        payload = self._http.post_json(
            LOGIN_PATH, json_body={"mobile": mobile, "password": password}
        )
        data = payload.get("data") if isinstance(payload, Mapping) else {}
        token = ""
        for source in (data, payload):
            if not isinstance(source, Mapping):
                continue
            for key in _TOKEN_KEYS:
                value = source.get(key)
                if isinstance(value, str) and value.strip():
                    token = value.strip()
                    break
            if token:
                break
        if not token:
            raise ExternalServiceError(
                "已购课程接口登录失败：响应中未找到 token",
                details={"path": LOGIN_PATH, "code": payload.get("code") if isinstance(payload, Mapping) else None},
            )
        with self._lock:
            self._token = token
            self._token_at = time.monotonic()
        logger.info("mbz login ok", token_len=len(token))
        return token

    def _auth(self) -> dict[str, str]:
        return {self._token_header: self._ensure_token()}

    def _ensure_snapshot(self) -> None:
        now = time.monotonic()
        with self._lock:
            if self._courses and now - self._snapshot_at < self._cache_ttl:
                return
        courses = self._fetch_courses()
        videos = self._fetch_videos(courses)
        with self._lock:
            self._courses = tuple(courses)
            self._videos = tuple(videos)
            self._snapshot_at = now

    def _fetch_courses(self) -> list[PurchasedCourse]:
        courses: list[PurchasedCourse] = []
        seen: set[str] = set()
        size = max(int(self._settings.mbz_page_size or 8), 1)
        for page in range(1, 51):
            payload = self._http.post_json(
                PURCHASED_PATH.format(page=page, size=size),
                json_body={},
                headers=self._auth(),
            )
            rows = _list(payload, ("items", "videoList", "list", "records"))
            for row in rows:
                course_id = _text(row, ("id", "courseId", "course_id"))
                if not course_id or course_id in seen:
                    continue
                seen.add(course_id)
                courses.append(
                    PurchasedCourse(
                        course_id=course_id,
                        title=_text(row, ("title", "courseTitle", "name")),
                        cover=_text(row, ("cover", "coverUrl", "image")),
                        description=_clean(row.get("description")),
                        video_count=_int(row.get("lessonNum") or row.get("videoCount")),
                        duration_seconds=_int(row.get("duration") or row.get("totalDuration")),
                    )
                )
            if not rows or len(rows) < size:
                break
        logger.info("purchased courses loaded", count=len(courses))
        return courses

    def _fetch_videos(self, courses: Sequence[PurchasedCourse]) -> list[PurchasedVideo]:
        videos: list[PurchasedVideo] = []
        seen: set[str] = set()
        for course in courses:
            payload = self._http.get_json(DETAIL_PATH.format(courseId=course.course_id))
            for row in _list(payload, ("videoList", "items", "list")):
                video_id = _text(row, ("id", "videoId", "video_id"))
                if not video_id or video_id in seen:
                    continue
                seen.add(video_id)
                videos.append(
                    PurchasedVideo(
                        video_id=video_id,
                        course_id=_text(row, ("courseId", "course_id")) or course.course_id,
                        chapter_id=_text(row, ("chapterId", "chapter_id")),
                        title=_text(row, ("title", "videoTitle", "name")),
                        duration_seconds=_int(row.get("duration") or row.get("durationSeconds")),
                        summary=_text(row, ("summary", "knowledgeSummary")),
                        content_md=_text(row, ("courseDocument", "contentMd", "content")),
                        sort_order=_int(row.get("sort") or row.get("sortOrder")),
                    )
                )
        logger.info("purchased course videos loaded", count=len(videos))
        return videos

    def clear_cache(self) -> None:
        with self._lock:
            self._courses = ()
            self._videos = ()
            self._snapshot_at = 0.0
            self._token = ""
            self._token_at = 0.0


__all__ = ["PurchasedMbzCourseCatalog"]
