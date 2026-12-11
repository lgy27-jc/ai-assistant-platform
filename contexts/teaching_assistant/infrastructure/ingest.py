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

logger = logging.getLogger(__name__)

_CHAPTER_PREFIX = re.compile(r"^(\d+)[-_]")


def chapter_id_for(path: Path, fallback_index: int) -> str:
    """`01-python-basics.md` -> `ch_py_1`；无法解析时用顺序号兜底。"""
    matched = _CHAPTER_PREFIX.match(path.stem)
    number = int(matched.group(1)) if matched else fallback_index
    return f"ch_py_{number}"


def load_chunks(docs_dir: str | Path) -> list[Chunk]:
    """读取目录下全部 Markdown 并切块（按文件名排序，保证 id 稳定）。"""
    directory = Path(docs_dir)
    if not directory.is_dir():
        raise FileNotFoundError(f"课件目录不存在：{directory.resolve()}")

    files = sorted(directory.glob("*.md"))
    if not files:
        raise FileNotFoundError(f"课件目录下没有 .md 文件：{directory.resolve()}")

    chunks: list[Chunk] = []
    for index, path in enumerate(files, 1):
        text = path.read_text(encoding="utf-8")
        chunks.extend(
            split_markdown(text, chapter_id=chapter_id_for(path, index))
        )
    return chunks


def ingest(
    settings: Settings | None = None,
    *,
    docs_dir: str | Path | None = None,
    rebuild: bool = True,
) -> dict[str, object]:
    """切块并写入向量库，返回统计信息。"""
    settings = settings or get_settings()
    directory = docs_dir or settings.docs_dir

    chunks = load_chunks(directory)
    if not chunks:
        raise ValueError("没有切出任何块，请检查课件内容是否为空")

    if rebuild:
        drop_collection(settings.teaching_collection, settings=settings)

    collection = build_collection(
        settings.teaching_collection,
        [chunk.text for chunk in chunks],
        settings=settings,
        metadatas=[chunk.metadata() for chunk in chunks],
    )

    stats = {
        "collection": collection,
        "docsDir": str(directory),
        "chunks": len(chunks),
        "chapters": len({chunk.chapter_id for chunk in chunks}),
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
        chunks = load_chunks(args.docs_dir or settings.docs_dir)
        by_chapter: dict[str, int] = {}
        for chunk in chunks:
            by_chapter[chunk.chapter_id] = by_chapter.get(chunk.chapter_id, 0) + 1
        print(f"共 {len(chunks)} 个切片：")
        for chapter_id, count in sorted(by_chapter.items()):
            print(f"  {chapter_id}: {count}")
        return 0

    stats = ingest(settings, docs_dir=args.docs_dir)
    print(
        f"入库完成：集合 {stats['collection']}，"
        f"{stats['chapters']} 章 / {stats['chunks']} 个切片，"
        f"embedding={stats['embeddingProvider']}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
