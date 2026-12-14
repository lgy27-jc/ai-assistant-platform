"""既有课程系统（www.mbz-edu.cn）「已购课程」接口的防腐层实现。

接口来源《接口清单》：

- No.1 登录：``POST /educenter/member/login``，body ``{"mobile","password"}``
- No.9 已购课程：``POST /eduservice/coursefront/getUsersCourseList/{page}/{size}``，
  header 带 token，body ``{}``

响应实况（2026-12-11 抓包确认）::

    {"success": true, "code": 20000, "message": "成功",
     "data": {"videoList": [
        {"id": "...", "title": "1、seq2seq模型架构",
         "courseId": "1947866074820304898", "chapterId": "1949536597392482305",
         "duration": 431.019, "summary": "...", "courseDocument": "...",
         "sort": 1, "docTitle": "05_Transformer（第1部分）", "docUrl": "https://..."}
     ]}}

要点：这个接口返回的是**视频列表**，不是课程列表；视频自带 ``summary`` 与
``courseDocument``（教研预置课件正文，正是 FR-012 出题所需的上下文），
``duration`` 是带小数的秒数。响应里没有课程标题，因此课程实体只能按
``courseId`` 聚合、``title`` 留空，等课程接口（或前端课程选择器）补。

凭据按当前协作边界用环境变量注入（不进 ``shared`` 的 Settings，避免改公共配置）：

======================  ==========================================================
``MBZ_BASE_URL``        默认 ``https://www.mbz-edu.cn``
``MBZ_MEMBER_MOBILE``   登录账号
``MBZ_MEMBER_PASSWORD`` 登录密码
``MBZ_TOKEN``           可选：直接给现成 token 跳过登录（联调用）
``MBZ_TOKEN_HEADER``    可选：token 放在哪个请求头，默认 ``token``
``MBZ_PAGE_SIZE``       可选：每页条数，默认 8（与抓包的 ``/1/8`` 一致）
======================  ==========================================================

设计要点：
- token 进程内缓存 + 30 分钟过期；课程列表 401 时自动重登一次再重试；
- 翻页拉全量，遇到「本页条数不足」或「没有新条目」即停止，``_MAX_PAGES`` 兜底；
- 外部失败统一抛 ``ExternalServiceError``（50200），由路由层转标准响应（需求 11.1）。
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Mapping, Sequence
from functools import lru_cache
from typing import Any

from contexts.self_practice.domain.course import PurchasedCourse, PurchasedVideo
from shared.common.exception import ExternalServiceError
from shared.infrastructure.http.client import HttpClient
from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)

DEFAULT_BASE_URL = "https://www.mbz-edu.cn"
LOGIN_PATH = "/educenter/member/login"
COURSE_LIST_PATH = "/eduservice/coursefront/getUsersCourseList/{page}/{size}"

_DEFAULT_PAGE_SIZE = 8
_MAX_PAGES = 20
_TOKEN_TTL_SECONDS = 30 * 60

_TOKEN_KEYS = ("token", "gj_token", "gjToken", "accessToken", "access_token")
# 抓包实况：视频在 data.videoList；其余键位是不同接口的常见承载方式
_LIST_KEYS = ("videoList", "list", "records", "items", "rows", "courseList", "result", "content")

_VIDEO_ID_KEYS = ("id", "videoId", "video_id")
_COURSE_ID_KEYS = ("courseId", "course_id")
_CHAPTER_ID_KEYS = ("chapterId", "chapter_id")
# 带这些字段的行是视频行（实测 courseDocument / docUrl / videoSourceId 只出现在视频上）
_VIDEO_MARKER_KEYS = ("videoSourceId", "videoOriginalName", "docTitle", "docUrl", "courseDocument")
_COURSE_TITLE_KEYS = ("courseTitle", "courseName", "subjectTitle")
_TITLE_KEYS = ("title", "courseTitle", "courseName", "name", "subjectTitle")
_COVER_KEYS = ("cover", "coverImg", "coverUrl", "image", "img")
_DESC_KEYS = ("description", "intro", "brief")
_SUMMARY_KEYS = ("summary", "knowledgeSummary")
_CONTENT_KEYS = ("courseDocument", "contentMd", "content")
_SORT_KEYS = ("sort", "sortOrder", "sort_order")
_COUNT_KEYS = ("videoCount", "lessonNum", "chapterNum", "sectionNum")
_DURATION_KEYS = ("duration", "durationSeconds", "totalDuration", "totalDurationSeconds")


class MbzCourseClient:
    """按账号登录并查询已购课程 / 视频的外部接口客户端。"""

    purchase_authoritative = True

    def __init__(
        self,
        *,
        mobile: str = "",
        password: str = "",
        token: str = "",
        base_url: str = DEFAULT_BASE_URL,
        token_header: str = "token",
        page_size: int = _DEFAULT_PAGE_SIZE,
        timeout: float = 10.0,
        retries: int = 1,
        http: HttpClient | None = None,
    ) -> None:
        self._mobile = (mobile or "").strip()
        self._password = (password or "").strip()
        self._token_header = (token_header or "token").strip()
        self._page_size = max(int(page_size or _DEFAULT_PAGE_SIZE), 1)
        self._http = http or HttpClient(base_url=base_url, timeout=timeout, retries=retries)
        self._lock = threading.Lock()
        self._token = (token or "").strip()
        self._token_expire_at = (
            time.monotonic() + _TOKEN_TTL_SECONDS if self._token else 0.0
        )

    # ------------------------------------------------------------------ port
    def list_purchased_videos(self) -> Sequence[PurchasedVideo]:
        """拉取当前账号下全部课程视频（含摘要与课件正文）。"""
        videos: list[PurchasedVideo] = []
        seen: set[str] = set()
        for row in self._fetch_all_rows():
            video = _video_from_row(row)
            if video is None or video.video_id in seen:
                continue
            seen.add(video.video_id)
            videos.append(video)
        return videos

    def list_purchased_courses(self) -> Sequence[PurchasedCourse]:
        """已购课程：优先用响应里的课程实体，缺失时按 ``courseId`` 聚合视频。"""
        rows = self._fetch_all_rows()

        courses: list[PurchasedCourse] = []
        seen: set[str] = set()
        for row in rows:
            course = _course_from_row(row)
            if course is None or course.course_id in seen:
                continue
            seen.add(course.course_id)
            courses.append(course)
        if courses:
            return courses

        # 该接口只返回视频：按 courseId 聚合成课程（标题待课程接口补）
        return _courses_from_videos(rows)

    # --------------------------------------------------------------- internal
    def _fetch_all_rows(self) -> list[Mapping[str, Any]]:
        """翻页拉全量；本页条数不足或没有新条目即停止。"""
        rows: list[Mapping[str, Any]] = []
        seen: set[str] = set()
        for page in range(1, _MAX_PAGES + 1):
            payload = self._post(
                COURSE_LIST_PATH.format(page=page, size=self._page_size),
                {},
            )
            page_rows = _extract_rows(payload)
            added = 0
            for row in page_rows:
                key = _row_key(row)
                if key in seen:
                    continue
                seen.add(key)
                rows.append(row)
                added += 1
            if len(page_rows) < self._page_size or added == 0:
                break
        return rows

    def _post(self, path: str, body: Mapping[str, Any]) -> Any:
        """带 token 调用；401 时清缓存重登一次再试。"""
        try:
            return self._http.post_json(
                path,
                json_body=dict(body),
                headers=self._auth_headers(),
            )
        except ExternalServiceError as exc:
            if not _is_unauthorized(exc):
                raise
            logger.info("course api unauthorized, refreshing token")
            self._invalidate_token()
            return self._http.post_json(
                path,
                json_body=dict(body),
                headers=self._auth_headers(),
            )

    def _auth_headers(self) -> dict[str, str]:
        token = self._ensure_token()
        return {self._token_header: token} if token else {}

    def _ensure_token(self) -> str:
        with self._lock:
            if self._token and time.monotonic() < self._token_expire_at:
                return self._token
            if not (self._mobile and self._password):
                raise ExternalServiceError(
                    "已购课程接口未配置登录凭据，请设置 MBZ_MEMBER_MOBILE / "
                    "MBZ_MEMBER_PASSWORD 或 MBZ_TOKEN"
                )
            payload = self._http.post_json(
                LOGIN_PATH,
                json_body={"mobile": self._mobile, "password": self._password},
            )
            token = _extract_token(payload)
            if not token:
                raise ExternalServiceError(
                    "已购课程接口登录失败：响应中未找到 token",
                    details={"path": LOGIN_PATH},
                )
            self._token = token
            self._token_expire_at = time.monotonic() + _TOKEN_TTL_SECONDS
            return token

    def _invalidate_token(self) -> None:
        with self._lock:
            self._token = ""
            self._token_expire_at = 0.0


def build_course_client_from_env() -> MbzCourseClient | None:
    """按环境变量装配客户端；未配置凭据时返回 None（由调用方给出明确提示）。"""
    token = _env("MBZ_TOKEN")
    mobile = _env("MBZ_MEMBER_MOBILE")
    password = _env("MBZ_MEMBER_PASSWORD")
    if not token and not (mobile and password):
        return None
    page_size = _env("MBZ_PAGE_SIZE")
    return MbzCourseClient(
        mobile=mobile,
        password=password,
        token=token,
        base_url=_env("MBZ_BASE_URL", DEFAULT_BASE_URL),
        token_header=_env("MBZ_TOKEN_HEADER", "token"),
        page_size=int(page_size) if page_size.isdigit() else _DEFAULT_PAGE_SIZE,
    )


# --------------------------------------------------------------------- helpers
def _extract_token(payload: Any) -> str:
    """从登录响应里取 token；兼容 data.token / data.gj_token 等写法。"""
    candidates: list[Any] = []
    if isinstance(payload, Mapping):
        data = payload.get("data")
        if isinstance(data, Mapping):
            candidates.append(data)
        candidates.append(payload)
    for source in candidates:
        for key in _TOKEN_KEYS:
            value = source.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return ""


def _extract_rows(payload: Any) -> list[Mapping[str, Any]]:
    """取出数组；实测承载在 ``data.videoList``，其余键位兜底。"""
    data: Any = payload.get("data") if isinstance(payload, Mapping) else payload

    if isinstance(data, list):
        return [row for row in data if isinstance(row, Mapping)]
    if not isinstance(data, Mapping):
        return []

    for key in _LIST_KEYS:
        value = data.get(key)
        if isinstance(value, list):
            return [row for row in value if isinstance(row, Mapping)]
        if isinstance(value, Mapping):
            for nested_key in _LIST_KEYS:
                nested = value.get(nested_key)
                if isinstance(nested, list):
                    return [row for row in nested if isinstance(row, Mapping)]
    return []


def _row_key(row: Mapping[str, Any]) -> str:
    """翻页去重键：优先视频 id，其次课程 id，最后退化成整行字符串。"""
    for keys in (_VIDEO_ID_KEYS, _COURSE_ID_KEYS):
        value = _text(row, keys)
        if value:
            return value
    return str(sorted(row.items(), key=lambda item: item[0]))


def _video_from_row(row: Mapping[str, Any]) -> PurchasedVideo | None:
    """视频行 → ``PurchasedVideo``；缺 id/title 的行丢弃。"""
    video_id = _text(row, _VIDEO_ID_KEYS)
    title = _text(row, _TITLE_KEYS)
    if not video_id or not title:
        return None
    return PurchasedVideo(
        video_id=video_id,
        course_id=_text(row, _COURSE_ID_KEYS),
        chapter_id=_text(row, _CHAPTER_ID_KEYS),
        title=title,
        duration_seconds=_int(row, _DURATION_KEYS),
        summary=_text(row, _SUMMARY_KEYS),
        content_md=_text(row, _CONTENT_KEYS),
        sort_order=_int(row, _SORT_KEYS),
    )


def _course_from_row(row: Mapping[str, Any]) -> PurchasedCourse | None:
    """课程实体行 → ``PurchasedCourse``。

    这个接口返回的是**视频行**（带 ``videoSourceId`` / ``docTitle`` / ``chapterId``），
    不能把视频当成课程，所以：带视频标记或带 ``chapterId`` 的行一律跳过，
    课程标题只认 ``courseTitle / courseName / subjectTitle`` 这类显式字段。
    """
    course_id = _text(row, _COURSE_ID_KEYS)
    if not course_id:
        return None
    if any(_text(row, (key,)) for key in _VIDEO_MARKER_KEYS):
        return None
    if _text(row, _CHAPTER_ID_KEYS):
        return None

    title = _text(row, _COURSE_TITLE_KEYS) or _text(row, ("title", "name"))
    if not title:
        return None
    return PurchasedCourse(
        course_id=course_id,
        title=title,
        cover=_text(row, _COVER_KEYS),
        description=_text(row, _DESC_KEYS),
        video_count=_int(row, _COUNT_KEYS),
        duration_seconds=_int(row, _DURATION_KEYS),
    )


def _courses_from_videos(rows: Sequence[Mapping[str, Any]]) -> list[PurchasedCourse]:
    """按 ``courseId`` 聚合视频，得到课程级统计（标题留空，等课程接口补）。"""
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        course_id = _text(row, _COURSE_ID_KEYS)
        if not course_id:
            continue
        bucket = grouped.setdefault(
            course_id,
            {"videos": 0, "duration": 0, "chapters": set()},
        )
        bucket["videos"] += 1
        bucket["duration"] += _int(row, _DURATION_KEYS)
        chapter_id = _text(row, _CHAPTER_ID_KEYS)
        if chapter_id:
            bucket["chapters"].add(chapter_id)

    return [
        PurchasedCourse(
            course_id=course_id,
            title="",
            video_count=int(bucket["videos"]),
            duration_seconds=int(bucket["duration"]),
            chapter_count=len(bucket["chapters"]),
        )
        for course_id, bucket in grouped.items()
    ]


def _text(row: Mapping[str, Any], keys: Sequence[str]) -> str:
    for key in keys:
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, int) and not isinstance(value, bool):
            return str(value)
    return ""


def _int(row: Mapping[str, Any], keys: Sequence[str]) -> int:
    """取整（``duration`` 实测为 431.019 这类浮点秒）。"""
    for key in keys:
        value = row.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(round(value))
        if isinstance(value, str):
            text = value.strip()
            if text.isdigit():
                return int(text)
            try:
                return int(round(float(text)))
            except ValueError:
                continue
    return 0


def _is_unauthorized(exc: ExternalServiceError) -> bool:
    status = exc.details.get("status") if isinstance(exc.details, Mapping) else None
    return status == 401


@lru_cache(maxsize=1)
def _dotenv() -> Mapping[str, str]:
    """读取项目根 .env（若存在）；读不到就当空表，绝不报错。"""
    try:
        from dotenv import dotenv_values
    except ImportError:  # pragma: no cover - pydantic-settings 已带该依赖
        return {}
    try:
        return {key: value or "" for key, value in dotenv_values(".env").items()}
    except OSError:  # pragma: no cover - .env 不存在
        return {}


def _env(name: str, default: str = "") -> str:
    """先读环境变量，再回落到 .env，最后用默认值。"""
    value = (os.environ.get(name) or "").strip()
    if value:
        return value
    return (_dotenv().get(name) or default).strip()
