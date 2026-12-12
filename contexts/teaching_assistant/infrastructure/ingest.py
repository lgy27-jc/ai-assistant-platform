"""课件入库脚本：`data/docs/*.md` → 切块 → 向量库。

用法（在项目根目录）：

```bash
python -m contexts.teaching_assistant.infrastructure.ingest          # 全量重建
python -m contexts.teaching_assistant.infrastructure.ingest --check   # 只看统计，不写库
```

为什么是「先删后建」：向量库没有「按来源批量删除」的高层 API，
而 chunk id 是按顺序生成的，文档变短时旧尾巴会残留下来变成幽灵切片。
宁可整库重建（3 份课件、几十个块，CPU 上几秒），也不要留下查得到却已不存在的段落。
"""

import argparse
import logging
import re
from pathlib import Path

from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.vectorstore import build_collection, drop_collection

from ..domain.chunking import split_markdown
from ..domain.models import Chunk
from .catalog import Course, collection_base, course_for, folder_of

logger = logging.getLogger(__name__)

_CHAPTER_PREFIX = re.compile(r"^(\d+)[-_]")


def chapter_id_for(path: Path, fallback_index: int, prefix: str = "py") -> str:
    """`01-python-basics.md` -> `ch_py_1`；无法解析时用顺序号兜底。"""
    matched = _CHAPTER_PREFIX.match(path.stem)
    number = int(matched.group(1)) if matched else fallback_index
    return f"ch_{prefix}_{number}"


def load_course_chunks(docs_dir: str | Path) -> dict[Course, list[Chunk]]:
    """按课程分组切块：根目录是 Python 基础，每个子目录各是一门课。

    顺序固定（课程按目录名、文件按文件名），因为 chunk id 是按写入顺序生成的——
    顺序一变，重建后旧的 id 就指向别的段落。
    """
    root = Path(docs_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"课件目录不存在：{root.resolve()}")

    groups: list[tuple[Course, list[Path]]] = []
    root_files = sorted(root.glob("*.md"))
    if root_files:
        groups.append((course_for("python"), root_files))
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        files = sorted(folder.glob("*.md"))
        if files:
            groups.append((course_for(folder.name), files))

    resolved: dict[Course, list[Chunk]] = {}
    for course, files in groups:
        chunks: list[Chunk] = []
        for index, path in enumerate(files, 1):
            text = path.read_text(encoding="utf-8")
            chunks.extend(
                split_markdown(text, chapter_id=chapter_id_for(path, index, course.prefix))
            )
        resolved[course] = chunks

    if not resolved:
        raise FileNotFoundError(f"课件目录下没有 .md 文件：{root.resolve()}")
    return resolved


def load_chunks(docs_dir: str | Path) -> list[Chunk]:
    """读取全部课程的 Markdown 并切块（顺序同 `load_course_chunks`）。"""
    grouped = load_course_chunks(docs_dir)
    return [chunk for chunks in grouped.values() for chunk in chunks]



def ingest(
    settings: Settings | None = None,
    *,
    docs_dir: str | Path | None = None,
    rebuild: bool = True,
) -> dict[str, object]:
    """按课程分别切块入库（一门课一个集合），返回统计信息。"""
    settings = settings or get_settings()
    directory = Path(docs_dir or settings.docs_dir)

    grouped = load_course_chunks(directory)
    total = sum(len(chunks) for chunks in grouped.values())
    if not total:
        raise ValueError("没有切出任何块，请检查课件内容是否为空")

    per_course: list[dict[str, object]] = []
    for course, chunks in grouped.items():
        base = collection_base(course, settings)
        if rebuild:
            drop_collection(base, settings=settings)
        collection = build_collection(
            base,
            [chunk.text for chunk in chunks],
            settings=settings,
            metadatas=[chunk.metadata() for chunk in chunks],
        )
        per_course.append(
            {
                "course": course.slug,
                "title": course.title,
                "collection": collection,
                "docsDir": str(folder_of(course, directory)),
                "chunks": len(chunks),
                "chapters": len({chunk.chapter_id for chunk in chunks}),
            }
        )

    stats = {
        "docsDir": str(directory),
        "chunks": total,
        "chapters": sum(
            len({chunk.chapter_id for chunk in chunks}) for chunks in grouped.values()
        ),
        "courses": per_course,
        "embeddingProvider": settings.embedding_provider,
    }
    logger.info("teaching knowledge ingested", extra=stats)
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="课件切块入库（智能助教）")
    parser.add_argument("--docs-dir", default=None, help="课件目录，默认取 settings.docs_dir")
    parser.add_argument("--check", action="store_true", help="只切块统计，不写向量库")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    settings = get_settings()

    if args.check:
        grouped = load_course_chunks(args.docs_dir or settings.docs_dir)
        total = sum(len(chunks) for chunks in grouped.values())
        print(f"共 {total} 个切片：")
        for course, chunks in grouped.items():
            by_chapter: dict[str, int] = {}
            for chunk in chunks:
                by_chapter[chunk.chapter_id] = by_chapter.get(chunk.chapter_id, 0) + 1
            print(f"[{course.slug}] {course.title}：{len(by_chapter)} 章 / {len(chunks)} 块")
            for chapter_id, count in sorted(by_chapter.items()):
                print(f"  {chapter_id}: {count}")
        return 0

    stats = ingest(settings, docs_dir=args.docs_dir)
    print(f"入库完成：{stats['chapters']} 章 / {stats['chunks']} 个切片，"
          f"embedding={stats['embeddingProvider']}")
    for row in stats["courses"]:
        print(f"  {row['collection']}: {row['chapters']} 章 / {row['chunks']} 块")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
