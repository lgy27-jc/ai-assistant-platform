"""把码帮主已购课程同步到本地 student_course（生产/联调通用）。

背景：v1.5 起「自主练习 / 章节考试」按 student_course 的已购记录做准入，
真实学生若没有已购记录会全部 403。本脚本从码帮主的已购接口
（getUsersCourseList，需登录 token）拉取已购课程，幂等写入 student_course。

已购接口是「当前账号」维度，没有按学生批量查询的参数，因此按学生逐个同步：
每个学生在配置里提供一套凭据（token 或手机号+密码），脚本逐个拉取并写入。

用法（项目根目录，先 conda activate assistant）：

  # 单个学生：凭据走环境变量（复用 .env 的 MBZ_* 配置）
  python -m scripts.sync_purchased_courses --student-id stu_1

  # 多个学生：JSON 映射文件
  python -m scripts.sync_purchased_courses --mapping students.json

students.json 格式（二选一：token 或 mobile+password）：
  {
    "stu_1": {"token": "..."},
    "stu_2": {"mobile": "138...", "password": "..."}
  }

说明：
- 只写 student_course 表，不删不是本脚本写入的记录（可安全重复运行）。
- 凭据不落库、不打印；只记录 token 长度。
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

from composition.purchased_catalog import PurchasedMbzCourseCatalog
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.db.models import StudentCourse
from shared.infrastructure.db.session import session_scope


class Credentials(BaseModel):
    """单个学生的码帮主凭据：token 或手机号+密码二选一。"""

    token: str | None = None
    mobile: str | None = None
    password: str | None = None

    def valid(self) -> bool:
        return bool((self.token or "").strip()) or bool(
            (self.mobile or "").strip() and (self.password or "").strip()
        )


def _catalog_for(settings: Settings, cred: Credentials) -> PurchasedMbzCourseCatalog:
    """按给定凭据构造已购目录（不改全局 settings）。"""
    overrides = dict(
        mbz_token="",
        mbz_member_mobile="",
        mbz_member_password="",
    )
    if cred.token and cred.token.strip():
        overrides["mbz_token"] = cred.token.strip()
    else:
        overrides["mbz_member_mobile"] = (cred.mobile or "").strip()
        overrides["mbz_member_password"] = (cred.password or "").strip()
    scoped = settings.model_copy(update=overrides)
    return PurchasedMbzCourseCatalog(settings=scoped)


def sync_student(
    student_id: str, cred: Credentials, settings: Settings, *, purge_missing: bool = False
) -> int:
    """同步单个学生的已购课程；返回已购课程数。"""
    catalog = _catalog_for(settings, cred)
    courses = catalog.list_purchased_courses()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with session_scope() as db:
        existing = {
            row.courseId: row
            for row in db.scalars(
                select(StudentCourse).where(StudentCourse.studentId == student_id)
            )
        }
        synced_ids: set[str] = set()
        for course in courses:
            cid = (course.course_id or "").strip()
            if not cid:
                continue
            synced_ids.add(cid)
            row = existing.get(cid)
            if row is None:
                db.add(
                    StudentCourse(
                        id=f"mbz_{student_id}_{cid}"[:64],
                        studentId=student_id,
                        courseId=cid,
                        purchasedAt=now,
                        syncedAt=now,
                    )
                )
            else:
                row.syncedAt = now
        # 默认只增不改：不删除历史已购记录，避免接口临时抖动导致误删。
        if purge_missing:
            for cid, row in existing.items():
                if cid not in synced_ids:
                    db.delete(row)
    return len(courses)


def _load_mapping(path: Path) -> dict[str, Credentials]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("--mapping 文件顶层必须是 JSON 对象")
    result: dict[str, Credentials] = {}
    for student_id, value in raw.items():
        if not isinstance(value, Mapping):
            raise ValueError(f"{student_id} 的凭据必须是对象")
        cred = Credentials.model_validate(dict(value))
        if not cred.valid():
            raise ValueError(f"{student_id} 的凭据无效（需 token 或 mobile+password）")
        result[str(student_id)] = cred
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="同步码帮主已购课程到 student_course")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--student-id", help="单个学生 ID（凭据走 MBZ_* 环境变量）")
    group.add_argument("--mapping", type=Path, help="学生→凭据 JSON 映射文件（多学生）")
    parser.add_argument(
        "--purge-missing",
        action="store_true",
        help="删除本地有、但接口已不再返回的已购记录（默认关闭，更安全）",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    if args.student_id:
        cred = Credentials(
            token=settings.mbz_token,
            mobile=settings.mbz_member_mobile,
            password=settings.mbz_member_password,
        )
        if not cred.valid():
            raise SystemExit("未配置 MBZ 凭据：请设置 MBZ_TOKEN 或 MBZ_MEMBER_MOBILE/MBZ_MEMBER_PASSWORD")
        targets = {args.student_id: cred}
    else:
        try:
            targets = _load_mapping(args.mapping)
        except (OSError, ValueError, ValidationError, json.JSONDecodeError) as exc:
            raise SystemExit(f"读取 --mapping 失败：{exc}") from None

    total = 0
    for student_id, cred in targets.items():
        try:
            count = sync_student(student_id, cred, settings, purge_missing=args.purge_missing)
        except Exception as exc:  # 单学生失败不阻断其余学生
            print(f"[FAIL] {student_id}: {type(exc).__name__}: {exc}")
            continue
        total += count
        print(f"[OK] {student_id}: 已购 {count} 门课程")
    print(f"同步完成：{len(targets)} 个学生，共 {total} 条已购课程记录")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
