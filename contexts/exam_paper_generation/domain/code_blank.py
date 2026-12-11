"""代码填空题的确定性挖空（FR-015 / FR-037）。

原则：**答案取原代码，不编造**。从课件代码块中选核心标识符，按
``___(N)___`` 编号挖空；优先选择 return / 赋值 / 条件分支等有逻辑含义的标识符。

实现优先使用 Python ``tokenize``，避免把字符串、注释里的单词当作答案；
代码不完整或 tokenize 失败时退回正则匹配。
"""

from __future__ import annotations

import builtins
import io
import keyword
import re
import token as token_module
import tokenize
from dataclasses import dataclass

_SKIP_NAMES = {
    "self",
    "cls",
    "True",
    "False",
    "None",
    "__name__",
    "__main__",
    "__init__",
    "__repr__",
    "__str__",
    "__eq__",
    "__len__",
    "__add__",
} | set(keyword.kwlist)

_BUILTIN_NAMES = set(dir(builtins))
_PREFERRED_NAMES = {
    "print",
    "range",
    "len",
    "sum",
    "min",
    "max",
    "list",
    "dict",
    "set",
    "tuple",
    "int",
    "str",
    "float",
    "bool",
    "append",
    "insert",
    "remove",
    "pop",
    "get",
    "items",
}


@dataclass(frozen=True)
class CodeBlankResult:
    """挖空后的代码与逐空答案（答案按空位编号顺序）。"""

    code: str
    answers: list[str]


def _score_name(name: str, line: str) -> int | None:
    """给候选标识符打分；返回 None 表示不适合挖空。"""
    if name in _SKIP_NAMES or len(name) < 2:
        return None
    if name.startswith("__") and name.endswith("__"):
        return None

    stripped = line.strip()
    if stripped.startswith(("#", "@")):
        return None
    if re.match(r"^(from|import)\b", stripped):
        return None
    # 跳过 def / class 的名称本身，保留函数体。
    if re.match(
        rf"^(?:async\s+)?(?:def|class)\s+{re.escape(name)}\b",
        stripped,
    ):
        return None

    score = 0
    if len(name) >= 3:
        score += 1
    # 优先挖用户定义的变量/函数，内置函数只作为次要候选。
    score += -1 if name in _BUILTIN_NAMES else 1
    if name in _PREFERRED_NAMES:
        score += 2
    if "return" in stripped:
        score += 3
    if re.search(rf"\b{re.escape(name)}\s*(?:[-+*/%]=|=(?!=))", stripped):
        score += 2
    if re.search(r"\b(if|for|while|with|try|except)\b", stripped):
        score += 2
    return score


def _token_candidates(code: str) -> list[tuple[int, int, int, int, str]]:
    """返回 ``(score, row, col, end_col, name)`` 候选（row 从 1 开始）。"""
    lines = code.splitlines()
    candidates: list[tuple[int, int, int, int, str]] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(code).readline):
            if tok.type != token_module.NAME:
                continue
            row, col = tok.start
            end_row, end_col = tok.end
            if row < 1 or row > len(lines) or end_row != row or end_col <= col:
                continue
            line = lines[row - 1]
            score = _score_name(tok.string, line)
            if score is not None:
                candidates.append((score, row, col, end_col, tok.string))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return []
    return candidates


def _regex_candidates(code: str) -> list[tuple[int, int, int, int, str]]:
    candidates: list[tuple[int, int, int, int, str]] = []
    for row, line in enumerate(code.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "@")):
            continue
        if re.match(r"^(from|import)\b", stripped):
            continue
        for match in re.finditer(r"\b[A-Za-z_][A-Za-z0-9_]*\b", line):
            name = match.group(0)
            score = _score_name(name, line)
            if score is not None:
                candidates.append((score, row, match.start(), match.end(), name))
    return candidates


def blank_code(code: str | None, *, blanks: int = 1) -> CodeBlankResult | None:
    """从代码中确定性挖空 ``blanks`` 个标识符。

    :return: 挖空结果；候选不足或代码为空时返回 None（调用方静默跳过代码题）。
    """
    code = (code or "").strip("\n")
    if not code or blanks <= 0:
        return None

    candidates = _token_candidates(code) or _regex_candidates(code)
    if not candidates:
        return None

    # 同名标识符只保留评分最高的一次，避免同一答案重复出现。
    best_by_name: dict[str, tuple[int, int, int, int, str]] = {}
    for candidate in candidates:
        name = candidate[4]
        current = best_by_name.get(name)
        if current is None or candidate[0] > current[0]:
            best_by_name[name] = candidate

    selected = sorted(
        best_by_name.values(),
        key=lambda item: (-item[0], item[1], item[2]),
    )[:blanks]
    if not selected:
        return None

    # 按代码出现顺序编号，答案顺序与 ___(N)___ 一致。
    selected.sort(key=lambda item: (item[1], item[2]))
    answers = [item[4] for item in selected]

    lines = code.splitlines()
    replacements = list(enumerate(selected, start=1))
    # 从后往前替换，避免同一行前面的列偏移影响后面的位置。
    for number, (_, row, col, end_col, _) in sorted(
        replacements, key=lambda pair: (pair[1][1], pair[1][2]), reverse=True
    ):
        line = lines[row - 1]
        lines[row - 1] = line[:col] + f"___({number})___" + line[end_col:]

    return CodeBlankResult(code="\n".join(lines), answers=answers)
