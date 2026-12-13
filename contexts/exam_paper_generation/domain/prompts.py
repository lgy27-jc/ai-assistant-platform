"""出题 Prompt 模板（需求 §8.3.14）。

集中在一个文件，方便后续调整题型口径而不改适配器逻辑。
所有 Prompt 都要求模型只输出 JSON；具体解析与重试由 shared 的
``chat_json`` 负责（失败重试一次，仍失败则丢弃该题并记日志）。
"""

from __future__ import annotations

BASE_SYSTEM = (
    "你是资深的编程课程出题专家，熟悉 Python/Java/前端/数据库等课程。"
    "你必须只输出一个合法 JSON 对象，不要输出解释、前后缀或 Markdown 代码块标记。"
    "课程内容可能包含 OCR/转写错别字，请按正确语义理解并纠正，"
    "不要把错字照搬进题干、选项、参考答案或解析。"
)

_QUALITY_RULES = (
    "1. 题目必须严格基于给定课程内容，不得编造课程之外的知识。\n"
    "2. 概念类题型（选择/论述/场景）忽略代码块，只基于文字讲解出题。\n"
    "3. 题干、选项、参考答案使用简体中文；代码标识符保持原样。\n"
    "4. 不要重复同一知识点；难度以理解与应用为主。\n"
)


def build_indefinite_prompt(content: str, count: int) -> str:
    """不定项选择：4 选项、正确项 1 个或多个、干扰项基于常见误区。"""
    return f"""请基于下面的课程内容，生成 {count} 道不定项选择题。
要求：
{_QUALITY_RULES}5. 每题恰好 4 个选项，label 依次为 A/B/C/D；正确项 1 个或多个。
6. 干扰项要基于学习者常见误区，不要使用明显荒谬的选项。
7. 每题给出简短解析。
输出 JSON（不要 Markdown 代码块）：
{{"questions":[{{"stem":"题干","options":[{{"label":"A","text":"选项A"}},{{"label":"B","text":"选项B"}},{{"label":"C","text":"选项C"}},{{"label":"D","text":"选项D"}}],"correctLabels":["A","C"],"explanation":"解析"}}]}}
课程内容：
---
{content}
"""


def build_essay_prompt(content: str, count: int) -> str:
    """论述题：考察概念理解，参考答案 3–5 条要点。"""
    return f"""请基于下面的课程内容，生成 {count} 道论述题（简答题）。
要求：
{_QUALITY_RULES}5. 考察概念理解与原理说明，不要出成填空题。
6. 每题参考答案拆成 3–5 条可独立判分且不重复的文本要点。若顺序或条件关系本身是考点，完整保留该关系。
7. 每题给出简短解析。
输出 JSON（不要 Markdown 代码块）：
{{"questions":[{{"stem":"题干","referenceAnswer":["要点1","要点2","要点3"],"explanation":"解析"}}]}}
课程内容：
---
{content}
"""


def build_scenario_prompt(content: str, count: int = 1) -> str:
    """场景分析题：含角色/目标/约束，参考答案写成可判断的条件。"""
    return f"""请基于下面的课程内容，生成 {count} 道场景分析题。
要求：
{_QUALITY_RULES}5. 场景必须包含明确角色、目标与约束，贴近真实开发情境。
6. 参考答案拆成可独立判分且不重复的文本条件，接受满足同一组条件的不同解法。
   若先后顺序本身是考点，完整写出顺序要求。不同操作的属性分别写明。
7. 每题给出简短解析。
输出 JSON（不要 Markdown 代码块）：
{{"questions":[{{"scenario":"场景描述（角色/目标/约束）","stem":"请分析并给出方案","referenceAnswer":["条件1","条件2"],"explanation":"解析"}}]}}
课程内容：
---
{content}
"""
