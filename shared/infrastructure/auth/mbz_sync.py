"""登录后同步码帮主数据到本地（只写 student / student_course / chapter 三张表）。

设计：
- 用**学生自己的 token** 拉数据（getMemberInfo / getUsersCourseList / getFrontCourseInfo），
  不是后端单账号，数据归属正确。
- 只用 upsert（``INSERT ... ON CONFLICT DO UPDATE``）：单条 SQL、走主键索引、原子，
  避免“先查再插”的 N+1 竞态与性能问题。
- 只同步已购课程，不拉全站；同步失败不阻断登录，由调用方记日志。
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from shared.infrastructure.config import Settings
from shared.infrastructure.db.models import Chapter, Student, StudentCourse
from shared.infrastructure.http import HttpClient

PURCHASED_PATH = "/eduservice/coursefront/getUsersCourseList/{page}/{size}"
COURSE_INFO_PATH = "/eduservice/coursefront/getFrontCourseInfo/{course_id}"


@dataclass(frozen=True)
class SyncResult:
    student: int
    purchased: int
    chapters: int


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _rows(payload: Any) -> list[Mapping[str, Any]]:
    data = payload.get("data") if isinstance(payload, Mapping) else None
    if isinstance(data, Mapping):
        items = data.get("items") or data.get("list") or data.get("videoList") or []
    elif isinstance(payload, list):
        items = payload
    else:
        items = []
    return [row for row in items if isinstance(row, Mapping)]


def _upsert(db: Session, table, rows: list[dict[str, Any]], *, pk: str) -> int:
    """批量 upsert：一条 SQL 完成，存在则更新非主键列，不存在则插入。"""
    if not rows:
        return 0
    statement = sqlite_insert(table).values(rows)
    update = {col.name: statement.excluded[col.name] for col in table.c if col.name != pk}
    db.execute(statement.on_conflict_do_update(index_elements=[pk], set_=update))
    return len(rows)


def _fetch_purchased(http: HttpClient, settings: Settings, token: str) -> list[str]:
    """分页拉当前 token 账号的已购课程 ID。"""
    ids: list[str] = []
    seen: set[str] = set()
    size = max(int(settings.mbz_page_size or 8), 1)
    for page in range(1, 51):
        payload = http.post_json(
            PURCHASED_PATH.format(page=page, size=size),
            json_body={},
            headers={settings.mbz_token_header: token},
        )
        rows = _rows(payload)
        for row in rows:
            cid = str(row.get("id") or row.get("courseId") or "").strip()
            if cid and cid not in seen:
                seen.add(cid)
                ids.append(cid)
        if len(rows) < size:
            break
    return ids


def sync_after_login(
    db: Session,
    http: HttpClient,
    settings: Settings,
    *,
    token: str,
    student_id: str,
    nickname: str = "",
    is_vip: bool = False,
) -> SyncResult:
    """登录后同步三张表：student、student_course、chapter（按 course_id）。"""
    now = _now()

    # 1) student： upsert by student_id
    student_rows = [
        {
            "student_id": student_id,
            "name": nickname or None,
            "is_vip": bool(is_vip),
            "synced_at": now,
        }
    ]
    n_student = _upsert(db, Student.__table__, student_rows, pk="student_id")

    # 2) student_course：已购课程，upsert by 确定性主键 id
    course_ids = _fetch_purchased(http, settings, token)
    purchase_rows = [
        {
            "id": f"mbz_{student_id}_{cid}"[:64],
            "student_id": student_id,
            "course_id": cid,
            "purchased_at": now,
            "synced_at": now,
        }
        for cid in course_ids
    ]
    n_purchase = _upsert(db, StudentCourse.__table__, purchase_rows, pk="id")

    # 3) chapter：按每门已购 course_id 拉 videoList，按 chapterId 聚合后 upsert
    chapter_rows_by_pk: dict[str, dict[str, Any]] = {}
    for cid in course_ids:
        payload = http.get_json(
            COURSE_INFO_PATH.format(course_id=cid),
            headers={settings.mbz_token_header: token},
        )
        for video in _rows(payload):
            chapter_id = str(video.get("chapterId") or "").strip()
            if not chapter_id:
                continue
            existing = chapter_rows_by_pk.get(chapter_id)
            sort = video.get("sort")
            try:
                sort_i = int(sort) if sort is not None else 0
            except (TypeError, ValueError):
                sort_i = 0
            if existing is None:
                chapter_rows_by_pk[chapter_id] = {
                    "chapter_id": chapter_id,
                    "course_id": cid,
                    "title": str(video.get("docTitle") or video.get("title") or "章节")[:128],
                    "content_md": video.get("courseDocument") or None,
                    "sort_order": sort_i,
                    "synced_at": now,
                }
            else:
                # 同一章节多视频：内容拼接、sort 取最小值。
                extra = video.get("courseDocument")
                if extra and extra not in (existing.get("content_md") or ""):
                    existing["content_md"] = f"{existing.get('content_md') or ''}\n{extra}".strip()
                existing["sort_order"] = min(existing["sort_order"], sort_i)

    n_chapters = _upsert(db, Chapter.__table__, list(chapter_rows_by_pk.values()), pk="chapter_id")
    return SyncResult(student=n_student, purchased=n_purchase, chapters=n_chapters)
