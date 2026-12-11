"""切块规则：标题切分、长度上限、重叠、代码围栏保护。"""

import pytest

from contexts.teaching_assistant.domain.chunking import split_markdown

DOC = """# Python 基础

## 1. 变量与数据类型

Python 是动态类型语言：变量不需要声明类型。

## 2. 运算符与表达式

```python
# 这行是注释，不是标题
print(7 / 2)
```
"""


def test_split_by_heading_carries_trace_metadata():
    chunks = split_markdown(DOC, chapter_id="ch_py_1")

    assert len(chunks) == 2
    first = chunks[0]
    assert first.chapter_id == "ch_py_1"
    assert first.chapter_title == "Python 基础"
    assert first.heading_path == "Python 基础 > 1. 变量与数据类型"
    assert "动态类型" in first.text

    assert chunks[1].heading_path == "Python 基础 > 2. 运算符与表达式"
    assert "print(7 / 2)" in chunks[1].text


def test_hash_inside_code_fence_is_not_a_heading():
    """Python 注释以 # 开头，若被当成标题会把一份课件切成碎片。"""
    chunks = split_markdown(DOC, chapter_id="ch_py_1")
    titles = {chunk.heading_path for chunk in chunks}
    assert not any("这行是注释" in title for title in titles)


def test_chunk_text_starts_with_heading_line():
    """短问题靠标题命中，标题必须在被向量化的正文里（不是只在 metadata 里）。"""
    chunks = split_markdown(DOC, chapter_id="ch_py_1")
    for chunk in chunks:
        assert chunk.text.startswith(chunk.heading_path + "\n\n")


def test_long_section_is_split_with_overlap():
    body = "\n\n".join(f"第{i}段：" + "内容" * 120 for i in range(6))
    document = f"# 章\n\n## 节\n\n{body}"

    chunks = split_markdown(document, chapter_id="ch_1", max_chars=300, overlap=20)

    assert len(chunks) > 1
    # 块上限 = max_chars（标题行已计入预算）
    assert all(len(chunk.text) <= 300 for chunk in chunks)
    # 相邻块重叠：去掉标题行后，下一块正文以上一块末尾 20 字开头
    assert chunks[1].text.split("\n\n", 1)[1].startswith(chunks[0].text[-20:])


def test_overlap_must_be_smaller_than_max_chars():
    with pytest.raises(ValueError):
        split_markdown("# 章\n\n正文", chapter_id="ch_1", max_chars=50, overlap=50)


def test_missing_h1_falls_back_to_chapter_id():
    chunks = split_markdown("## 只有小节\n\n正文内容", chapter_id="ch_py_9")
    assert chunks[0].chapter_title == "ch_py_9"
    assert chunks[0].heading_path == "ch_py_9 > 只有小节"


def test_paragraph_longer_than_limit_is_hard_split():
    document = "# 章\n\n## 节\n\n" + "长" * 1000
    chunks = split_markdown(document, chapter_id="ch_1", max_chars=300, overlap=0)
    assert len(chunks) >= 4
    assert all(len(chunk.text) <= 300 for chunk in chunks)
