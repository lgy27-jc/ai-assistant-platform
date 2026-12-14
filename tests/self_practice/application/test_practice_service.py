"""练习编排服务测试：配额、落库、判分、历史、章节考试。"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select

from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.domain.course import PurchasedCourse, PurchasedVideo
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
    ContentMissingError,
    DuplicateSubmitError,
    ForbiddenError,
    InternalError,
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


class RaisingGrading:
    def __init__(self, exc: Exception) -> None:
        self.exc = exc

    def grade(self, *, practiceId: str, question: Question, answer: Any) -> GradeResult:
        raise self.exc


class EmptyScoreGrading:
    """端口异常：空分但未标 manual、isCorrect 仍为 True。"""

    def grade(self, *, practiceId: str, question: Question, answer: Any) -> GradeResult:
        return GradeResult(
            questionId=question.id,
            isCorrect=True,
            score=None,
            maxScore=question.points,
            feedback="",
            needsManualReview=False,
        )


class WrongQuestionIdGrading:
    def grade(self, *, practiceId: str, question: Question, answer: Any) -> GradeResult:
        return GradeResult(
            questionId="other-question",
            isCorrect=True,
            score=question.points,
            maxScore=question.points,
            feedback="",
        )


class WrongMaxScoreGrading:
    def grade(self, *, practiceId: str, question: Question, answer: Any) -> GradeResult:
        return GradeResult(
            questionId=question.id,
            isCorrect=True,
            score=question.points,
            maxScore=question.points + 1,
            feedback="",
        )


@pytest.fixture()
def seeded(db_session, seed_purchase):
    db_session.add(Course(courseId="c_1", title="Python 基础"))
    seed_purchase(db_session, "stu_1", "c_1")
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


class FakeCourseCatalog:
    purchase_authoritative = True

    def __init__(self, videos: list[PurchasedVideo]) -> None:
        self.videos = videos
        seen: set[str] = set()
        self.courses = []
        for video in videos:
            if video.course_id and video.course_id not in seen:
                seen.add(video.course_id)
                self.courses.append(PurchasedCourse(course_id=video.course_id))

    def list_purchased_courses(self):
        return self.courses

    def list_purchased_videos(self):
        return self.videos


def _service(
    db_session,
    *,
    question_gen=None,
    grading=None,
    course_port=None,
) -> PracticeService:
    return PracticeService(
        repository=PracticeRepository(db_session),
        question_gen=question_gen or FakeQuestionGen(),
        settings=Settings(llm_provider="fake"),
        grading=grading,
        course_port=course_port,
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


def test_generate_practice_uses_course_document_directly(seeded):
    generator = FakeQuestionGen()
    service = _service(seeded, question_gen=generator)

    service.generate_practice(
        student_id="stu_1",
        course_document="前端提交内容",
        videos=[VideoRef(videoId="v1"), VideoRef(videoId="v2")],
    )

    # FR-012：后端直接读取前端提交的 courseDocument，不用本地 contentMd 覆盖。
    assert generator.calls[0]["courseDocument"] == "前端提交内容"


def test_generate_practice_allows_purchased_course(db_session, seed_purchase):
    """已购学员出题：有 student_course 记录时正常进入出题。"""
    db_session.add(Course(courseId="c_p", title="已购课"))
    db_session.add(
        Video(
            videoId="v_p",
            chapterId="ch_p",
            courseId="c_p",
            title="已购视频",
            contentMd="# 已购内容",
        )
    )
    seed_purchase(db_session, "stu_p", "c_p")
    db_session.commit()
    generator = FakeQuestionGen()
    service = _service(db_session, question_gen=generator)

    data = service.generate_practice(
        student_id="stu_p",
        course_document="# 已购内容",
        videos=[VideoRef(videoId="v_p")],
    )

    assert data["practiceId"].startswith("pr_")
    assert len(generator.calls) == 1


def test_generate_practice_rejects_unpurchased_course(seeded):
    """未购学员出题：403，且不调用出题模型。"""
    seeded.add(Course(courseId="c_2", title="未购课"))
    seeded.add(
        Video(
            videoId="v_unpurchased",
            chapterId="ch_2",
            courseId="c_2",
            title="未购视频",
            contentMd="# 未购内容",
        )
    )
    seeded.commit()
    generator = FakeQuestionGen()
    service = _service(seeded, question_gen=generator)

    with pytest.raises(ForbiddenError):
        service.generate_practice(
            student_id="stu_1",
            course_document="# 内容",
            videos=[VideoRef(videoId="v_unpurchased")],
        )
    assert generator.calls == []


def test_chapter_exam_rejects_unpurchased_course(seeded):
    """未购学员章节考试：403，且不调用出题模型。"""
    generator = FakeQuestionGen()
    service = _service(seeded, question_gen=generator)

    with pytest.raises(ForbiddenError):
        service.generate_chapter_exam(
            student_id="stu_1",
            chapter_id="ch_2",
            course_id="c_2",
            course_title="未购课",
            videos=[VideoSummary(videoId="v1", title="变量", summary="变量与类型")],
        )
    assert generator.calls == []


def test_available_videos_rejects_unpurchased_course(seeded):
    seeded.add(Course(courseId="c_2", title="未购课"))
    seeded.add(
        Video(
            videoId="v_unpurchased",
            chapterId="ch_2",
            courseId="c_2",
            title="未购视频",
            contentMd="# 未购内容",
        )
    )
    seeded.commit()
    service = _service(seeded)

    with pytest.raises(ForbiddenError):
        service.available_videos("stu_1", "c_2")


def test_external_purchased_catalog_cannot_authorize_without_local_record(
    db_session,
):
    """外部目录是后端账号数据，不能给某个登录学生授权。"""
    db_session.add(Course(courseId="c_ext", title="外部课"))
    db_session.add(
        Video(
            videoId="v_ext",
            chapterId="ch_ext",
            courseId="c_ext",
            title="外部视频",
            contentMd="# 外部内容",
        )
    )
    db_session.commit()
    catalog = FakeCourseCatalog(
        [
            PurchasedVideo(
                video_id="v_ext",
                course_id="c_ext",
                title="外部视频",
                content_md="# 外部内容",
            )
        ]
    )
    generator = FakeQuestionGen()
    service = _service(db_session, question_gen=generator, course_port=catalog)

    with pytest.raises(ForbiddenError):
        service.generate_practice(
            student_id="stu_no_purchase",
            course_id="c_ext",
            course_document="# 外部内容",
            videos=[VideoRef(videoId="v_ext")],
        )
    assert generator.calls == []


def test_list_courses_uses_only_local_purchases(db_session, seed_purchase):
    """外部目录里的课程不能出现在「我的已购课程」中。"""
    db_session.add_all(
        [
            Course(courseId="c_local", title="本地已购"),
            Course(courseId="c_ext", title="外部课"),
            Video(
                videoId="v_local",
                chapterId="ch_local",
                courseId="c_local",
                title="本地视频",
                contentMd="# 本地内容",
            ),
        ]
    )
    seed_purchase(db_session, "stu_local", "c_local")
    db_session.commit()
    catalog = FakeCourseCatalog(
        [PurchasedVideo(video_id="v_ext", course_id="c_ext", title="外部视频")]
    )
    service = _service(db_session, course_port=catalog)

    courses = service.list_courses("stu_local")["courses"]

    assert [course["courseId"] for course in courses] == ["c_local"]


def test_generate_practice_falls_back_to_external_course_document(seeded):
    generator = FakeQuestionGen()
    course_port = FakeCourseCatalog(
        [
            PurchasedVideo(
                video_id="v_ext",
                course_id="c_1",
                chapter_id="ch_1",
                title="外部视频",
                duration_seconds=100,
                summary="外部摘要",
                content_md="# 外部内容",
            )
        ]
    )
    service = _service(seeded, question_gen=generator, course_port=course_port)

    data = service.generate_practice(
        student_id="stu_1",
        course_document="",
        videos=[VideoRef(videoId="v_ext")],
    )

    # 本地无缓存时使用外部接口 JSON 的 courseDocument。
    assert generator.calls[0]["courseDocument"] == "# 外部内容"
    assert data["warnings"] == []


def test_generate_practice_warns_when_fallback_content_missing(seeded):
    generator = FakeQuestionGen()
    course_port = FakeCourseCatalog(
        [PurchasedVideo(video_id="v_ext", course_id="c_1", title="外部视频")]
    )
    service = _service(seeded, question_gen=generator, course_port=course_port)

    # courseDocument 为空时才走缓存兜底；缺失视频写 warnings。
    data = service.generate_practice(
        student_id="stu_1",
        course_document="",
        videos=[VideoRef(videoId="v1"), VideoRef(videoId="v_ext")],
    )

    assert generator.calls[0]["courseDocument"] == "# 变量"
    assert any("v_ext" in warning for warning in data["warnings"])


def test_generate_practice_rejects_missing_content(seeded):
    # 视频属于已购课程，但没有任何出题内容。
    seeded.add(
        Video(
            videoId="v_missing",
            chapterId="ch_1",
            courseId="c_1",
            title="无正文",
            contentMd=None,
        )
    )
    seeded.commit()
    service = _service(seeded)

    with pytest.raises(ContentMissingError):
        service.generate_practice(
            student_id="stu_1",
            course_document="   ",
            videos=[VideoRef(videoId="v_missing")],
        )


def test_generate_practice_does_not_rotate_video_ids(seeded):
    service = _service(seeded)

    data = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1"), VideoRef(videoId="v2")],
    )

    rows = seeded.scalars(
        select(PracticeQuestion).where(
            PracticeQuestion.practiceId == data["practiceId"]
        )
    ).all()
    assert rows
    # Z05：来源不明时保持 None，不得按顺序轮转伪造 videoId。
    assert all(row.videoId is None for row in rows)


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
    result = service.grade(
        practice_id=generated["practiceId"],
        student_id="stu_1",
        answers=answers,
    )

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
        service.grade(
            practice_id=generated["practiceId"],
            student_id="stu_1",
            answers=answers,
        )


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
            student_id="stu_1",
            answers=[(first_question_id, [0])],
        )


def _answers(generated: dict[str, Any]) -> list[tuple[str, Any]]:
    return [
        (generated["questions"][0]["id"], [0, 2]),
        (generated["questions"][1]["id"], "我的作答"),
    ]


def test_grade_requires_student_id_and_ownership(seeded):
    service = _service(seeded, grading=FakeGrading())
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )
    answers = _answers(generated)

    with pytest.raises(BadRequestError):
        service.grade(practice_id=generated["practiceId"], answers=answers)
    with pytest.raises(BadRequestError):
        service.grade(
            practice_id=generated["practiceId"],
            student_id="  ",
            answers=answers,
        )
    with pytest.raises(ForbiddenError):
        service.grade(
            practice_id=generated["practiceId"],
            student_id="other",
            answers=answers,
        )

    seeded.expire_all()
    assert seeded.get(PracticeSession, generated["practiceId"]).status == "in_progress"
    assert seeded.scalars(select(PracticeAnswer)).all() == []


def test_invalid_question_points_aborts_before_claim(seeded):
    service = _service(seeded, grading=FakeGrading())
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )
    question_id = generated["questions"][0]["id"]
    seeded.get(PracticeQuestion, question_id).points = 0
    seeded.commit()

    with pytest.raises(InternalError):
        service.grade(
            practice_id=generated["practiceId"],
            student_id="stu_1",
            answers=_answers(generated),
        )

    seeded.expire_all()
    session = seeded.get(PracticeSession, generated["practiceId"])
    assert session.status == "in_progress"
    assert session.submitStartedAt is None
    assert seeded.scalars(select(PracticeAnswer)).all() == []


def test_internal_grading_error_releases_lock_and_allows_retry(seeded):
    service = _service(
        seeded,
        grading=RaisingGrading(InternalError("批改内部错误")),
    )
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )
    answers = _answers(generated)

    with pytest.raises(InternalError):
        service.grade(
            practice_id=generated["practiceId"],
            student_id="stu_1",
            answers=answers,
        )

    seeded.expire_all()
    session = seeded.get(PracticeSession, generated["practiceId"])
    assert session.status == "in_progress"
    assert session.submitStartedAt is None
    assert seeded.scalars(select(PracticeAnswer)).all() == []

    retry = _service(seeded, grading=FakeGrading())
    result = retry.grade(
        practice_id=generated["practiceId"],
        student_id="stu_1",
        answers=answers,
    )
    assert result["correctCount"] == 2


def test_active_submit_lease_returns_duplicate(seeded):
    service = _service(seeded, grading=FakeGrading())
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )
    seeded.expire_all()
    session = seeded.get(PracticeSession, generated["practiceId"])
    session.status = "submitting"
    session.submitStartedAt = utcnow().replace(microsecond=0)
    seeded.commit()

    with pytest.raises(DuplicateSubmitError):
        service.grade(
            practice_id=generated["practiceId"],
            student_id="stu_1",
            answers=_answers(generated),
        )
    assert seeded.scalars(select(PracticeAnswer)).all() == []


def test_expired_submit_lease_can_be_reclaimed(seeded):
    service = _service(seeded, grading=FakeGrading())
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )
    seeded.expire_all()
    session = seeded.get(PracticeSession, generated["practiceId"])
    session.status = "submitting"
    session.submitStartedAt = utcnow().replace(microsecond=0) - timedelta(seconds=601)
    seeded.commit()

    result = service.grade(
        practice_id=generated["practiceId"],
        student_id="stu_1",
        answers=_answers(generated),
    )

    assert result["correctCount"] == 2
    seeded.expire_all()
    assert seeded.get(PracticeSession, generated["practiceId"]).status == "submitted"


def test_empty_score_without_manual_is_failed_not_correct(seeded):
    service = _service(seeded, grading=EmptyScoreGrading())
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )

    result = service.grade(
        practice_id=generated["practiceId"],
        student_id="stu_1",
        answers=_answers(generated),
    )

    assert result["correctCount"] == 0
    assert all(item["isCorrect"] is False for item in result["results"])
    assert all(item["score"] is None for item in result["results"])
    assert all(item["needsManualReview"] is False for item in result["results"])

    rows = seeded.scalars(select(PracticeAnswer)).all()
    assert rows
    assert all(row.gradingStatus == "failed" for row in rows)
    assert all(row.isCorrect is False for row in rows)
    seeded.expire_all()
    assert seeded.get(PracticeSession, generated["practiceId"]).correctCount == 0


def test_question_id_mismatch_aborts(seeded):
    service = _service(seeded, grading=WrongQuestionIdGrading())
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )

    with pytest.raises(InternalError):
        service.grade(
            practice_id=generated["practiceId"],
            student_id="stu_1",
            answers=_answers(generated),
        )

    seeded.expire_all()
    assert seeded.get(PracticeSession, generated["practiceId"]).status == "in_progress"
    assert seeded.scalars(select(PracticeAnswer)).all() == []


def test_max_score_mismatch_aborts(seeded):
    service = _service(seeded, grading=WrongMaxScoreGrading())
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )

    with pytest.raises(InternalError):
        service.grade(
            practice_id=generated["practiceId"],
            student_id="stu_1",
            answers=_answers(generated),
        )

    seeded.expire_all()
    assert seeded.get(PracticeSession, generated["practiceId"]).status == "in_progress"
    assert seeded.scalars(select(PracticeAnswer)).all() == []


def test_blank_subjective_answer_skips_grading_adapter(seeded):
    grading = FakeGrading()
    service = _service(seeded, grading=grading)
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )

    result = service.grade(
        practice_id=generated["practiceId"],
        student_id="stu_1",
        answers=_answers(generated)[:1],
    )

    assert len(grading.calls) == 1
    assert result["results"][1]["score"] == 0.0
    assert result["fullScore"] == pytest.approx(100.0)
    assert result["results"][1]["feedback"] == "未作答"


@pytest.mark.parametrize("confirmed", [False, True])
@pytest.mark.parametrize("empty_list", [False, True])
def test_grade_rejects_blank_paper_regardless_of_confirmation(seeded, confirmed, empty_list):
    grading = FakeGrading()
    service = _service(seeded, grading=grading)
    generated = service.generate_practice(
        student_id="stu_1",
        course_document="# 内容",
        videos=[VideoRef(videoId="v1")],
    )

    with pytest.raises(BadRequestError):
        service.grade(
            practice_id=generated["practiceId"],
            student_id="stu_1",
            answers=[] if empty_list else [
                (generated["questions"][0]["id"], []),
                (generated["questions"][1]["id"], "  "),
            ],
            confirm_blank=confirmed,
        )

    session = seeded.get(PracticeSession, generated["practiceId"])
    assert session.status == "in_progress"
    assert session.submitStartedAt is None
    assert seeded.scalars(select(PracticeAnswer)).all() == []
    assert grading.calls == []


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
    result = service.grade(
        practice_id=generated["practiceId"],
        student_id="stu_1",
        answers=answers,
    )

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
        student_id="stu_1",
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


def test_chapter_exam_fills_summary_from_external_interface(seeded):
    generator = FakeQuestionGen()
    course_port = FakeCourseCatalog(
        [
            PurchasedVideo(
                video_id="v_ext",
                course_id="c_1",
                chapter_id="ch_1",
                title="外部视频",
                summary="外部摘要",
            )
        ]
    )
    service = _service(seeded, question_gen=generator, course_port=course_port)

    data = service.generate_chapter_exam(
        student_id="stu_1",
        chapter_id="ch_1",
        course_id="c_1",
        course_title="Python 基础",
        videos=[VideoSummary(videoId="v_ext", title="", summary="")],
    )

    passed = generator.calls[0]["videos"]
    assert passed[0].summary == "外部摘要"
    assert passed[0].title == "外部视频"
    assert data["practiceId"].startswith("pr_")


def test_chapter_exam_rejects_multiple_chapters(seeded):
    seeded.add_all(
        [
            Video(
                videoId="v_ch2",
                chapterId="ch_2",
                courseId="c_1",
                title="第二章视频",
                contentMd="# 第二章",
                summary="第二章摘要",
                sortOrder=3,
            )
        ]
    )
    seeded.commit()
    service = _service(seeded)

    with pytest.raises(BadRequestError):
        service.generate_chapter_exam(
            student_id="stu_1",
            chapter_id="ch_1",
            course_id="c_1",
            course_title="Python 基础",
            videos=[
                VideoSummary(videoId="v1", title="变量", summary="变量与类型"),
                VideoSummary(videoId="v_ch2", title="第二章", summary="第二章摘要"),
            ],
        )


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
