"""课件入库：分课程切块、章号映射。"""

from pathlib import Path

from contexts.teaching_assistant.domain.chunking import DEFAULT_MAX_CHARS, DEFAULT_OVERLAP
from contexts.teaching_assistant.infrastructure.ingest import (
    chapter_id_for,
    load_chunks,
    load_course_chunks,
)

DOCS_DIR = Path(__file__).resolve().parents[3] / "data" / "docs"


def test_chapter_id_comes_from_filename_number():
    assert chapter_id_for(Path("01-python-basics.md"), 1) == "ch_py_1"
    assert chapter_id_for(Path("03-data-structures.md"), 9) == "ch_py_3"
    # 文件名没有序号时退回顺序号，保证 metadata 不为空
    assert chapter_id_for(Path("appendix.md"), 4) == "ch_py_4"


def test_chapter_id_prefix_follows_course():
    # 两门课都有自己的第 1 章，前缀不分就会撞成同一个 chapterId
    assert chapter_id_for(Path("01-langgraph.md"), 1, "agent") == "ch_agent_1"
    assert chapter_id_for(Path("01-Redis.md"), 2, "ops") == "ch_ops_1"


def test_root_docs_stay_python_course():
    grouped = load_course_chunks(DOCS_DIR)
    python = next(course for course in grouped if course.slug == "python")

    assert {chunk.chapter_id for chunk in grouped[python]} == {
        "ch_py_1",
        "ch_py_2",
        "ch_py_3",
    }


def test_each_course_folder_gets_its_own_prefix():
    grouped = load_course_chunks(DOCS_DIR)
    slugs = {course.slug for course in grouped}

    assert {"python", "agent", "rag", "dl", "web", "git", "ops"} <= slugs
    for course, chunks in grouped.items():
        assert chunks
        assert all(chunk.chapter_id.startswith(f"ch_{course.prefix}_") for chunk in chunks)


def test_real_docs_keep_section_titles_in_heading_path():
    grouped = load_course_chunks(DOCS_DIR)
    python = next(course for course in grouped if course.slug == "python")
    paths = {chunk.heading_path for chunk in grouped[python]}

    assert any(path.startswith("Python 基础 > ") for path in paths)
    assert any("多态" in path for path in paths)

    # 新增课程用文件名标题当章名，溯源才看得出是哪份资料
    agent = next(course for course in grouped if course.slug == "agent")
    assert any(
        chunk.heading_path.startswith("大模型Agent > ") for chunk in grouped[agent]
    )


def test_all_courses_respect_chunk_size_limit():
    chunks = load_chunks(DOCS_DIR)

    # 24 份补充资料的量级：必须切成几百块，而不是几块巨型文本
    assert len(chunks) > 100
    assert all(chunk.text.strip() for chunk in chunks)
    assert all(
        len(chunk.text) <= DEFAULT_MAX_CHARS + DEFAULT_OVERLAP for chunk in chunks
    )
