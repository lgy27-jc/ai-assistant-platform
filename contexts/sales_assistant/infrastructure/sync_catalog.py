"""从码帮主的公开课程列表补充项目的 course 缓存。"""

from datetime import datetime, timezone
from html.parser import HTMLParser
from math import floor
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import get_settings
from shared.infrastructure.db.models import Course
from shared.infrastructure.db.session import session_scope
from shared.infrastructure.http import HttpClient

MBZ_BASE_URL = "https://www.mbz-edu.cn"

# 上游是课程分类，售前目录是岗位。只映射已核对的一级分类。
SUBJECT_PLACEMENTS = {
    "1934275035996008450": ("人工智能", "算法工程师"),
    "1934275036142809090": ("前端开发", "Web 前端工程师"),
    "1934275036251860994": ("后端开发", "Java 开发工程师"),
    "1934275036495130625": ("数据库开发", "数据库工程师"),
}


class MbzCourse(BaseModel):
    model_config = ConfigDict(strict=True, str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=128)
    subjectParentId: str | None = None
    duration: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    description: str | None = None
    cover: str | None = Field(default=None, max_length=512)
    paixu: int | None = None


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


def _fetch_page(client: HttpClient, number: int) -> MbzPage:
    payload = client.post_json(
        f"/eduservice/coursefront/getFrontCourseList/{number}/100/undefined",
        json_body={},
    )
    try:
        page = MbzResponse.model_validate(payload).data
    except ValidationError:
        raise ExternalServiceError(f"码帮主课程接口第 {number} 页响应格式异常") from None
    if page.current != number or page.hasNext != (number < page.pages):
        raise ExternalServiceError(f"码帮主课程接口第 {number} 页的分页信息不一致")
    return page


def fetch_courses(client: HttpClient) -> tuple[MbzCourse, ...]:
    first = _fetch_page(client, 1)
    courses = {course.id: course for course in first.items}
    for number in range(2, first.pages + 1):
        page = _fetch_page(client, number)
        if (page.total, page.pages) != (first.total, first.pages):
            raise ExternalServiceError("码帮主课程目录在分页期间变动，请重试")
        courses.update((course.id, course) for course in page.items)
    if len(courses) != first.total:
        raise ExternalServiceError("码帮主课程目录去重后与接口总数不一致，请重试")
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
        direction, job = SUBJECT_PLACEMENTS.get(course.subjectParentId, (None, None))
        rows.append(
            dict(
                course_id=course.id,
                title=course.title,
                direction=direction,
                job=job,
                description=_description(course.description),
                cover_url=course.cover or None,
                duration_minutes=(
                    floor(course.duration / 60 + 0.5) if course.duration is not None else None
                ),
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
            MBZ_BASE_URL,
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
