"""练习编排服务测试：配额、落库、判分、历史、章节考试。"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select

from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.infrastructure.repository import PracticeRepository
from contracts.practice import (
    GradeResult,
    Option,
    Question,
    QuestionCounts,
    QuestionType,
    VideoRef,
    VideoSummary,
)
from shared.common.exception import (
    BadRequestError,
    DuplicateSubmitError,
    ForbiddenError,
    LLMUnavailableError,
    QuotaExceededError,
)
from shared.common.util.date_util import utcnow
from shared.infrastructure.config import Settings
from shared.infrastructure.db.models.business import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)
from shared.infrastructure.db.models.sync_cache import (
    Course,
    StudentVideoProgress,
    Video,
)


def _questions() -> list[Question]:
    return [
        Question(
            id="q1",
            type=QuestionType.INDEFINITE,
            stem="以下哪些正确？",
            options=[
                Option(label="A", text="甲"),
                Option(label="B", text="乙"),
                Option(label="C", text="丙"),
                Option(label="D", text="丁"),
            ],
            referenceAnswer=[0, 2],
            explanation="解析",
        ),
        Question(
            id="q2",
            type=QuestionType.ESSAY,
            stem="说明实现步骤。",
            referenceAnswer=["步骤一", "步骤二"],
            explanation="解析",
        ),
    ]


class FakeQuestionGen:
    def __init__(self, questions: list[Question] | None = None) -> None:
        self.questions = questions or _questions()
        self.calls: list[dict[str, Any]] = []

    def plan_counts(self, contentLength: int, *, hasCodeBlock: bool = False, chapterExam: bool = False) -> QuestionCounts:
        return QuestionCounts(indefinite=1, essay=1)

    def generate_by_video(self, *, studentId: str, courseDocument: str, videos: list[VideoRef]) -> list[Question]:
        self.calls.append({"studentId": studentId, "courseDocument": courseDocument, "videos": videos})
        return [question.model_copy(deep=True) for question in self.questions]

    def generate_chapter_exam(
        self,
        *,
        studentId: str,
        chapterId: str,
        courseId: str,
        courseTitle: str,
        videos: list[VideoSummary],
    ) -> list[Question]:
        self.calls.append(
            {
                "studentId": studentId,
                "chapterId": chapterId,
                "courseId": courseId,
                "courseTitle": courseTitle,
                "videos": videos,
            }
        )
        return [question.model_copy(deep=True) for question in self.questions]


class FakeGrading:
    def __init__(self, *, manual: bool = False) -> None:
        self.manual = manual
        self.calls: list[dict[str, Any]] = []

    def grade(self, *, practiceId: str, question: Question, answer: Any) -> GradeResult:
        self.calls.append({"practiceId": practiceId, "questionId": question.id, "answer": answer})
        if self.manual:
            return GradeResult(
                questionId=question.id,
                isCorrect=False,
                score=None,
                maxScore=question.points,
                feedback="需要人工复核",
                needsManualReview=True,
            )
        return GradeResult(
            questionId=question.id,
            isCorrect=True,
            score=question.points,
            maxScore=question.points,
            feedback="正确",
        )


@pytest.fixture()
def seeded(db_session):
    db_session.add(Course(courseId="c_1", title="Python 基础"))
    db_session.add_all(
        [
            Video(
                videoId="v1",
                chapterId="ch_1",
                courseId="c_1",
                title="变量",
                durationSeconds=600,
                contentMd="# 变量",
                summary="变量与类型",
                sortOrder=1,
            ),
            Video(
                videoId="v2",
                chapterId="ch_1",
                courseId="c_1",
                title="函数",
                durationSeconds=600,
                contentMd="# 函数",
                summary="函数定义",
                sortOrder=2,
            ),
            StudentVideoProgress(
                id="p1",
                studentId="stu_1",
                videoId="v1",
                chapterId="ch_1",
                completedAt=utcnow(),
            ),
        ]
    )
    db_session.commit()
    return db_session


def _service(db_session, *, question_gen=None, grading=None) -> PracticeService:
    return PracticeService(
        repository=PracticeRepository(db_session),
        question_gen=question_gen or FakeQuestionGen(),
        settings=Settings(llm_provider="fake"),
        grading=grading,
    )


def test_available_videos_returns_all_videos(seeded):
    """产品确认默认全部视频视为已看完，不再按 student_video_progress 过滤。"""
    service = _service(seeded)
    data = service.available_videos("stu_1")
    assert [video["videoId"] for video in data["videos"]] == ["v1", "v2"]
    assert data["videos"][0]["contentMd"] == "# 变量"
    assert data["videos"][0]["contentMissing"] is False


def test_generate_practice_persists_points_and_session(seeded):
    generator = FakeQuestionGen()
    service = _service(seeded, question_gen=generator)

    data = service.generate_practice(
        student_id="stu_1",
        course_document="# 变量\n变量不需要声明类型。",
        videos=[VideoRef(videoId="v1"), VideoRef(videoId="v2")],
    )

    assert data["practiceId"].startswith("pr_")
    assert [question["id"] for question in data["questions"]] == [
        f"{data['practiceId']}-01",
        f"{data['practiceId']}-02",
    ]
    assert "referenceAnswer" not in data["questions"][0]

    session = seeded.get(PracticeSession, data["practiceId"])
    assert session is not None
    assert session.sessionType == "practice"
    assert session.courseId == "c_1"
    assert session.courseTitle == "Python 基础"
    assert session.videoIds == ["v1", "v2"]

    rows = seeded.scalars(
        select(PracticeQuestion).where(PracticeQuestion.practiceId == data["practiceId"])
    ).all()
    assert sum(row.points for row in rows) == pytest.approx(100.0)
    assert len(generator.calls) == 1


def test_generate_practice_respects_daily_quota(seeded):
    generator = FakeQuestionGen()
    service = _service(seeded, question_gen=generator)

    for _ in range(2):
        service.generate_practice(
            student_id="stu_1",
            course_document="# 内容",
            videos=[VideoRef(videoId="v1")],
        )

    with pytest.raises(QuotaExceededError):
        service.generate_practice(
            student_id="stu_1",
            course_document="# 内容",
            videos=[VideoRef(videoId="v1")],
        )
    assert len(generator.calls) == 2


def test_grade_persists_answers_and_blocks_duplicate(seeded):
    grading = FakeGrading()
    service = _service(seeded, grading=grading)
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )

    answers = [
        (generated["questions"][0]["id"], [0, 2]),
        (generated["questions"][1]["id"], "我的作答"),
    ]
    result = service.grade(practice_id=generated["practiceId"], answers=answers)

    assert result["totalScore"] == pytest.approx(100.0)
    assert result["fullScore"] == pytest.approx(100.0)
    assert result["correctCount"] == 2
    assert all(item["isCorrect"] for item in result["results"])
    assert len(grading.calls) == 2

    session = seeded.get(PracticeSession, generated["practiceId"])
    assert session.status == "submitted"
    assert session.submittedAt is not None
    assert len(seeded.scalars(select(PracticeAnswer)).all()) == 2

    with pytest.raises(DuplicateSubmitError):
        service.grade(practice_id=generated["practiceId"], answers=answers)


def test_grade_converts_unique_conflict_to_duplicate_submit(seeded):
    service = _service(seeded, grading=FakeGrading())
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )
    first_question_id = generated["questions"][0]["id"]
    seeded.add(
        PracticeAnswer(
            answerId="a_dup",
            practiceId=generated["practiceId"],
            questionId=first_question_id,
            studentId="stu_1",
            answerContent=[],
            isCorrect=False,
            score=0.0,
            maxScore=0.0,
            feedback="",
            gradingStatus="auto",
            answeredAt=utcnow(),
        )
    )
    seeded.commit()

    with pytest.raises(DuplicateSubmitError):
        service.grade(
            practice_id=generated["practiceId"],
            answers=[(first_question_id, [0])],
        )


def test_blank_subjective_answer_skips_grading_adapter(seeded):
    grading = FakeGrading()
    service = _service(seeded, grading=grading, question_gen=FakeQuestionGen([_questions()[1]]))
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )

    result = service.grade(practice_id=generated["practiceId"], answers=[])

    assert grading.calls == []
    assert result["totalScore"] == 0.0
    assert result["fullScore"] == pytest.approx(100.0)
    assert result["results"][0]["feedback"] == "未作答"


def test_manual_review_keeps_score_empty(seeded):
    grading = FakeGrading(manual=True)
    service = _service(seeded, grading=grading)
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )

    answers = [
        (generated["questions"][0]["id"], [0, 2]),
        (generated["questions"][1]["id"], "我的作答"),
    ]
    result = service.grade(practice_id=generated["practiceId"], answers=answers)

    assert result["totalScore"] == 0.0
    assert all(item["needsManualReview"] for item in result["results"])
    assert all(item["score"] is None for item in result["results"])

    answer = seeded.scalars(select(PracticeAnswer)).first()
    assert answer.gradingStatus == "manual"
    assert answer.score is None
    assert answer.isCorrect is False


def test_history_and_detail(seeded):
    grading = FakeGrading()
    service = _service(seeded, grading=grading)
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )
    service.grade(
        practice_id=generated["practiceId"],
        answers=[
            (generated["questions"][0]["id"], [0]),
            (generated["questions"][1]["id"], "作答"),
        ],
    )

    history = service.history(student_id="stu_1", session_type="practice")
    assert len(history["sessions"]) == 1
    assert history["sessions"][0]["practiceId"] == generated["practiceId"]

    detail = service.get_detail(practice_id=generated["practiceId"], student_id="stu_1")
    assert detail["status"] == "submitted"
    assert detail["questionCount"] == 2
    assert detail["items"][0]["reference"]
    assert detail["items"][0]["answer"] == [0]

    with pytest.raises(ForbiddenError):
        service.get_detail(practice_id=generated["practiceId"], student_id="other")


class FailingChapterExamGen(FakeQuestionGen):
    """模拟出题生产者判定题量不足后抛 503。"""

    def generate_chapter_exam(self, **kwargs):
        raise LLMUnavailableError("章节考试题目生成不完整，请稍后重试")


def test_chapter_exam_shortfall_does_not_persist_session(seeded):
    service = _service(seeded, question_gen=FailingChapterExamGen())

    with pytest.raises(LLMUnavailableError):
        service.generate_chapter_exam(
            student_id="stu_1",
            chapter_id="ch_1",
            course_id="c_1",
            course_title="Python 基础",
            videos=[VideoSummary(videoId="v1", title="变量", summary="变量与类型")],
        )

    # 残卷不落库、不占每日额度。
    assert seeded.scalars(select(PracticeSession)).all() == []


def test_chapter_exam_uses_course_metadata_and_rejects_empty_summaries(seeded):
    service = _service(seeded)
    data = service.generate_chapter_exam(
        student_id="stu_1",
        chapter_id="ch_1",
        course_id="c_1",
        course_title="Python 基础",
        videos=[
            VideoSummary(videoId="v1", title="变量", summary="变量与类型"),
            VideoSummary(videoId="v2", title="空", summary="  "),
        ],
    )

    session = seeded.get(PracticeSession, data["practiceId"])
    assert session.sessionType == "chapter_exam"
    assert session.chapterId == "ch_1"
    assert session.videoIds == ["v1"]

    with pytest.raises(BadRequestError):
        service.generate_chapter_exam(
            student_id="stu_1",
            chapter_id="ch_1",
            course_id="c_1",
            course_title="Python 基础",
            videos=[VideoSummary(videoId="v1", title="变量", summary=" ")],
        )
