"""课程目录适配器，复用共享 HttpClient 与只读课程缓存。"""

from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.models import (
    CatalogCourses,
    CourseInfo,
    CourseTree,
    Direction,
    Job,
)
from contexts.sales_assistant.telemetry import outcomes
from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import Settings
from shared.infrastructure.db.models import Course
from shared.infrastructure.http import HttpClient
from shared.infrastructure.memory.port import MemoryPort

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
_COURSE_LIST = TypeAdapter(tuple[CourseInfo, ...])


@lru_cache(maxsize=1)
def local_tree() -> CourseTree:
    return CourseTree.model_validate_json(
        (DATA_DIR / "course_tree.json").read_text(encoding="utf-8")
    )


def _course_info(row: Course) -> CourseInfo:
    return CourseInfo(
        courseId=row.courseId,
        title=row.title,
        durationMinutes=row.durationMinutes,
        description=row.description,
        coverUrl=row.coverUrl,
    )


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
        url = settings.course_api_base_url
        # 码帮主由同步命令更新本地缓存，聊天无需等待上游分页查询。
        self.remote_url = "" if urlsplit(url).hostname in {"mbz-edu.cn", "www.mbz-edu.cn"} else url

    def _client(self) -> HttpClient:
        return HttpClient(
            self.remote_url,
            timeout=self.settings.course_api_timeout,
            retries=self.settings.course_api_retries,
        )

    def _get(self, path: str, **kwargs: Any) -> Any:
        # 保留方案，未接入真实课程接口联调。字段与鉴权由课程平台和组长确认。
        with self.client() as client:
            payload = client.get_json(path, **kwargs)
        if isinstance(payload, dict) and "data" in payload:
            if payload.get("code", 0) != 0:
                raise ExternalServiceError()
            return payload["data"]
        return payload

    def load_tree(self) -> tuple[CourseTree, bool]:
        if not self.remote_url:
            return local_tree(), False
        key = f"sales:catalog:{self.remote_url}"
        cached = self.memory.get(key) if self.memory else None
        if cached:
            return CourseTree.model_validate_json(cached), False
        try:
            payload = self._get("/getAllSubject")
            tree = CourseTree.model_validate(
                {"directions": payload} if isinstance(payload, list) else payload
            )
        except (ExternalServiceError, ValidationError):
            outcomes.record("course_categories", False)
            return local_tree(), True
        outcomes.record("course_categories", True)
        if self.memory:
            self.memory.set(key, tree.model_dump_json(), ttl=300)
        return tree, False

    def _local_courses(self, direction: Direction, job: Job, *, degraded: bool) -> CatalogCourses:
        synced = tuple(
            _course_info(row)
            for row in self.db.scalars(
                select(Course)
                .where(
                    Course.direction == direction.name,
                    Course.job == job.name,
                    Course.syncedAt.is_not(None),
                )
                .order_by(Course.sortOrder, Course.courseId)
            )
        )
        if synced:
            return CatalogCourses(items=synced, degraded=degraded)

        ids = job.courseIds
        if degraded:
            local_direction = local_tree().direction(direction.id)
            local_jobs = local_direction.jobs if local_direction else ()
            local_job = next((entry for entry in local_jobs if entry.id == job.id), None)
            ids = local_job.courseIds if local_job else ()
        if not ids:
            return CatalogCourses(degraded=degraded)
        found = {
            row.courseId: row
            for row in self.db.scalars(select(Course).where(Course.courseId.in_(ids)))
        }
        return CatalogCourses(
            items=tuple(_course_info(found[item]) for item in ids if item in found),
            degraded=degraded,
        )

    def courses(self, direction: Direction, job: Job, *, use_local: bool = False) -> CatalogCourses:
        if use_local or not self.remote_url:
            return self._local_courses(direction, job, degraded=use_local)
        try:
            payload = self._get(
                "/getFrontCourseList", params={"directionId": direction.id, "jobId": job.id}
            )
            rows = payload.get("courses") if isinstance(payload, dict) else payload
            items = _COURSE_LIST.validate_python(rows)
        except (ExternalServiceError, ValidationError):
            outcomes.record("course_list", False)
            return self._local_courses(direction, job, degraded=True)
        outcomes.record("course_list", True)
        return CatalogCourses(items=tuple({item.courseId: item for item in items}.values()))

    def lookup(self, name_or_id: str) -> tuple[CourseInfo, ...]:
        """按模型给出的单个课程名或 ID 查询已同步的正式字段。"""
        value = name_or_id.strip().lower()
        rows = self.db.scalars(
            select(Course)
            .where(or_(func.lower(Course.courseId) == value, func.lower(Course.title) == value))
            .order_by(Course.sortOrder, Course.courseId)
        )
        return tuple(_course_info(row) for row in rows)
