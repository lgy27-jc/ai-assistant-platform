"""出题域纯函数测试：清洗、题量、摘要融合、代码挖空。"""

from __future__ import annotations

import re

import pytest
from pydantic import BaseModel

from contexts.exam_paper_generation.domain.code_blank import blank_code
from contexts.exam_paper_generation.domain.markdown import (
    clean_markdown,
    content_length,
    extract_code_blocks,
    fuse_video_summaries,
    has_code_block,
    split_content,
)
from contexts.exam_paper_generation.domain.question_plan import (
    distribute_counts,
    plan_question_counts,
)


def test_clean_markdown_removes_word_artifacts_and_keeps_code():
    raw = (
        "# 标题\n\n"
        "- 第一点\n"
        "• 第二点\n"
        "![image](a.png)\n"
        "---\n\n"
        "```python\n"
        "x = 1\n"
        "```\n"
    )
    cleaned = clean_markdown(raw)
    assert "第一点" in cleaned
    assert "第二点" in cleaned
    assert "•" not in cleaned
    assert "![image]" not in cleaned
    assert "```python" in cleaned
    assert "x = 1" in cleaned


def test_content_length_ignores_whitespace():
    assert content_length("a b\nc") == 3
    assert extract_code_blocks("```python\nprint(1)\n```") == ["print(1)"]


def test_has_code_block_requires_min_lines():
    code = "\n".join(f"value_{i} = {i}" for i in range(15))
    content = f"文字\n```python\n{code}\n```"
    assert has_code_block(content)
    assert not has_code_block("文字\n```python\nx = 1\n```")


def test_fuse_video_summaries_skips_empty():
    class Video(BaseModel):
        videoId: str
        title: str
        summary: str

    fused = fuse_video_summaries(
        [
            Video(videoId="v1", title="变量", summary="变量类型"),
            Video(videoId="v2", title="空", summary="  "),
            Video(videoId="v3", title="函数", summary="函数定义"),
        ]
    )
    assert "## 变量" in fused
    assert "函数定义" in fused
    assert "## 空" not in fused


@pytest.mark.parametrize(
    ("length", "indefinite", "essay"),
    [
        (0, 10, 3),
        (1499, 10, 3),
        (1500, 12, 4),
        (4000, 12, 4),
        (4001, 15, 5),
    ],
)
def test_plan_question_counts_by_length(length, indefinite, essay):
    counts = plan_question_counts(length)
    assert counts.indefinite == indefinite
    assert counts.essay == essay
    assert counts.code == 0
    assert counts.scenario == 1


def test_plan_chapter_exam_is_fixed():
    assert plan_question_counts(100, chapter_exam=True).model_dump() == {
        "indefinite": 20,
        "essay": 5,
        "code": 0,
        "scenario": 1,
    }
    assert plan_question_counts(100, has_code_block=True, chapter_exam=True).code == 1


def test_distribute_counts_keeps_total():
    assert distribute_counts(10, 3) == [4, 3, 3]
    assert distribute_counts(0, 3) == [0, 0, 0]


def test_split_content_keeps_total_text():
    text = "\n\n".join(["段落" * 100] * 5)
    chunks = split_content(text, max_chars=300)
    assert len(chunks) > 1
    assert sum(chunk.count("段落") for chunk in chunks) == 500


def test_blank_code_returns_placeholder_and_original_answer():
    code = (
        "def average(scores):\n"
        "    if not scores:\n"
        "        return 0.0\n"
        "    data = list(scores)\n"
        "    total = sum(data)\n"
        "    return total / len(data)\n"
    )
    result = blank_code(code, blanks=2)
    assert result is not None
    assert len(re.findall(r"___\(\d+\)___", result.code)) == 2
    assert len(result.answers) == 2
    assert all(answer in code for answer in result.answers)


def test_blank_code_returns_none_when_no_candidate():
    assert blank_code("", blanks=1) is None
    assert blank_code("x = 1", blanks=1) is None
