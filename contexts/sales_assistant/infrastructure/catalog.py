"""浏览真实分类或直接查公开课程，外部请求失败时只读已同步的课程。"""

from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.models import (
    CatalogCourses,
    CourseInfo,
    CourseTree,
    Direction,
    Job,
)
from contexts.sales_assistant.domain.rules import name_key
from contexts.sales_assistant.infrastructure.sync_catalog import (
    MBZ_BASE_URL,
    MbzCourse,
    fetch_courses,
)
from contexts.sales_assistant.telemetry import outcomes
from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import Settings
from shared.infrastructure.db.models import Course
from shared.infrastructure.http import HttpClient
from shared.infrastructure.memory.port import MemoryPort

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
_COURSE_LIST = TypeAdapter(tuple[CourseInfo, ...])


class _Subject(BaseModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)


class _Parent(_Subject):
    children: list[_Subject] = Field(default_factory=list)


_SUBJECTS = TypeAdapter(list[_Parent])


@lru_cache(maxsize=1)
def local_tree() -> CourseTree:
    return CourseTree.model_validate_json(
        (DATA_DIR / "course_tree.json").read_text(encoding="utf-8")
    )


def _matches(
    items: tuple[CourseInfo, ...], query: str | None, by_id: bool
) -> tuple[CourseInfo, ...]:
    if query is None:
        return items
    exact_id = tuple(item for item in items if item.courseId == query)
    if exact_id or by_id:
        return exact_id
    key = name_key(query)
    if not key:
        return ()
    exact = tuple(item for item in items if key == name_key(item.title))
    return exact or tuple(item for item in items if key in name_key(item.title))


class CourseCatalog:
    def __init__(
        self,
        db: Session,
        settings: Settings,
        memory: MemoryPort | None = None,
        *,
        client: Callable[[], HttpClient] | None = None,
    ):
        self.db = db
        self.settings = settings
        self.memory = memory
        self.client = client or self._client
        url = settings.course_api_base_url.strip().rstrip("/")
        # 显式配置的旧版课程代理仍使用原 GET 协议。
        self.mbz = not url or urlsplit(url).hostname in {"mbz-edu.cn", "www.mbz-edu.cn"}
        self.remote_url = url or settings.mbz_base_url or MBZ_BASE_URL
        if self.mbz and not settings.mbz_public_catalog_enabled:
            self.remote_url = ""
        self.ttl = settings.mbz_public_catalog_cache_minutes * 60
        self.public_key = f"sales:public:{self.remote_url}"
        self.tree_key = f"sales:subjects:v5:{self.remote_url}"

    def _client(self) -> HttpClient:
        return HttpClient(
            self.remote_url,
            timeout=self.settings.course_api_timeout,
            retries=self.settings.course_api_retries,
        )

    def _get(self, path: str, **kwargs: Any) -> Any:
        with self.client() as client:
            payload = client.get_json(path, **kwargs)
        if self.mbz:
            if (
                not isinstance(payload, dict)
                or payload.get("success") is not True
                or payload.get("code") != 20000
                or not isinstance(payload.get("data"), dict)
            ):
                raise ExternalServiceError()
            return payload["data"]
        if isinstance(payload, dict) and "data" in payload:
            if payload.get("code", 0) != 0:
                raise ExternalServiceError()
            return payload["data"]
        return payload

    def _remote_tree(self) -> CourseTree:
        if not self.mbz:
            data = self._get("/getAllSubject")
            return CourseTree.model_validate(
                {"directions": data} if isinstance(data, list) else data
            )
        data = self._get("/eduservice/subject/getAllSubject")
        parents = _SUBJECTS.validate_python(data.get("list"))
        return CourseTree(
            directions=tuple(
                Direction(
                    id=parent.id,
                    name=parent.title,
                    jobs=tuple(Job(id=child.id, name=child.title) for child in parent.children),
                )
                for parent in parents
            )
        )

    def _cached_tree(self) -> CourseTree | None:
        if not self.memory or self.ttl <= 0 or not self.remote_url:
            return None
        cached = self.memory.get(self.tree_key)
        if cached:
            try:
                return CourseTree.model_validate_json(cached)
            except ValidationError:
                pass
        return None

    def known_tree(self) -> CourseTree:
        # 提示信息缺失时，仍允许直查公开课和处理其他咨询。
        try:
            return self._cached_tree() or local_tree()
        except (OSError, ValidationError):
            return CourseTree(directions=())

    def load_tree(self) -> tuple[CourseTree, bool]:
        if not self.remote_url:
            return local_tree(), False
        cached = self._cached_tree()
        if cached is not None:
            return cached, False
        try:
            tree = self._remote_tree()
        except (ExternalServiceError, ValidationError):
            outcomes.record("course_categories", False)
            return local_tree(), True
        outcomes.record("course_categories", True)
        if self.memory and self.ttl > 0:
            self.memory.set(self.tree_key, tree.model_dump_json(), ttl=self.ttl)
        return tree, False

    def _local(self, *, ids: tuple[str, ...] | None = None, degraded: bool) -> CatalogCourses:
        # 同步命令在一次完整分页成功后给所有行写入同一时间。保留旧记录供其他领域引用。
        latest = self.db.scalar(select(func.max(Course.syncedAt)))
        if latest is None:
            return CatalogCourses(degraded=True)
        statement = select(Course).where(Course.syncedAt == latest)
        if ids is not None:
            statement = statement.where(Course.courseId.in_(ids))
        rows = self.db.scalars(statement.order_by(Course.sortOrder, Course.courseId))
        found = {row.courseId: CourseInfo.model_validate(row, from_attributes=True) for row in rows}
        items = tuple(found[key] for key in (ids if ids is not None else found) if key in found)
        return CatalogCourses(items=self._available(items), degraded=degraded)

    def _remote_list(self, category: tuple[str, str] | None = None) -> tuple[CourseInfo, ...]:
        if self.mbz:
            with self.client() as client:
                return tuple(course.info() for course in fetch_courses(client, category=category))
        params = {"directionId": category[0], "jobId": category[1]} if category else {}
        payload = self._get("/getFrontCourseList", params=params)
        rows = payload.get("courses") if isinstance(payload, dict) else payload
        return tuple({item.courseId: item for item in _COURSE_LIST.validate_python(rows)}.values())

    def courses(self, direction: Direction, job: Job, *, use_local: bool = False) -> CatalogCourses:
        degraded = use_local
        if self.remote_url and not use_local:
            try:
                items = self._remote_list((direction.id, job.id))
            except (ExternalServiceError, ValidationError):
                outcomes.record("course_list", False)
                degraded = True
            else:
                outcomes.record("course_list", True)
                return CatalogCourses(items=self._with_intro(self._available(items)))
        # 仅离线浏览分类时使用同一父子分类的快照，不按岗位名称猜课程。
        placement = local_tree().job(job.id)
        if placement is None or placement[0].id != direction.id:
            return CatalogCourses(degraded=True)
        # 在线分类树只提供分类 ID。只有本地完整快照才用 courseIds 判定空分类。
        local_job = placement[1]
        if not local_job.courseIds:
            return CatalogCourses(
                degraded=degraded or "courseIds" not in local_job.model_fields_set
            )
        listing = self._local(ids=local_job.courseIds, degraded=degraded)
        if not listing.items:
            # 快照有课但同步批次里找不到，不能当作官网已确认的零门课。
            return CatalogCourses(degraded=True)
        return listing

    def _available(self, items: tuple[CourseInfo, ...]) -> tuple[CourseInfo, ...]:
        # 详情接口已明确移除的课程不能被先前缓存的列表和 SQLite 快照恢复。
        if not self.memory or self.ttl <= 0:
            return items
        return tuple(
            item for item in items if not self.memory.get(f"{self.public_key}:gone:{item.courseId}")
        )

    def _cached_list(self) -> tuple[CourseInfo, ...] | None:
        cached = self.memory.get(self.public_key) if self.memory and self.ttl > 0 else None
        if cached:
            try:
                return self._available(_COURSE_LIST.validate_json(cached))
            except ValidationError:
                pass
        return None

    def _with_intro(self, items: tuple[CourseInfo, ...]) -> tuple[CourseInfo, ...]:
        """只给本轮已核实的单门公开课补简介，不能用缓存补回下架课程或旧时长。"""
        if not self.mbz or len(items) != 1 or items[0].description:
            return items
        course = items[0]
        matches = _matches(self._cached_list() or (), course.courseId, by_id=True)
        if not matches or not matches[0].description:
            matches = self._local(ids=(course.courseId,), degraded=False).items
        if matches and name_key(matches[0].title) == name_key(course.title):
            return (course.model_copy(update={"description": matches[0].description}),)
        return items

    def _public_list(self) -> tuple[CourseInfo, ...]:
        cached = self._cached_list()
        if cached is not None:
            return cached
        items = self._remote_list()
        if self.memory and self.ttl > 0:
            self.memory.set(self.public_key, _COURSE_LIST.dump_json(items).decode(), ttl=self.ttl)
        return self._available(items)

    def _detail(self, course_id: str) -> tuple[CourseInfo, ...]:
        # 码帮主公开课 ID 是数字字符串，不把自由文本拼进请求路径。
        if not course_id.isascii() or not course_id.isdecimal() or len(course_id) > 64:
            return ()
        try:
            data = self._get(f"/eduservice/coursefront/getFrontCourseInfo/{course_id}")
        except ExternalServiceError as exc:
            if isinstance(exc.details, dict) and exc.details.get("status") == 404:
                return ()
            raise
        if "courseWebVo" not in data:
            raise ExternalServiceError()
        raw = data["courseWebVo"]
        if raw is None:
            return ()
        course = MbzCourse.model_validate(raw)
        if course.id != course_id:
            raise ExternalServiceError()
        return (course.info(),)

    def lookup(self, query: str | None, *, by_id: bool = False) -> CatalogCourses:
        """ID、标题和无筛选浏览不依赖分类树。正常空结果不能被本地旧记录覆盖。"""
        query = query.strip() if query is not None else None
        if query == "" or (by_id and query is None):
            return CatalogCourses()
        by_id = by_id or bool(query and query.isdecimal() and len(query) > 4)
        if self.remote_url:
            try:
                if self.mbz and by_id and query:
                    items = self._detail(query)
                    if self.memory and self.ttl > 0:
                        gone = f"{self.public_key}:gone:{query}"
                        if items:
                            self.memory.delete(gone)
                        else:
                            self.memory.set(gone, "1", ttl=self.ttl)
                else:
                    items = _matches(self._public_list(), query, by_id)
            except (ExternalServiceError, ValidationError):
                outcomes.record("course_lookup", False)
                cached = self._cached_list()
                if cached is not None:
                    return CatalogCourses(items=_matches(cached, query, by_id), degraded=True)
            else:
                outcomes.record("course_lookup", True)
                return CatalogCourses(items=self._with_intro(items))
        local = self._local(
            ids=(query,) if by_id and query else None, degraded=bool(self.remote_url)
        )
        return CatalogCourses(items=_matches(local.items, query, by_id), degraded=local.degraded)
