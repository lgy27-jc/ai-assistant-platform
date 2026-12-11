"""课件 Markdown 切块规则（纯函数，无 IO）。

规则（对应 `怎么做.md` §3.2 第 1 步「标题 / 800 字 / 50 重叠」）：

1. 按二级标题切节，`# 一级标题` 作为章标题；
2. **每个块的第一行是出处标题**（`章 > 节`），再接正文——短问题（「魔术方法有哪些」）
   靠的就是这几个字；实测去掉标题后，这类问题会命中隔壁章节（见 README「切块」一节）；
3. 一节内按空行切段，段落依次装块，单块不超过 ``max_chars``（含标题行）；
4. 单段自身超长时按字符硬切（长代码块、长表格）；
5. 换块时把上一块末尾 ``overlap`` 个字符带到下一块开头，避免跨块问题断在中间。

代码围栏（``` 或 ~~~）内的 `#` 不算标题，否则 Python 注释会把文档切碎。

块长上限仍是 ``max_chars``：标题行会先占用预算，重叠片段装不下时自动截短。
"""

import re
from dataclasses import dataclass

from .models import Chunk

DEFAULT_MAX_CHARS = 800
DEFAULT_OVERLAP = 50

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")
_PARAGRAPH = re.compile(r"\n\s*\n")


@dataclass
class _Section:
    """解析中间态：标题可变（遇到新标题就切换）。"""

    title: str
    lines: list[str]


def _parse_sections(markdown: str) -> tuple[str, list[_Section]]:
    """拆成（章标题，若干小节）。一级/二级标题开启新小节。"""
    chapter_title = ""
    sections: list[_Section] = []
    current = _Section(title="", lines=[])
    in_fence = False

    def flush() -> None:
        if any(line.strip() for line in current.lines):
            sections.append(_Section(current.title, list(current.lines)))
        current.lines.clear()

    for line in markdown.splitlines():
        if _FENCE.match(line):
            in_fence = not in_fence
            current.lines.append(line)
            continue

        if not in_fence:
            matched = _HEADING.match(line)
            if matched:
                level = len(matched.group(1))
                title = matched.group(2).strip()
                if level == 1 and not chapter_title:
                    chapter_title = title
                    flush()
                    current.title = title
                    continue
                if level <= 2:
                    flush()
                    current.title = title
                    continue

        current.lines.append(line)

    flush()
    return chapter_title, sections


def _pack(text: str, *, max_chars: int, overlap: int) -> list[str]:
    """把一节正文装成若干块，块间带 overlap 重叠。"""
    paragraphs = [p.strip() for p in _PARAGRAPH.split(text) if p.strip()]

    units: list[str] = []
    for paragraph in paragraphs:
        if len(paragraph) <= max_chars:
            units.append(paragraph)
        else:
            units.extend(
                paragraph[start : start + max_chars]
                for start in range(0, len(paragraph), max_chars)
            )

    chunks: list[str] = []
    current = ""
    for unit in units:
        candidate = unit if not current else f"{current}\n\n{unit}"
        if len(candidate) <= max_chars:
            current = candidate
            continue

        if current:
            chunks.append(current)
            tail = current[-overlap:] if overlap > 0 else ""
            if tail:
                # 给 "\n\n" 留 2 个字符；装不下就截短重叠，保证块不超长
                room = max_chars - len(unit) - 2
                if room <= 0:
                    tail = ""
                elif len(tail) > room:
                    tail = tail[-room:]
            current = f"{tail}\n\n{unit}" if tail else unit
        else:
            current = unit

    if current:
        chunks.append(current)
    return chunks


def split_markdown(
    markdown: str,
    *,
    chapter_id: str,
    max_chars: int = DEFAULT_MAX_CHARS,
    overlap: int = DEFAULT_OVERLAP,
) -> list[Chunk]:
    """把一份课件 Markdown 切成带溯源信息的块。

    :param chapter_id: 章节 ID（如 `ch_py_1`），写入向量库 metadata。
    :param max_chars: 单块正文字数上限。
    :param overlap: 相邻块的重叠字数。
    """
    if max_chars <= 0:
        raise ValueError("max_chars 必须为正数")
    if overlap < 0:
        raise ValueError("overlap 不能为负数")
    if overlap >= max_chars:
        raise ValueError("overlap 必须小于 max_chars，否则块永远装不下新内容")

    chapter_title, sections = _parse_sections(markdown)
    if not chapter_title:
        # 没有一级标题时退化为文件名无关的占位，保证 metadata 不为空
        chapter_title = chapter_id

    chunks: list[Chunk] = []
    for section in sections:
        body = "\n".join(section.lines).strip()
        if not body:
            continue
        heading_path = (
            chapter_title
            if not section.title or section.title == chapter_title
            else f"{chapter_title} > {section.title}"
        )
        # 标题行占用长度预算，保证最终块长仍不超过 max_chars
        budget = max_chars - len(heading_path) - 2
        if budget < max_chars // 2:
            # 标题异常长（正常课件不会）时不让预算塌陷成几个字
            budget = max_chars // 2
        for text in _pack(body, max_chars=budget, overlap=overlap):
            chunks.append(
                Chunk(
                    text=f"{heading_path}\n\n{text}",
                    chapter_id=chapter_id,
                    chapter_title=chapter_title,
                    heading_path=heading_path,
                )
            )
    return chunks
