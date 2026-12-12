"""把码帮主学院公开课程与封面同步到本地前端。

只抓公开课程列表；需要登录的“我的课程/学习时长”由浏览器登录态读取，不在此脚本。
封面 CDN 需要 Referer，否则 OSS 返回 403。

用法（项目根目录）：
    python -m scripts.sync_mbz_catalog
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import urlparse

import requests

BASE = "https://www.mbz-edu.cn"
LIST_PATH = "/eduservice/coursefront/getFrontCourseList/{page}/12/undefined"


def _clean_html(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", text.replace("&nbsp;", " ")).strip()


def sync(project_root: Path, *, timeout: float = 60) -> dict[str, object]:
    data_dir = project_root / "frontend" / "data"
    media_dir = project_root / "frontend" / "media" / "courses"
    data_dir.mkdir(parents=True, exist_ok=True)
    media_dir.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0", "Referer": BASE + "/"})
    courses: list[dict[str, object]] = []
    seen: set[str] = set()
    page = 1
    pages = 1
    while page <= pages:
        response = session.post(
            BASE + LIST_PATH.format(page=page), json={}, timeout=timeout
        )
        response.raise_for_status()
        payload = response.json()
        data = payload.get("data") or {}
        pages = int(data.get("pages") or 1)
        for item in data.get("items") or []:
            course_id = str(item.get("id") or "").strip()
            if not course_id or course_id in seen:
                continue
            seen.add(course_id)
            cover = str(item.get("cover") or "").strip()
            local_cover = ""
            if cover:
                suffix = Path(urlparse(cover).path).suffix.lower()
                if suffix not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
                    suffix = ".jpg"
                target = media_dir / (course_id + suffix)
                if not target.exists() or target.stat().st_size < 1024:
                    image = session.get(cover, timeout=timeout)
                    image.raise_for_status()
                    target.write_bytes(image.content)
                local_cover = target.relative_to(project_root / "frontend").as_posix()
            courses.append(
                {
                    "id": course_id,
                    "title": item.get("title") or "",
                    "description": _clean_html(str(item.get("description") or "")),
                    "cover": local_cover,
                    "price": item.get("price"),
                    "lessonNum": item.get("lessonNum"),
                    "duration": item.get("duration"),
                    "subjectId": item.get("subjectId"),
                    "subjectParentId": item.get("subjectParentId"),
                    "teacherId": item.get("teacherId"),
                    "buyCount": item.get("buyCount"),
                    "viewCount": item.get("viewCount"),
                    "gmtCreate": item.get("gmtCreate"),
                }
            )
        page += 1

    payload = {
        "source": BASE,
        "syncedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "courses": courses,
    }
    output = data_dir / "courses.json"
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"courses": len(courses), "output": str(output), "media": str(media_dir)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="同步码帮主学院公开课程与封面")
    parser.add_argument("--root", default=".", help="项目根目录")
    args = parser.parse_args(argv)
    stats = sync(Path(args.root).resolve())
    print(f"课程 {stats['courses']} 门，已写入 {stats['output']}，封面目录 {stats['media']}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
