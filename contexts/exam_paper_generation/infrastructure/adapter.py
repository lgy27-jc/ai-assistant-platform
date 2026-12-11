"""出题生产者：实现 ``contracts.practice.QuestionGenerationPort``。

设计要点：
- 题量、代码块检测、代码挖空全部用确定性代码完成；
- 只有选择/论述/场景三类题目交给 LLM，且统一走 ``chat_json``（失败重试一次）；
- 单题型失败只丢弃该题型，不阻塞其他题型；全部失败才抛 ``LLMUnavailableError``；
- 题量不足时按缺口补题（最多 ``_MAX_ATTEMPTS`` 轮）：章节考试补完仍不足
  直接抛 ``LLMUnavailableError``（503，不返回残卷）；自主练习按实际题量返回并记告警
  （需求 11.4 不阻塞）；
- ``Question.points`` 一律填 0，分值由 self_practice 用 shared 的 100 分制分配器赋值。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from contexts.exam_paper_generation.domain.code_blank import blank_code
from contexts.exam_paper_generation.domain.markdown import (
    clean_markdown,
    content_length,
    extract_code_blocks,
    fuse_video_summaries,
    has_code_block,
    important_line_count,
    split_content,
    strip_code_blocks,
)
from contexts.exam_paper_generation.domain.prompts import (
    BASE_SYSTEM,
    build_essay_prompt,
    build_indefinite_prompt,
    build_scenario_prompt,
)
from contexts.exam_paper_generation.domain.question_plan import (
    distribute_counts,
    plan_question_counts,
)
from contexts.exam_paper_generation.infrastructure.schemas import (
    LLMIndefiniteResponse,
    LLMScenarioResponse,
    LLMTextResponse,
)
from contracts.practice import (
    Option,
    Question,
    QuestionCounts,
    QuestionType,
    VideoRef,
    VideoSummary,
)
from shared.common.exception import BadRequestError, ContentMissingError, LLMUnavailableError
from shared.common.util.id_util import new_id
from shared.infrastructure.config import Settings
from shared.infrastructure.llm.json_chat import chat_json
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)

_MIN_CODE_LINES = 15
_MAX_CONTENT_CHARS = 8000
# 题量不足时的补题轮次（含首轮）：首轮够数时不会产生额外 LLM 调用。
_MAX_ATTEMPTS = 3


class QuestionGenerationAdapter:
    """出题端口的生产实现。"""

    def __init__(self, *, llm: LLMPort, settings: Settings) -> None:
        self._llm = llm
        self._settings = settings

    # ------------------------------------------------------------------ port
    def plan_counts(
        self,
        contentLength: int,
        *,
        hasCodeBlock: bool = False,
        chapterExam: bool = False,
    ) -> QuestionCounts:
        return plan_question_counts(
            contentLength,
            has_code_block=hasCodeBlock,
            chapter_exam=chapterExam,
        )

    def generate_by_video(
        self,
        *,
        studentId: str,
        courseDocument: str,
        videos: list[VideoRef],
    ) -> list[Question]:
        """按请求携带的 courseDocument 生成一套练习题目。

        说明：冻结 API 的 ``courseDocument`` 是「所选视频内容合并后的一份上下文」，
        因此这里做一次合并出题，再把题目按视频轮转标注 ``videoId``，用于学情聚合。
        """
        del studentId  # 生产者不依赖学员身份，保留参数是为了端口签名稳定。
        if not videos:
            raise BadRequestError("请选择至少一个视频")

        cleaned = clean_markdown(courseDocument)
        if not cleaned.strip():
            raise ContentMissingError("视频内容缺失，请联系教研补录")

        counts = plan_question_counts(
            content_length(cleaned),
            has_code_block=has_code_block(cleaned, min_lines=_MIN_CODE_LINES),
            chapter_exam=False,
        )
        questions = self._generate(cleaned, counts, [video.videoId for video in videos])
        _warn_shortfall(counts, questions)
        return questions

    def generate_chapter_exam(
        self,
        *,
        studentId: str,
        chapterId: str,
        courseId: str,
        courseTitle: str,
        videos: list[VideoSummary],
    ) -> list[Question]:
        """融合各视频 summary，生成固定 20/5/1/1 的章节考试。"""
        del studentId, chapterId, courseId, courseTitle
        if not videos:
            raise BadRequestError("该章节暂无可考内容")

        fused = fuse_video_summaries(videos)
        if not fused.strip():
            raise BadRequestError("该章节暂无可考内容")

        cleaned = clean_markdown(fused)
        counts = plan_question_counts(
            content_length(cleaned),
            has_code_block=has_code_block(cleaned, min_lines=_MIN_CODE_LINES),
            chapter_exam=True,
        )
        # 章节考试是「固定 20/5/1/1」的完整试卷：补题后仍不足必须拒绝，
        # 不返回残卷（端口契约 §6 / ACC-015）。
        questions = self._generate(cleaned, counts, [video.videoId for video in videos])
        gaps = _shortfall(counts, questions, include_code=True)
        if gaps:
            logger.warning("chapter exam question shortfall", shortfall="，".join(gaps))
            raise LLMUnavailableError("章节考试题目生成不完整，请稍后重试")
        return questions

    # ------------------------------------------------------------- internals
    def _generate(
        self,
        cleaned: str,
        counts: QuestionCounts,
        video_ids: list[str],
    ) -> list[Question]:
        # 概念类题型忽略代码块，只基于文字讲解出题（需求 §8.3.14）。
        concept_text = strip_code_blocks(cleaned).strip() or cleaned

        questions: list[Question] = []
        questions.extend(self._generate_indefinite(concept_text, counts.indefinite))
        questions.extend(self._generate_essay(concept_text, counts.essay))
        if counts.code > 0:
            code_question = self._build_code_question(cleaned)
            if code_question is not None:
                questions.append(code_question)
        questions.extend(self._generate_scenario(concept_text, counts.scenario))

        if not questions:
            raise LLMUnavailableError("出题失败，请稍后重试")

        self._assign_video_ids(questions, video_ids)
        return questions

    def _fill(
        self,
        count: int,
        request: Callable[[int], list[Question]],
    ) -> list[Question]:
        """按题型补齐题量：按缺口最多请求 ``_MAX_ATTEMPTS`` 轮。

        - 首轮够数时只有一次 LLM 调用，不产生额外成本；
        - 某一轮完全无产出说明模型已不可用，停止补题；
        - 按题干去重，避免补题轮次产生重复题。
        """
        questions: list[Question] = []
        seen: set[str] = set()
        for _ in range(_MAX_ATTEMPTS):
            missing = count - len(questions)
            if missing <= 0:
                break
            produced = request(missing)
            added = 0
            for question in produced:
                key = question.stem.strip()
                if not key or key in seen:
                    continue
                seen.add(key)
                questions.append(question)
                added += 1
            if added == 0:
                break
        return questions[:count]

    def _assign_video_ids(self, questions: list[Question], video_ids: list[str]) -> None:
        if not video_ids:
            return
        for index, question in enumerate(questions):
            if not question.videoId:
                question.videoId = video_ids[index % len(video_ids)]

    def _generate_indefinite(self, content: str, count: int) -> list[Question]:
        if count <= 0:
            return []

        chunks = split_content(content, max_chars=_MAX_CONTENT_CHARS)

        def request(missing: int) -> list[Question]:
            per_chunk = distribute_counts(missing, len(chunks))
            produced: list[Question] = []
            for chunk, chunk_count in zip(chunks, per_chunk, strict=True):
                if chunk_count <= 0:
                    continue
                data = chat_json(
                    self._llm,
                    build_indefinite_prompt(chunk, chunk_count),
                    system=BASE_SYSTEM,
                    schema=LLMIndefiniteResponse,
                    retries=1,
                    temperature=0.3,
                )
                if data is None:
                    logger.warning("indefinite generation failed", requested=chunk_count)
                    continue
                produced.extend(self._map_indefinite(data, chunk_count))
            return produced

        return self._fill(count, request)

    def _generate_essay(self, content: str, count: int) -> list[Question]:
        if count <= 0:
            return []

        chunks = split_content(content, max_chars=_MAX_CONTENT_CHARS)

        def request(missing: int) -> list[Question]:
            per_chunk = distribute_counts(missing, len(chunks))
            produced: list[Question] = []
            for chunk, chunk_count in zip(chunks, per_chunk, strict=True):
                if chunk_count <= 0:
                    continue
                data = chat_json(
                    self._llm,
                    build_essay_prompt(chunk, chunk_count),
                    system=BASE_SYSTEM,
                    schema=LLMTextResponse,
                    retries=1,
                    temperature=0.3,
                )
                if data is None:
                    logger.warning("essay generation failed", requested=chunk_count)
                    continue
                produced.extend(self._map_essay(data, chunk_count))
            return produced

        return self._fill(count, request)

    def _generate_scenario(self, content: str, count: int) -> list[Question]:
        if count <= 0:
            return []

        chunks = split_content(content, max_chars=_MAX_CONTENT_CHARS)

        def request(missing: int) -> list[Question]:
            per_chunk = distribute_counts(missing, len(chunks))
            produced: list[Question] = []
            for chunk, chunk_count in zip(chunks, per_chunk, strict=True):
                if chunk_count <= 0:
                    continue
                data = chat_json(
                    self._llm,
                    build_scenario_prompt(chunk, chunk_count),
                    system=BASE_SYSTEM,
                    schema=LLMScenarioResponse,
                    retries=1,
                    temperature=0.3,
                )
                if data is None:
                    logger.warning("scenario generation failed", requested=chunk_count)
                    continue
                produced.extend(self._map_scenario(data, chunk_count))
            return produced

        return self._fill(count, request)

    def _map_indefinite(self, data: LLMIndefiniteResponse, limit: int) -> list[Question]:
        questions: list[Question] = []
        for item in data.questions[:limit]:
            stem = item.stem.strip()
            if not stem:
                continue

            options: list[Option] = []
            for index, raw_option in enumerate(item.options):
                label = (raw_option.label or "").strip().upper() or "ABCD"[index]
                text = (raw_option.text or "").strip()
                if not text:
                    options = []
                    break
                options.append(Option(label=label, text=text))
            if len(options) != 4:
                continue
            label_to_index = {option.label: index for index, option in enumerate(options)}
            if len(label_to_index) != 4:
                continue

            correct: set[int] = set()
            for raw_label in item.correctLabels:
                label = str(raw_label).strip().upper()
                if label in label_to_index:
                    correct.add(label_to_index[label])
                elif label.isdigit() and 0 <= int(label) < len(options):
                    correct.add(int(label))
            if not correct:
                continue

            questions.append(
                Question(
                    id=new_id("q"),
                    type=QuestionType.INDEFINITE,
                    stem=stem,
                    options=options,
                    referenceAnswer=sorted(correct),
                    explanation=(item.explanation or "").strip(),
                    points=0.0,
                )
            )
        return questions

    def _map_essay(self, data: LLMTextResponse, limit: int) -> list[Question]:
        questions: list[Question] = []
        for item in data.questions[:limit]:
            stem = item.stem.strip()
            points = _as_points(item.referenceAnswer)
            if not stem or not points:
                continue
            questions.append(
                Question(
                    id=new_id("q"),
                    type=QuestionType.ESSAY,
                    stem=stem,
                    referenceAnswer=points,
                    explanation=(item.explanation or "").strip(),
                    points=0.0,
                )
            )
        return questions

    def _map_scenario(self, data: LLMScenarioResponse, limit: int) -> list[Question]:
        questions: list[Question] = []
        for item in data.questions[:limit]:
            scenario = item.scenario.strip()
            stem = item.stem.strip()
            points = _as_points(item.referenceAnswer)
            if not scenario or not stem or not points:
                continue
            questions.append(
                Question(
                    id=new_id("q"),
                    type=QuestionType.SCENARIO,
                    stem=stem,
                    scenario=scenario,
                    referenceAnswer=points,
                    explanation=(item.explanation or "").strip(),
                    points=0.0,
                )
            )
        return questions

    def _build_code_question(self, content: str) -> Question | None:
        blocks = [
            block
            for block in extract_code_blocks(content)
            if important_line_count(block) >= _MIN_CODE_LINES
        ]
        if not blocks:
            return None

        code_block = max(blocks, key=important_line_count)
        result = blank_code(code_block, blanks=1)
        if result is None:
            return None

        return Question(
            id=new_id("q"),
            type=QuestionType.CODE,
            stem="补全以下代码中的空缺部分，使代码逻辑完整。",
            code=result.code,
            blanks=len(result.answers),
            referenceAnswer=result.answers,
            explanation="根据原代码逻辑补全空缺的标识符。",
            points=0.0,
        )


def _count_by_type(questions: Sequence[Question]) -> dict[str, int]:
    """按题型统计实际题量（用于补题判定与日志）。"""
    counts = {question_type.value: 0 for question_type in QuestionType}
    for question in questions:
        counts[question.type.value] = counts.get(question.type.value, 0) + 1
    return counts


def _shortfall(
    counts: QuestionCounts,
    questions: Sequence[Question],
    *,
    include_code: bool = False,
) -> list[str]:
    """返回未达计划题量的题型描述。

    - 自主练习：代码填空按「有合格代码块才出、挖空失败静默跳过」处理
      （FR-015），默认不计入缺口；
    - 章节考试：代码填空是固定组成的一部分，``include_code=True`` 时计入。
    """
    actual = _count_by_type(questions)
    expected_pairs = [
        (QuestionType.INDEFINITE, counts.indefinite),
        (QuestionType.ESSAY, counts.essay),
        (QuestionType.SCENARIO, counts.scenario),
    ]
    if include_code:
        expected_pairs.append((QuestionType.CODE, counts.code))

    return [
        f"{question_type.value} {actual.get(question_type.value, 0)}/{expected}"
        for question_type, expected in expected_pairs
        if expected > 0 and actual.get(question_type.value, 0) < expected
    ]


def _warn_shortfall(counts: QuestionCounts, questions: Sequence[Question]) -> None:
    """自主练习补题后仍不足时记告警（需求 11.4：不阻塞，按实际题量返回）。"""
    gaps = _shortfall(counts, questions)
    if gaps:
        logger.warning("question shortfall", shortfall="，".join(gaps))


def _as_points(value: Any) -> list[str]:
    """把 LLM 给的主观点（字符串/数组/None）统一成非空字符串列表。"""
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    if isinstance(value, (list, tuple)):
        points = [str(item).strip() for item in value]
        return [point for point in points if point]
    return []
