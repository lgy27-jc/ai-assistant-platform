"""课件入库：真实课件切块统计 + 章号映射。"""

from pathlib import Path

from contexts.teaching_assistant.domain.chunking import DEFAULT_MAX_CHARS, DEFAULT_OVERLAP
from contexts.teaching_assistant.infrastructure.ingest import chapter_id_for, load_chunks

DOCS_DIR = Path(__file__).resolve().parents[3] / "data" / "docs"


def test_chapter_id_comes_from_filename_number():
    assert chapter_id_for(Path("01-python-basics.md"), 1) == "ch_py_1"
    assert chapter_id_for(Path("03-data-structures.md"), 9) == "ch_py_3"
    # 文件名没有序号时退回顺序号，保证 metadata 不为空
    assert chapter_id_for(Path("appendix.md"), 4) == "ch_py_4"


def test_real_docs_split_into_three_chapters():
    chunks = load_chunks(DOCS_DIR)

    assert {chunk.chapter_id for chunk in chunks} == {"ch_py_1", "ch_py_2", "ch_py_3"}
    assert all(chunk.heading_path for chunk in chunks)
    assert all(chunk.text.strip() for chunk in chunks)
    # 块长上限 = max_chars + overlap（重叠额外占用开头）
    assert all(
        len(chunk.text) <= DEFAULT_MAX_CHARS + DEFAULT_OVERLAP for chunk in chunks
    )


def test_real_docs_keep_section_titles_in_heading_path():
    chunks = load_chunks(DOCS_DIR)
    paths = {chunk.heading_path for chunk in chunks}

    assert any(path.startswith("Python 基础 > ") for path in paths)
    assert any("多态" in path for path in paths)
