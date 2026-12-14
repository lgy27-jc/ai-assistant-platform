"""组长维护：既有课程系统（www.mbz-edu.cn）公共目录的 CourseCatalogPort 适配器。

为什么在 composition 而不是 shared：
- shared 禁止 import contexts；`CourseCatalogPort` / `PurchasedVideo` 定义在
  `contexts.self_practice.domain.course`，只能由组合根 import 并装配。

与组员交付的 `MbzCourseClient`（已购课程，需 MBZ 账号/token）互补：

==========================  ================================================
组员客户端                    `POST /eduservice/coursefront/getUsersCourseList/...`（需登录）
本适配器（公共目录）          `POST /eduservice/coursefront/getFrontCourseList/1/{size}/undefined`
                              `GET  /eduservice/coursefront/getFrontCourseInfo/{courseId}`（免登录）
==========================  ================================================

公共接口返回 `data.items`（课程行）与 `data.videoList`（视频行）：
- 课程行：id / title / cover / description / duration(秒) / lessonNum；
- 视频行：id / courseId / chapterId / title / duration(秒, 浮点) /
  summary / courseDocument / sort —— 正是 FR-012 出题上下文与 FR-036 摘要来源。

"已购" 语义：真实已购必须走组员客户端并配置凭据（MBZ_TOKEN 或账号密码）。
本适配器是公共目录，供练习/考试在无凭据环境下拿到真实课件内容；
配置凭据时 `create_app` 不注入本适配器，仍使用组员的已购客户端。

外部失败统一抛 `ExternalServiceError`（50200），与组员客户端一致。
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

DEFAULT_BASE_URL = "https://www.mbz-edu.cn"
COURSE_LIST_PATH = "/eduservice/coursefront/getFrontCourseList/{page}/{size}/undefined"
COURSE_DETAIL_PATH = "/eduservice/coursefront/getFrontCourseInfo/{courseId}"

_DEFAULT_PAGE_SIZE = 12
_MAX_PAGES = 50
_DEFAULT_CACHE_TTL = 30 * 60  # 30 分钟；课件更新允许半小时延迟，避免每次请求打 38 次详情

_TAG_RE = re.compile(r"<[^>]+>")


def _clean_text(value: Any) -> str:
    """去掉课程描述里的 HTML 标签并压缩空白。"""
    if not isinstance(value, str):
        return ""
    text = _TAG_RE.sub(" ", value)
    return " ".join(text.replace("&nbsp;", " ").split()).strip()


def _as_int(value: Any) -> int:
    """外部 duration 是浮点秒（如 431.019），统一四舍五入为整秒。"""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value))
    if isinstance(value, str):
        try:
            return int(round(float(value.strip())))
        except ValueError:
            return 0
    return 0


def _as_text(row: Mapping[str, Any], keys: Sequence[str]) -> str:
    for key in keys:
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, int) and not isinstance(value, bool):
            return str(value)
    return ""


def _row_id(row: Mapping[str, Any]) -> str:
    return _as_text(row, ("id", "courseId", "course_id"))


class PublicMbzCourseCatalog(CourseCatalogPort):
    """免登录公共课程目录；按 TTL 缓存课程与视频，避免重复拉全量详情。

    线程安全：缓存写入用锁保护；并发首请求可能重复拉取，但不会破坏缓存结构。
    """

    # 公共目录不是已购授权来源，不能用于出题/考试准入判定。
    purchase_authoritative = False

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        http: HttpClient | None = None,
        cache_ttl: float = _DEFAULT_CACHE_TTL,
    ) -> None:
        self._settings = settings or get_settings()
        base_url = (self._settings.course_api_base_url or "").strip() or DEFAULT_BASE_URL
        self._http = http or HttpClient(
            base_url=base_url,
            timeout=self._settings.course_api_timeout,
            retries=self._settings.course_api_retries,
        )
        self._cache_ttl = max(cache_ttl, 0)
        self._lock = threading.Lock()
        self._snapshot_at = 0.0
        self._courses: tuple[PurchasedCourse, ...] = ()
        self._videos: tuple[PurchasedVideo, ...] = ()

    # ------------------------------------------------------------------- port
    def list_purchased_courses(self) -> Sequence[PurchasedCourse]:
        self._ensure_snapshot()
        return self._courses

    def list_purchased_videos(self) -> Sequence[PurchasedVideo]:
        self._ensure_snapshot()
        return self._videos

    def _ensure_snapshot(self) -> None:
        """一次拉取课程 + 全部视频详情，两个端口共用同一份快照。"""
        now = time.monotonic()
        with self._lock:
            if self._courses and now - self._snapshot_at < self._cache_ttl:
                return
        courses = self._fetch_courses()
        videos = self._fetch_all_videos(courses)
        enriched = self._enrich_courses(courses, videos)
        with self._lock:
            self._courses = tuple(enriched)
            self._videos = tuple(videos)
            self._snapshot_at = now

    @staticmethod
    def _enrich_courses(
        courses: Sequence[PurchasedCourse], videos: Sequence[PurchasedVideo]
    ) -> list[PurchasedCourse]:
        by_course = PublicMbzCourseCatalog._aggregate(videos)
        enriched: list[PurchasedCourse] = []
        for course in courses:
            summary = by_course.get(course.course_id)
            if summary is None:
                enriched.append(course)
                continue
            enriched.append(
                PurchasedCourse(
                    course_id=course.course_id,
                    title=course.title,
                    cover=course.cover,
                    description=course.description,
                    # 课程列表是权威来源；视频聚合仅补缺，不用求和覆盖接口给的时长。
                    video_count=course.video_count or summary[0],
                    duration_seconds=course.duration_seconds or summary[1],
                    chapter_count=course.chapter_count or summary[2],
                )
            )
        return enriched

    # --------------------------------------------------------------- internal
    def _fetch_courses(self) -> list[PurchasedCourse]:
        courses: list[PurchasedCourse] = []
        seen: set[str] = set()
        for page in range(1, _MAX_PAGES + 1):
            payload = self._http.post_json(
                COURSE_LIST_PATH.format(page=page, size=_DEFAULT_PAGE_SIZE),
                json_body={},
            )
            rows = _extract_list(payload, ("items", "records", "list"))
            for row in rows:
                course_id = _row_id(row)
                if not course_id or course_id in seen:
                    continue
                seen.add(course_id)
                courses.append(
                    PurchasedCourse(
                        course_id=course_id,
                        title=_as_text(row, ("title", "courseTitle", "name")),
                        cover=_as_text(row, ("cover", "coverUrl", "image")),
                        description=_clean_text(row.get("description")),
                        video_count=_as_int(row.get("lessonNum") or row.get("videoCount")),
                        duration_seconds=_as_int(
                            row.get("duration") or row.get("totalDuration")
                        ),
                    )
                )
            if not rows or len(rows) < _DEFAULT_PAGE_SIZE:
                break
        if not courses:
            raise ExternalServiceError("课程接口未返回课程数据", details={"path": COURSE_LIST_PATH})
        logger.info("public course catalog loaded", course_count=len(courses))
        return courses

    def _fetch_all_videos(
        self, courses: Sequence[PurchasedCourse] | None = None
    ) -> list[PurchasedVideo]:
        if courses is None:
            courses = self._fetch_courses()
        videos: list[PurchasedVideo] = []
        seen: set[str] = set()
        for course in courses:
            payload = self._http.get_json(
                COURSE_DETAIL_PATH.format(courseId=course.course_id)
            )
            rows = _extract_list(payload, ("videoList", "items", "list"), nested=True)
            for row in rows:
                video_id = _as_text(row, ("id", "videoId", "video_id"))
                if not video_id or video_id in seen:
                    continue
                seen.add(video_id)
                videos.append(
                    PurchasedVideo(
                        video_id=video_id,
                        course_id=_as_text(row, ("courseId", "course_id")) or course.course_id,
                        chapter_id=_as_text(row, ("chapterId", "chapter_id")),
                        title=_as_text(row, ("title", "videoTitle", "name")),
                        duration_seconds=_as_int(
                            row.get("duration") or row.get("durationSeconds")
                        ),
                        summary=_as_text(row, ("summary", "knowledgeSummary")),
                        content_md=_as_text(
                            row, ("courseDocument", "contentMd", "content")
                        ),
                        sort_order=_as_int(row.get("sort") or row.get("sortOrder")),
                    )
                )
        logger.info("public course videos loaded", video_count=len(videos))
        return videos

    @staticmethod
    def _aggregate(
        videos: Sequence[PurchasedVideo],
    ) -> dict[str, tuple[int, int, int]]:
        grouped: dict[str, dict[str, Any]] = {}
        for video in videos:
            if not video.course_id:
                continue
            bucket = grouped.setdefault(
                video.course_id, {"count": 0, "duration": 0, "chapters": set()}
            )
            bucket["count"] += 1
            bucket["duration"] += video.duration_seconds
            if video.chapter_id:
                bucket["chapters"].add(video.chapter_id)
        return {
            course_id: (item["count"], item["duration"], len(item["chapters"]))
            for course_id, item in grouped.items()
        }

    def clear_cache(self) -> None:
        with self._lock:
            self._courses = ()
            self._videos = ()
            self._snapshot_at = 0.0


def _extract_list(
    payload: Any, keys: Sequence[str], *, nested: bool = False
) -> list[Mapping[str, Any]]:
    """从 `data.<key>` 取数组；detail 接口在 `data.videoList`。

    ``nested=True`` 时兼容 ``data.chapterList[].videoList`` 结构。
    """
    data = payload.get("data") if isinstance(payload, Mapping) else payload
    if not isinstance(data, Mapping):
        return []
    rows = _first_list(data, keys)
    if rows:
        return rows
    if nested:
        for value in data.values():
            if not isinstance(value, list):
                continue
            for item in value:
                if isinstance(item, Mapping):
                    found = _first_list(item, keys)
                    if found:
                        return found
    return []


def _first_list(source: Mapping[str, Any], keys: Sequence[str]) -> list[Mapping[str, Any]]:
    for key in keys:
        value = source.get(key)
        if isinstance(value, list):
            return [row for row in value if isinstance(row, Mapping)]
    return []


__all__ = ["PublicMbzCourseCatalog", "DEFAULT_BASE_URL"]
