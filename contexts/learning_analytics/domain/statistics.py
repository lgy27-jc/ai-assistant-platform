"""Aggregate graded answers without access to storage or the LLM."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from math import isfinite
from statistics import mean


@dataclass(frozen=True)
class AnswerFact:
    chapter_id: str | None
    chapter_title: str | None
    period_date: str | None
    question_type: str
    score: float
    max_score: float | None
    correct: bool
    feedback: str | None


@dataclass
class Counts:
    correct: int = 0
    total: int = 0

    def add(self, correct: bool) -> None:
        self.correct += correct
        self.total += 1

    @property
    def accuracy(self) -> float:
        return self.correct / self.total


@dataclass
class ChapterStats:
    title: str
    counts: Counts = field(default_factory=Counts)
    recent_feedback: list[str] = field(default_factory=list)


@dataclass
class LearningStats:
    overall_accuracy: float | None
    subjective_average: float | None
    chapters: dict[str, ChapterStats]
    trend: dict[tuple[str, str], Counts]

    def weak_chapters(self, threshold: float, limit: int) -> list[tuple[str, ChapterStats]]:
        ranked = sorted(
            (
                (chapter_id, chapter)
                for chapter_id, chapter in self.chapters.items()
                if chapter.counts.accuracy < threshold
            ),
            key=lambda item: (item[1].counts.accuracy, -item[1].counts.total, item[0]),
        )
        return ranked[:limit]


def summarize(answers: Iterable[AnswerFact]) -> LearningStats:
    """Answers are ordered from latest to oldest for attribution evidence."""
    overall = Counts()
    subjective_rates = []
    chapters: dict[str, ChapterStats] = {}
    trend: dict[tuple[str, str], Counts] = {}

    for answer in answers:
        overall.add(answer.correct)
        if (
            answer.question_type in {"essay", "scenario"}
            and answer.max_score is not None
            and isfinite(answer.max_score)
            and 0 <= answer.score <= answer.max_score
            and answer.max_score > 0
        ):
            subjective_rates.append(answer.score / answer.max_score)

        if not answer.chapter_id:
            continue
        chapter = chapters.setdefault(
            answer.chapter_id, ChapterStats(answer.chapter_title or answer.chapter_id)
        )
        chapter.counts.add(answer.correct)
        if not answer.correct and answer.feedback and len(chapter.recent_feedback) < 3:
            feedback = answer.feedback.strip()
            if feedback:
                chapter.recent_feedback.append(feedback)
        if answer.period_date:
            trend.setdefault((answer.period_date, answer.chapter_id), Counts()).add(answer.correct)

    return LearningStats(
        overall.accuracy if overall.total else None,
        mean(subjective_rates) if subjective_rates else None,
        chapters,
        trend,
    )
