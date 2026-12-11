"""出题适配器测试：FakeLLM 按 prompt 返回 JSON，不触网。"""

from __future__ import annotations

import json

import pytest

from contexts.exam_paper_generation.infrastructure.adapter import QuestionGenerationAdapter
from contexts.self_practice.domain.ports import QuestionType, VideoRef, VideoSummary
from shared.common.exception import (
    BadRequestError,
    ContentMissingError,
    LLMUnavailableError,
)
from shared.infrastructure.config import Settings
from shared.infrastructure.llm.fake import FakeLLMAdapter

CODE_BLOCK = """def process(items):
    total = 0
    for item in items:
        if item > 0:
            total += item
        else:
            total -= item
    average = total / len(items)
    result = []
    for value in items:
        result.append(value * 2)
    return {
        "total": total,
        "average": average,
        "result": result,
    }
"""

CONTENT = f"""# 数据处理

这段内容讲解如何遍历数据并累计结果。

```python
{CODE_BLOCK}
```
"""


def _responder(prompt: str, **_: object) -> str:
    if "不定项选择题" in prompt:
        return json.dumps(
            {
                "questions": [
                    {
                        "stem": "关于累计求和，下列说法正确的是？",
                        "options": [
                            {"label": "A", "text": "先初始化累加变量"},
                            {"label": "B", "text": "只能处理正数"},
                            {"label": "C", "text": "遍历时逐项累加"},
                            {"label": "D", "text": "不需要返回值"},
                        ],
                        "correctLabels": ["A", "C"],
                        "explanation": "累计求和需要初始化变量并逐项累加。",
                    }
                ]
            },
            ensure_ascii=False,
        )
    if "论述题" in prompt:
        return json.dumps(
            {
                "questions": [
                    {
                        "stem": "说明遍历累计的实现步骤。",
                        "referenceAnswer": ["初始化累加变量", "遍历每一项", "返回结果"],
                        "explanation": "考察循环与累加。",
                    }
                ]
            },
            ensure_ascii=False,
        )
    if "场景分析题" in prompt:
        return json.dumps(
            {
                "questions": [
                    {
                        "scenario": "你需要统计订单金额。",
                        "stem": "请给出实现思路。",
                        "referenceAnswer": ["初始化总额", "遍历订单并累加"],
                        "explanation": "考察场景迁移。",
                    }
                ]
            },
            ensure_ascii=False,
        )
    return "{}"


def _adapter(llm: FakeLLMAdapter) -> QuestionGenerationAdapter:
    return QuestionGenerationAdapter(llm=llm, settings=Settings(llm_provider="fake"))


def test_generate_by_video_produces_four_types_and_zero_points():
    adapter = _adapter(FakeLLMAdapter(responder=_responder))
    questions = adapter.generate_by_video(
        studentId="stu_1",
        courseDocument=CONTENT,
        videos=[VideoRef(videoId="v1"), VideoRef(videoId="v2")],
    )

    types = {question.type for question in questions}
    assert types == {
        QuestionType.INDEFINITE,
        QuestionType.ESSAY,
        QuestionType.CODE,
        QuestionType.SCENARIO,
    }
    assert all(question.points == 0 for question in questions)
    assert all(question.videoId in {"v1", "v2"} for question in questions)

    indefinite = next(q for q in questions if q.type is QuestionType.INDEFINITE)
    assert indefinite.referenceAnswer == [0, 2]
    code = next(q for q in questions if q.type is QuestionType.CODE)
    assert code.code and "___(" in code.code
    assert code.blanks == len(code.referenceAnswer)


def test_generate_chapter_exam_uses_summaries():
    adapter = _adapter(FakeLLMAdapter(responder=_responder))
    questions = adapter.generate_chapter_exam(
        studentId="stu_1",
        chapterId="ch_1",
        courseId="c_1",
        courseTitle="Python 基础",
        videos=[
            VideoSummary(videoId="v1", title="变量", summary="变量与类型"),
            VideoSummary(videoId="v2", title="循环", summary="for/while"),
        ],
    )
    assert questions
    assert {q.videoId for q in questions} <= {"v1", "v2"}
    assert all(q.points == 0 for q in questions)
    # 摘要里没有 ≥15 行代码块，代码题静默跳过。
    assert QuestionType.CODE not in {q.type for q in questions}


def test_empty_summaries_raise_bad_request():
    adapter = _adapter(FakeLLMAdapter(responder=_responder))
    with pytest.raises(BadRequestError):
        adapter.generate_chapter_exam(
            studentId="stu_1",
            chapterId="ch_1",
            courseId="c_1",
            courseTitle="Python 基础",
            videos=[VideoSummary(videoId="v1", title="变量", summary="  ")],
        )


def test_empty_course_document_raises_content_missing():
    adapter = _adapter(FakeLLMAdapter(responder=_responder))
    with pytest.raises(ContentMissingError):
        adapter.generate_by_video(
            studentId="stu_1",
            courseDocument="   ",
            videos=[VideoRef(videoId="v1")],
        )


def test_all_llm_types_failing_raises_unavailable():
    # 没有代码块，所有题型都依赖 LLM；默认回复不是 JSON，重试后仍失败。
    adapter = _adapter(FakeLLMAdapter(default_reply="这不是 JSON"))
    with pytest.raises(LLMUnavailableError):
        adapter.generate_by_video(
            studentId="stu_1",
            courseDocument="只有文字，没有代码块。",
            videos=[VideoRef(videoId="v1")],
        )


def test_plan_counts_delegates():
    adapter = _adapter(FakeLLMAdapter())
    counts = adapter.plan_counts(1500, hasCodeBlock=False, chapterExam=False)
    assert counts.indefinite == 12
    assert counts.essay == 4
