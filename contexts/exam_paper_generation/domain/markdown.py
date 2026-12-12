"""Markdown 清洗、长度统计与代码块提取（纯函数）。

需求背景（§8.3.14 / §8.3.15）：
- 视频内容由教研从课件 Markdown 复制而来，可能残留 Word/PPT 的项目符号、箭头、
  私有区字符与错位图片引用；
- 出题前先做确定性清洗，再交给 LLM，避免把格式噪声带进题干；
- 代码填空只统计 `` ``` `` 围栏代码块，并要求至少 15 行非空代码才出题。
"""

from __future__ import annotations

import re

# 围栏代码块：```python ... ``` / ``` ... ```
_FENCE_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
_INLINE_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_BULLET_RE = re.compile(r"^\s*(?:[•·●◦▪]|[-*+])\s+")
_HR_RE = re.compile(r"^\s*([-*_])\s*(?:\1\s*){2,}$")
_ARROW_ONLY_RE = re.compile(r"^[\s↑↓→←↔⇧⇩\-—–|]+$")
_PRIVATE_USE_RE = re.compile(r"[\ue000-\uf8ff]")


def _is_image_only(line: str) -> bool:
    return bool(_INLINE_IMAGE_RE.fullmatch(line.strip()))


def clean_markdown(text: str | None) -> str:
    """清洗课件 Markdown：保留标题与代码块，去格式噪声。

    只处理围栏代码块以外的内容，代码块原样保留，避免把 ``#``、``-`` 等
    代码符号误删。
    """
    if not text:
        return ""

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = (
        text.replace("​", "")
        .replace("‌", "")
        .replace("‍", "")
        .replace("﻿", "")
    )
    text = _PRIVATE_USE_RE.sub("", text)

    lines: list[str] = []
    in_code = False
    for raw in text.split("\n"):
        line = raw.rstrip()
        stripped = line.strip()

        if stripped.startswith("```"):
            in_code = not in_code
            lines.append(line)
            continue
        if in_code:
            lines.append(line)
            continue

        if not stripped:
            lines.append("")
            continue
        if _is_image_only(line):
            continue
        if _HR_RE.fullmatch(stripped):
            continue
        if _ARROW_ONLY_RE.fullmatch(stripped) and any(
            char in stripped for char in "↑↓→←↔⇧⇩"
        ):
            continue

        # 去掉 Word/PPT 的项目符号，但保留正文。
        line = _BULLET_RE.sub("", line).rstrip()
        lines.append(line)

    # 折叠连续空行，最多保留一个空行。
    collapsed: list[str] = []
    previous_blank = False
    for line in lines:
        if not line.strip():
            if previous_blank:
                continue
            previous_blank = True
            collapsed.append("")
        else:
            previous_blank = False
            collapsed.append(line)

    return "\n".join(collapsed).strip()


def extract_code_blocks(text: str | None) -> list[str]:
    """提取所有围栏代码块的代码正文（不含语言标记与围栏）。"""
    if not text:
        return []
    return [match.group(1).strip("\n") for match in _FENCE_RE.finditer(text)]


def important_line_count(code: str) -> int:
    """代码块的有效行数（忽略空行）。"""
    return sum(1 for line in (code or "").splitlines() if line.strip())


def has_code_block(text: str | None, *, min_lines: int = 15) -> bool:
    """是否含至少 ``min_lines`` 行非空代码的围栏代码块。"""
    return any(important_line_count(block) >= min_lines for block in extract_code_blocks(text))


def content_length(text: str | None) -> int:
    """内容长度：去掉空白后的字符数，用于题量映射（FR-014）。"""
    return len(re.sub(r"\s+", "", text or ""))


def strip_code_blocks(text: str | None) -> str:
    """去掉围栏代码块，供概念类题型（选择/论述/场景）使用。"""
    return _FENCE_RE.sub("", text or "")


def fuse_video_summaries(videos: list[object]) -> str:
    """把章节下各视频的「标题 + 摘要」融合成一份出题上下文（FR-037）。

    跳过空摘要；没有可用摘要时返回空串，由调用方返回「暂无可考内容」。
    """
    sections: list[str] = []
    for video in videos:
        summary = (getattr(video, "summary", "") or "").strip()
        if not summary:
            continue
        title = (
            (getattr(video, "title", "") or "").strip()
            or (getattr(video, "videoId", "") or "").strip()
        )
        sections.append(f"## {title}\n{summary}")
    return "\n\n".join(sections)


def split_content(text: str | None, *, max_chars: int = 8000) -> list[str]:
    """按标题/空行把超长内容切成段落块（需求 11.4「按段落二次切分」）。

    典型课件远小于上限，只有合并多个视频或整章内容时才会触发切分。
    """
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    paragraphs = re.split(r"\n(?=#{1,6}\s)|\n{2,}", text)
    chunks: list[str] = []
    current: list[str] = []
    current_length = 0
    for paragraph in paragraphs:
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if current and current_length + len(paragraph) + 2 > max_chars:
            chunks.append("\n\n".join(current))
            current = []
            current_length = 0
        current.append(paragraph)
        current_length += len(paragraph) + 2
    if current:
        chunks.append("\n\n".join(current))
    return chunks or [text]
