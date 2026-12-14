"""从码帮主的公开课程列表补充项目的 course 缓存。"""

from datetime import datetime, timezone
from html.parser import HTMLParser
from math import floor
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.models import CourseInfo
from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import get_settings
from shared.infrastructure.db.models import Course
from shared.infrastructure.db.session import session_scope
from shared.infrastructure.http import HttpClient

MBZ_BASE_URL = "https://www.mbz-edu.cn"


class MbzCourse(BaseModel):
    model_config = ConfigDict(strict=True, str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=128)
    subjectParentId: str | None = None
    subjectId: str | None = None
    duration: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    description: str | None = None
    cover: str | None = Field(default=None, max_length=512)
    paixu: int | None = None

    def info(self) -> CourseInfo:
        return CourseInfo(
            courseId=self.id,
            title=self.title,
            description=_description(self.description),
            coverUrl=self.cover or None,
            durationMinutes=floor(self.duration / 60 + 0.5) if self.duration is not None else None,
        )


class MbzPage(BaseModel):
    model_config = ConfigDict(strict=True)

    current: int = Field(ge=1)
    total: int = Field(ge=0)
    pages: int = Field(ge=0)
    hasNext: bool
    items: list[MbzCourse]


class MbzResponse(BaseModel):
    model_config = ConfigDict(strict=True)

    success: Literal[True]
    code: Literal[20000]
    data: MbzPage


def _fetch_page(client: HttpClient, number: int, filters: dict[str, str]) -> MbzPage:
    payload = client.post_json(
        f"/eduservice/coursefront/getFrontCourseList/{number}/100/undefined",
        json_body=filters,
    )
    try:
        page = MbzResponse.model_validate(payload).data
    except ValidationError:
        raise ExternalServiceError(f"码帮主课程接口第 {number} 页响应格式异常") from None
    if (
        page.current != number
        or page.hasNext != (number < page.pages)
        or page.pages > max(1, page.total)
        or (page.total and (not page.pages or not page.items))
    ):
        raise ExternalServiceError(f"码帮主课程接口第 {number} 页的分页信息不一致")
    return page


def fetch_courses(
    client: HttpClient, *, category: tuple[str, str] | None = None
) -> tuple[MbzCourse, ...]:
    filters = {"subjectParentId": category[0], "subjectId": category[1]} if category else {}
    first = _fetch_page(client, 1, filters)
    courses = {course.id: course for course in first.items}
    for number in range(2, first.pages + 1):
        page = _fetch_page(client, number, filters)
        if (page.total, page.pages) != (first.total, first.pages):
            raise ExternalServiceError("码帮主课程目录在分页期间变动，请重试")
        courses.update((course.id, course) for course in page.items)
    if len(courses) != first.total:
        raise ExternalServiceError("码帮主课程目录去重后与接口总数不一致，请重试")
    if category and any(
        (item.subjectParentId and item.subjectParentId != category[0])
        or (item.subjectId and item.subjectId != category[1])
        for item in courses.values()
    ):
        raise ExternalServiceError("返回课程与请求的分类不一致")
    return tuple(courses.values())


class _DescriptionText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"br", "p", "div", "li", "tr"}:
            self.parts.append(" ")


def _description(html: str | None) -> str | None:
    if not html:
        return None
    parser = _DescriptionText()
    parser.feed(html)
    parser.close()
    return " ".join("".join(parser.parts).split()) or None


def store_courses(db: Session, courses: tuple[MbzCourse, ...]) -> int:
    if not courses:
        return 0
    table = Course.__table__
    dialect = db.get_bind().dialect.name
    synced_at = datetime.now(timezone.utc).replace(tzinfo=None)
    rows = []
    # 固定写入顺序，便于多次同步更新相同的主键。
    for course in sorted(courses, key=lambda item: item.id):
        info = course.info()
        rows.append(
            dict(
                course_id=course.id,
                title=course.title,
                description=info.description,
                cover_url=info.coverUrl,
                duration_minutes=info.durationMinutes,
                sort_order=course.paixu if course.paixu is not None else 0,
                synced_at=synced_at,
            )
        )

    update_columns = [key for key in rows[0] if key != "course_id"]
    if dialect == "sqlite":
        insert = sqlite_insert(table)
        statement = insert.on_conflict_do_update(
            index_elements=[table.c.course_id],
            set_={key: insert.excluded[key] for key in update_columns},
        )
    elif dialect == "mysql":
        insert = mysql_insert(table)
        statement = insert.on_duplicate_key_update(
            **{key: insert.inserted[key] for key in update_columns}
        )
    else:
        raise ValueError("课程同步支持 SQLite 和 MySQL")
    db.execute(statement, rows)
    return len(rows)


def main() -> None:
    settings = get_settings()
    try:
        with HttpClient(
            settings.mbz_base_url or MBZ_BASE_URL,
            timeout=settings.course_api_timeout,
            retries=settings.course_api_retries,
            # 码帮主为公网直连；关闭系统代理读取，避免开发机代理导致 TLS 握手失败。
            trust_env=False,
        ) as client:
            courses = fetch_courses(client)
    except ExternalServiceError as exc:
        raise SystemExit(exc.message) from None
    with session_scope() as db:
        count = store_courses(db, courses)
    print(f"已同步 {count} 门码帮主课程")


if __name__ == "__main__":
    main()
