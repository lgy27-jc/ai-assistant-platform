"""课程目录：一门课一个集合，集合名与章号前缀都由目录派生。"""

from contexts.teaching_assistant.infrastructure.catalog import (
    active_courses,
    collection_base,
    collection_bases,
    course_for,
)
from shared.infrastructure.config import Settings


def _settings() -> Settings:
    return Settings(teaching_collection="teaching_assistant_chunks")


def test_collection_base_keeps_python_name_and_suffixes_the_rest():
    # Python 是最早入库的课，集合名不能改——本地库和演示地址都在用它
    assert collection_base(course_for("python"), _settings()) == "teaching_assistant_chunks"
    assert (
        collection_base(course_for("agent"), _settings())
        == "teaching_assistant_chunks_agent"
    )


def test_unknown_folder_gets_sanitized_prefix():
    # 新增一门课只建目录也能入库，但章号前缀必须是 ASCII，否则 id 里是中文
    course = course_for("new-course")

    assert course.prefix == "newcourse"
    assert f"ch_{course.prefix}_1" == "ch_newcourse_1"


def test_active_courses_only_lists_folders_with_markdown(tmp_path):
    (tmp_path / "agent").mkdir()
    (tmp_path / "agent" / "01-a.md").write_text("# A\n\n正文", encoding="utf-8")
    (tmp_path / "git").mkdir()  # 空目录不算一门课

    slugs = [course.slug for course in active_courses(tmp_path)]

    assert "agent" in slugs
    assert "git" not in slugs
    # 根目录没有 md 时不该把 Python 基础算进来，否则每次检索白付一次向量化
    assert "python" not in slugs


def test_active_courses_includes_python_when_root_has_markdown(tmp_path):
    (tmp_path / "01-basics.md").write_text("# 基础\n\n正文", encoding="utf-8")

    slugs = [course.slug for course in active_courses(tmp_path)]

    assert slugs == ["python"]


def test_collection_bases_returns_one_base_per_active_course():
    bases = collection_bases(_settings(), docs_dir="data/docs")

    assert "teaching_assistant_chunks" in bases
    assert "teaching_assistant_chunks_agent" in bases
    assert len(bases) == len(set(bases))
