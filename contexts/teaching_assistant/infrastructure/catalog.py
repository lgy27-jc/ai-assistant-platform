"""课程目录：一门课一个向量集合，章号前缀与集合名都从目录名派生。

**为什么按课程拆集合**：不同课程会撞同一批词——Redis 的 Set 与 Python 的 `set`、
SQL 的 `CASE WHEN` 与 Python 的 `if`、PyTorch 的 `__init__` 与 Python 的魔术方法。
放在一个集合里，这些「词面像、讲的不是一回事」的切片会互相抢 top1；拆开以后每门课
只在自己范围内比，合并时再按分数排序，跨课干扰只剩「分数可比」这一个风险。

**为什么 Python 不带后缀**：Python 基础是最早入库的一门课，集合名
`teaching_assistant_chunks` 已经在演示脚本和本地向量库里了，改名要连带清库；
其余课程用 `teaching_assistant_chunks_<slug>`，两者在检索层是同一个列表，调用方无感。

目录约定：`data/docs/*.md` 是 Python 基础，`data/docs/<slug>/*.md` 是其余课程。
新增一门课只要建目录、放 md，不需要改代码。
"""

import re
from dataclasses import dataclass
from pathlib import Path

from shared.infrastructure.config import Settings


@dataclass(frozen=True)
class Course:
    """一门课：目录名、章号前缀、展示名。"""

    slug: str
    prefix: str
    title: str
    folder: str  # `data/docs` 下的子目录；空串表示根目录（Python 基础）


COURSES: tuple[Course, ...] = (
    Course(slug="python", prefix="py", title="Python 基础", folder=""),
    Course(slug="agent", prefix="agent", title="大模型 Agent", folder="agent"),
    Course(slug="rag", prefix="rag", title="RAG 与向量检索", folder="rag"),
    Course(slug="dl", prefix="dl", title="深度学习", folder="dl"),
    Course(slug="web", prefix="web", title="Web 开发（Vue / MVC）", folder="web"),
    Course(slug="git", prefix="git", title="Git 版本控制", folder="git"),
    Course(slug="ops", prefix="ops", title="运维与部署", folder="ops"),
)

_BY_SLUG = {course.slug: course for course in COURSES}


def course_for(slug: str) -> Course:
    """按目录名取课程；未登记的新目录也能用，前缀取自目录名（去掉非字母数字）。"""
    known = _BY_SLUG.get(slug)
    if known is not None:
        return known
    prefix = re.sub(r"[^a-z0-9]+", "", slug.lower()) or "x"
    return Course(slug=slug, prefix=prefix, title=slug, folder=slug)


def folder_of(course: Course, docs_dir: str | Path) -> Path:
    root = Path(docs_dir)
    return root if not course.folder else root / course.folder


def active_courses(docs_dir: str | Path) -> list[Course]:
    """只返回「目录里真有 md」的课程。

    检索层用它决定查哪几个集合：查一个没建过的集合同样要付一次向量化
    （`search_similar` 先算 query 向量再判断集合在不在），所以列表要在装配时定好，
    不能靠检索时一个个试。
    """
    root = Path(docs_dir)
    if not root.is_dir():
        return list(COURSES)
    active = [
        course for course in COURSES if any(folder_of(course, root).glob("*.md"))
    ]
    # 目录里出现未登记的课程（新增一门课只放文件）时也别漏掉
    known_folders = {course.folder for course in COURSES if course.folder}
    for extra in sorted(p for p in root.iterdir() if p.is_dir()):
        if extra.name not in known_folders and any(extra.glob("*.md")):
            active.append(course_for(extra.name))
    return active


def collection_base(course: Course, settings: Settings) -> str:
    """课程对应的集合基名（真实集合名还会追加 `_d<维度>`）。"""
    if course.slug == "python":
        return settings.teaching_collection
    return f"{settings.teaching_collection}_{course.slug}"


def collection_bases(settings: Settings, docs_dir: str | Path | None = None) -> list[str]:
    """装配层用：当前有哪些课程，就有哪些集合。"""
    courses = active_courses(docs_dir or settings.docs_dir)
    return [collection_base(course, settings) for course in courses]
