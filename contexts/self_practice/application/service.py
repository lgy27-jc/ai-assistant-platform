"""自主练习 / 章节考试的用例编排。

职责边界：
- 本层只做流程编排、配额、重编号、100 分制赋分、判分与结果汇总；
- 出题交给 QuestionGenerationPort，判分交给 GradingPort；
- 持久化只依赖 PracticeRepositoryPort，不 import SQLAlchemy/ORM/具体仓储。
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from contexts.self_practice.domain.aggregation import summarize_grades
from contexts.self_practice.domain.answers import (
    is_blank_answer,
    normalize_answer,
)
from contexts.self_practice.domain.course import (
    CourseCatalogPort,
    PurchasedCourse,
    PurchasedVideo,
)
from contexts.self_practice.domain.grades import (
    blank_grade,
    manual_grade,
    normalize_grade_result,
    validate_question_points,
)
from contexts.self_practice.domain.points import assign_points, total_points
from contexts.self_practice.domain.question_view import (
    build_detail_item,
    build_grade_item,
    question_to_api,
)
from contexts.self_practice.domain.quota import ensure_daily_quota
from contexts.self_practice.domain.renumber import renumber_questions
from contexts.self_practice.domain.repository import (
    AnswerDraft,
    CourseView,
    DuplicatePracticeSubmission,
    PracticeRepositoryPort,
    PracticeSessionState,
    SessionDraft,
    SessionTotals,
    VideoView,
)
from contracts.practice import (
    GradeResult,
    GradingPort,
    Question,
    QuestionGenerationPort,
    VideoRef,
    VideoSummary,
)
from contracts.question_snapshot import SUBJECTIVE_TYPES, derive_rubric, validate_question_reference
from shared.common.exception import (
    BadRequestError,
    ContentMissingError,
    DuplicateSubmitError,
    ExternalServiceError,
    ForbiddenError,
    InternalError,
    LLMUnavailableError,
    NotFoundError,
)
from shared.common.util.date_util import utcnow
from shared.common.util.id_util import new_id
from shared.common.util.time_util import to_api_time
from shared.infrastructure.config import Settings
from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)

_SESSION_TYPES = {"practice", "chapter_exam"}
# 视频列表口径：completed = 已学完（自主练习）/ course = 课程全部（章节考试）
_VIDEO_SCOPES = {"completed", "course"}
# 组合根注入的公共目录（不代表已购）；该适配器由组长维护，不能在本上下文修改，
# 因此按类名排除，防止把公开课程当作已购课程。
_NON_PURCHASE_CATALOGS = frozenset({"PublicMbzCourseCatalog"})


class PracticeService:
    """练习/考试编排服务。"""

    def __init__(
        self,
        *,
        repository: PracticeRepositoryPort,
        settings: Settings,
        question_gen: QuestionGenerationPort | None = None,
        grading: GradingPort | None = None,
        course_port: CourseCatalogPort | None = None,
    ) -> None:
        self._repo = repository
        self._question_gen = question_gen
        self._settings = settings
        self._grading = grading
        self._course_port = course_port

    # ----------------------------------------------------------- 已购课程
    def list_courses(self, student_id: str | None = None) -> dict[str, Any]:
        """已购课程列表（FR-010 / FR-036 第一步：学生选择已购课程）。

        授权来源只有两类：
        - 真实已购目录（``purchase_authoritative = True``，外部 getUsersCourseList）；
        - 本地 ``student_course`` 同步表（按 studentId）。
        公共课程目录不是已购，不能出现在这里。
        """
        student_id = (student_id or "").strip() or None
        if student_id:
            logger.debug("list purchased courses", studentId=student_id)
        if not self._purchase_authoritative() and not student_id:
            raise BadRequestError("缺少 studentId")

        if self._purchase_authoritative():
            try:
                courses = list(self._course_port.list_purchased_courses())
            except ExternalServiceError:
                local = self._local_purchased_courses(student_id)
                if local:
                    logger.warning(
                        "purchased course api unavailable, fallback to local student_course"
                    )
                    return {"courses": [_course_view_to_api(course) for course in local]}
                raise
            items: list[dict[str, Any]] = []
            for course in courses:
                item = _course_to_api(course)
                # 外部接口只返回视频行时课程标题为空，回落到本地同步缓存补标题。
                if not item["title"]:
                    item["title"] = self._repo.get_course_title(course.course_id) or ""
                items.append(item)
            return {"courses": items}

        local = self._local_purchased_courses(student_id)
        return {"courses": [_course_view_to_api(course) for course in local]}

    # ----------------------------------------------------------- 可选视频
    def available_videos(
        self,
        student_id: str | None,
        course_id: str | None = None,
        *,
        scope: str = "completed",
    ) -> dict[str, Any]:
        """返回可选视频列表（只包含学员已购课程下的视频）。

        产品确认：不再依赖 ``student_video_progress``，**默认全部视频视为已看完**。
        - ``scope="completed"``（默认）：自主练习可选的全部视频（可按课程过滤）；
        - ``scope="course"``：课程下全部视频（含摘要），供章节考试聚合出题
          （FR-036），必须指定 ``courseId``。
        """
        if scope not in _VIDEO_SCOPES:
            raise BadRequestError("scope 只能是 completed 或 course")
        student_id = (student_id or "").strip() or None
        course_id = (course_id or "").strip() or None
        if scope == "course" and not course_id:
            raise BadRequestError("按课程拉取视频时必须提供 courseId")
        if student_id:
            logger.debug(
                "list available videos",
                studentId=student_id,
                courseId=course_id,
                scope=scope,
            )

        purchased_ids = self._purchased_course_ids(student_id)
        if course_id is not None and course_id not in purchased_ids:
            raise ForbiddenError("该课程未购买，无法练习")

        # 优先外部课程系统拿真实课件；未配置/不可用时降级到本地同步缓存。
        external = self._external_videos(
            course_id,
            allowed_course_ids=None if course_id else purchased_ids,
        )
        if external is not None:
            return {"videos": external}
        if course_id:
            videos = self._repo.list_course_videos(course_id)
        else:
            videos = [
                video
                for video in self._repo.list_videos()
                if video.course_id in purchased_ids
            ]
        return {"videos": [_video_to_api(video) for video in videos]}

    def _external_videos(
        self,
        course_id: str | None,
        *,
        allowed_course_ids: set[str] | None = None,
    ) -> list[dict[str, Any]] | None:
        """外部课程视频（可按课程过滤）；未配置/无数据/外部异常返回 None 由调用方降级。"""
        if self._course_port is None:
            return None
        try:
            videos = list(self._course_port.list_purchased_videos())
        except ExternalServiceError:
            logger.warning("external course videos unavailable, fallback to local cache")
            return None
        if course_id:
            videos = [video for video in videos if video.course_id == course_id]
        elif allowed_course_ids is not None:
            videos = [
                video for video in videos if video.course_id in allowed_course_ids
            ]
        if not videos:
            return None
        videos.sort(
            key=lambda item: (
                item.course_id,
                item.chapter_id,
                item.sort_order,
                item.video_id,
            )
        )
        return [_purchased_video_to_api(video) for video in videos]

    # ----------------------------------------------------------- 发起练习
    def generate_practice(
        self,
        *,
        student_id: str,
        course_document: str,
        videos: Sequence[VideoRef],
        course_id: str | None = None,
    ) -> dict[str, Any]:
        """按视频内容出题并落库（FR-012 / FR-016 / Z05）。

        准入：请求课程（或由视频反推的课程）必须在学员已购课程集合内；
        未购买直接 403，不读课件、不占配额、不调用 LLM。

        内容优先级：服务端 ``video.contentMd`` 缓存优先，缺失再用前端
        ``courseDocument``；两者都缺失返回 404/40410。
        """
        student_id = _require_student_id(student_id)
        video_ids = _unique_video_ids([video.videoId for video in videos])
        if not video_ids:
            raise BadRequestError("请选择至少一个视频")

        resolved_course_id = (course_id or "").strip() or self._infer_course_id(
            video_ids
        )
        if not resolved_course_id:
            raise BadRequestError("请指定已购课程（courseId）")
        self._ensure_course_purchased(student_id, resolved_course_id)
        self._assert_known_videos_in_course(video_ids, resolved_course_id)

        document, warnings = self._resolve_course_document(course_document, video_ids)

        # 先校验配额，再调用 LLM（端口契约 §7.1）。
        used = self._repo.count_today_sessions(student_id, "practice")
        ensure_daily_quota(
            used=used,
            limit=self._settings.practice_daily_limit,
            session_type="practice",
        )

        questions = self._generator().generate_by_video(
            studentId=student_id,
            courseDocument=document,
            videos=[VideoRef(videoId=video_id) for video_id in video_ids],
        )
        questions = list(questions)
        if not questions:
            raise LLMUnavailableError("出题失败，请稍后重试")

        course_title, chapter_id = self._resolve_practice_context(
            video_ids, resolved_course_id
        )
        practice_id = self._persist_session(
            student_id=student_id,
            questions=questions,
            session_type="practice",
            course_id=resolved_course_id,
            course_title=course_title,
            chapter_id=chapter_id,
            video_ids=video_ids,
        )
        return {
            "practiceId": practice_id,
            "questions": [question_to_api(question) for question in questions],
            "warnings": warnings,
        }

    # ----------------------------------------------------------- 章节考试
    def generate_chapter_exam(
        self,
        *,
        student_id: str,
        chapter_id: str,
        course_id: str,
        course_title: str,
        videos: Sequence[VideoSummary],
    ) -> dict[str, Any]:
        """融合视频摘要，生成固定 20/5/1/1 的章节考试（FR-036 / FR-037）。"""
        student_id = _require_student_id(student_id)
        chapter_id = (chapter_id or "").strip()
        course_id = (course_id or "").strip()
        if not chapter_id or not course_id:
            raise BadRequestError("缺少章节或课程信息")

        # 准入：章节考试同样只允许已购课程，且在任何外部取数/LLM 之前拒绝。
        self._ensure_course_purchased(student_id, course_id)

        # 考试记录需要展示课程标题（FR-039）；请求未带时回落到本地/已购目录。
        course_title = (course_title or "").strip() or (
            self._course_title(course_id) or ""
        )

        # summary 为空时回退外部课程接口；接口 JSON 自带每个视频的 summary。
        valid_videos = self._fill_missing_summaries(videos)
        if not valid_videos:
            raise BadRequestError("该章节暂无可考内容")

        video_ids = _unique_video_ids([video.videoId for video in valid_videos])
        self._assert_videos_in_chapter(video_ids, chapter_id=chapter_id, course_id=course_id)

        used = self._repo.count_today_sessions(student_id, "chapter_exam")
        ensure_daily_quota(
            used=used,
            limit=self._settings.chapter_exam_daily_limit,
            session_type="chapter_exam",
        )

        questions = list(
            self._generator().generate_chapter_exam(
                studentId=student_id,
                chapterId=chapter_id,
                courseId=course_id,
                courseTitle=course_title,
                videos=valid_videos,
            )
        )
        if not questions:
            raise LLMUnavailableError("出题失败，请稍后重试")

        practice_id = self._persist_session(
            student_id=student_id,
            questions=questions,
            session_type="chapter_exam",
            course_id=course_id,
            course_title=course_title,
            chapter_id=chapter_id,
            video_ids=video_ids,
        )
        return {
            "practiceId": practice_id,
            "questions": [question_to_api(question) for question in questions],
            "warnings": [],
        }

    # ----------------------------------------------------------- 提交判分
    def grade(
        self,
        *,
        practice_id: str,
        answers: Sequence[tuple[str, Any]],
        student_id: str | None = None,
        confirm_blank: bool = False,
    ) -> dict[str, Any]:
        """逐题判分、落库并汇总整卷成绩（FR-019 / FR-020 / FR-038 / Z02–Z04）。"""
        student_id = _require_student_id(student_id)
        practice_id = (practice_id or "").strip()
        if not practice_id:
            raise BadRequestError("缺少 practiceId")
        session = self._repo.get_session(practice_id)
        if session is None:
            raise NotFoundError("练习不存在")
        if session.student_id != student_id:
            raise ForbiddenError("无权查看该练习")
        if session.status == "submitted":
            raise DuplicateSubmitError("该练习已提交，请刷新查看结果")
        if self._grading is None:
            raise LLMUnavailableError("批改服务暂未就绪，请稍后重试")

        questions = list(self._repo.get_questions(practice_id))
        if not questions:
            raise NotFoundError("练习题目不存在")
        question_map = {question.id: question for question in questions}

        answer_map: dict[str, Any] = {}
        for question_id, raw_answer in answers:
            if question_id not in question_map:
                raise BadRequestError(f"题目 {question_id} 不属于本次练习")
            if question_id in answer_map:
                raise BadRequestError("同一题目不能重复作答")
            answer_map[question_id] = raw_answer

        normalized_answers: dict[str, Any] = {}
        for question in questions:
            # K01：任何题（包括漏答）都必须先校验快照分值，不能绕过。
            validate_question_points(question)
            try:
                validate_question_reference(question)
            except ValueError as exc:
                logger.error("题目快照无效", practiceId=practice_id, questionId=question.id, reason=str(exc))
                raise InternalError("试卷数据异常，请联系工作人员") from exc
            normalized_answers[question.id] = normalize_answer(
                question.type,
                answer_map.get(question.id),
                option_count=len(question.options),
                blanks=question.blanks,
            )

        all_blank = all(
            is_blank_answer(question.type, normalized_answers[question.id])
            for question in questions
        )
        # 兼容旧调用方传入的 confirm_blank，但它不能绕过整卷空答校验。
        if all_blank:
            raise BadRequestError("整卷未作答，请至少作答一题后再提交")

        # 原子抢占提交锁；活跃租约内重复请求返回 409/40910。
        lock_started_at = utcnow().replace(microsecond=0)
        if not self._repo.try_claim_submission(
            practice_id,
            lock_started_at,
            self._settings.submit_lock_timeout_seconds,
        ):
            current = self._repo.get_session(practice_id)
            if current is None or current.status == "submitted":
                raise DuplicateSubmitError("该练习已提交，请刷新查看结果")
            raise DuplicateSubmitError("该练习正在提交，请稍后刷新")

        try:
            grade_results: list[GradeResult] = []
            answer_drafts: list[AnswerDraft] = []
            for question in questions:
                normalized = normalized_answers[question.id]
                if is_blank_answer(question.type, normalized):
                    # 整题漏答/主观题空答：直接 0 分，不调用模型。
                    result = blank_grade(question)
                    if question.gradingRubric is not None:
                        result.rubricResult = {
                            "source": "rubric", "version": question.gradingRubric.version,
                            "outcome": "blank", "attempts": [],
                            "items": [
                                {"id": item.id, "weight": item.weight, "satisfied": False, "quote": None}
                                for item in question.gradingRubric.items
                            ],
                        }
                else:
                    result = self._grade_one(practice_id, question, normalized)
                result = normalize_grade_result(result, question)

                if result.needsManualReview:
                    grading_status = "manual"
                    is_correct = False
                    score = None
                elif result.score is None:
                    grading_status = "failed"
                    is_correct = False
                    score = None
                else:
                    grading_status = "auto"
                    is_correct = bool(result.isCorrect)
                    score = round(float(result.score), 2)

                answer_drafts.append(
                    AnswerDraft(
                        question_id=question.id,
                        answer=normalized,
                        is_correct=is_correct,
                        score=score,
                        max_score=round(float(question.points), 2),
                        feedback=result.feedback,
                        grading_status=grading_status,
                        rubric_result=result.rubricResult,
                    )
                )
                grade_results.append(result)

            total_score, full_score, correct_count = summarize_grades(grade_results)
            totals = SessionTotals(
                total_score=total_score,
                full_score=full_score,
                correct_count=correct_count,
                question_count=len(questions),
                submitted_at=utcnow(),
            )
            try:
                self._repo.complete_session(
                    practice_id,
                    answer_drafts,
                    totals,
                    expected_submit_started_at=lock_started_at,
                )
            except DuplicatePracticeSubmission as exc:
                # 并发提交时唯一约束/锁校验会拦住后到者。
                raise DuplicateSubmitError("该练习已提交，请刷新查看结果") from exc
        except Exception:
            try:
                self._repo.release_submission(practice_id, lock_started_at)
            except Exception:
                logger.exception("failed to release submit lock", practiceId=practice_id)
            raise

        return {
            "practiceId": practice_id,
            "totalScore": total_score,
            "fullScore": full_score,
            "correctCount": correct_count,
            "questionCount": len(questions),
            "results": [
                build_grade_item(question, result)
                for question, result in zip(questions, grade_results, strict=True)
            ],
        }

    def _grade_one(self, practice_id: str, question: Question, answer: Any) -> GradeResult:
        """调用批改端口；只把 LLM/网络类异常降级为待复核，其余原样上抛。"""
        if self._grading is None:
            raise LLMUnavailableError("批改服务暂未就绪，请稍后重试")
        try:
            return self._grading.grade(
                practiceId=practice_id,
                question=question,
                answer=answer,
            )
        except (LLMUnavailableError, TimeoutError, ConnectionError):
            logger.warning("grading unavailable", questionId=question.id)
            return manual_grade(question, "批改服务暂时不可用，本题自动批改未完成")

    def _can_resume(self, session: PracticeSessionState) -> bool:
        if session.status != "submitting":
            return session.status == "in_progress"
        # 与交卷锁租期一致。进程中断后，过期的提交仍可继续作答。
        lease = timedelta(seconds=max(self._settings.submit_lock_timeout_seconds, 0))
        return session.submit_started_at is None or session.submit_started_at < utcnow() - lease

    def unfinished(self, *, student_id: str, session_type: str) -> dict[str, Any]:
        student_id = _require_student_id(student_id)
        if session_type not in _SESSION_TYPES:
            raise BadRequestError("sessionType 只能是 practice 或 chapter_exam")
        return {
            "sessions": [
                {
                    "practiceId": session.practice_id,
                    "courseTitle": session.course_title or "",
                    "sessionType": session.session_type,
                    "startedAt": to_api_time(session.started_at),
                    "questionCount": session.question_count,
                    "canResume": self._can_resume(session),
                }
                for session in self._repo.list_unfinished(student_id, session_type)
            ]
        }

    def resume(self, *, practice_id: str, student_id: str) -> dict[str, Any]:
        """复用出题响应的白名单，不走交卷回顾，不消耗新的出题次数。"""
        student_id = _require_student_id(student_id)
        session = self._repo.get_session(practice_id)
        if session is None:
            raise NotFoundError("练习不存在")
        if session.student_id != student_id:
            raise ForbiddenError("无权查看该练习")
        if not self._can_resume(session):
            raise BadRequestError("该练习已提交或正在提交，请刷新查看记录")
        questions = self._repo.get_questions(practice_id)
        if not questions:
            raise NotFoundError("练习题目不存在")
        return {
            "practiceId": practice_id,
            "sessionType": session.session_type,
            "courseTitle": session.course_title or "",
            "questions": [question_to_api(question) for question in questions],
        }

    # ----------------------------------------------------------- 历史/详情
    def history(
        self,
        *,
        student_id: str,
        session_type: str | None = None,
    ) -> dict[str, Any]:
        """已提交练习/考试记录，按时间倒序（FR-021 / FR-039）。"""
        student_id = _require_student_id(student_id)
        if session_type is not None and session_type not in _SESSION_TYPES:
            raise BadRequestError("sessionType 只能是 practice 或 chapter_exam")

        sessions = self._repo.list_history(student_id, session_type)
        return {
            "sessions": [
                {
                    "practiceId": session.practice_id,
                    "sessionType": session.session_type,
                    "status": session.status,
                    "courseTitle": session.course_title or "",
                    "startedAt": to_api_time(session.started_at),
                    "submittedAt": to_api_time(session.submitted_at),
                    "totalScore": session.total_score,
                    "fullScore": session.full_score,
                    "correctCount": int(session.correct_count or 0),
                    "questionCount": int(session.question_count or 0),
                }
                for session in sessions
            ]
        }

    def get_detail(self, *, practice_id: str, student_id: str) -> dict[str, Any]:
        """回顾详情：题目快照 + 学生作答 + 判分结果（FR-021 / FR-039）。

        仅本人已交卷的练习/考试可回顾；未交卷不允许拉取题目与参考答案，
        避免作答前泄露答案（需求 12.1 / api-contract 4.6）。
        """
        student_id = _require_student_id(student_id)
        practice_id = (practice_id or "").strip()
        if not practice_id:
            raise BadRequestError("缺少 practiceId")
        session = self._repo.get_session(practice_id)
        if session is None:
            raise NotFoundError("练习不存在")
        if session.student_id != student_id:
            raise ForbiddenError("无权查看该练习")
        if session.status != "submitted":
            raise BadRequestError("尚未交卷，暂不可回顾")

        questions = list(self._repo.get_questions(practice_id))
        answers = self._repo.get_answers(practice_id)

        items = [
            build_detail_item(question, answers.get(question.id))
            for question in questions
        ]
        full_score = (
            float(session.full_score)
            if session.full_score is not None
            else total_points(questions)
        )
        correct_count = (
            int(session.correct_count)
            if session.correct_count is not None
            else sum(1 for item in items if item["isCorrect"])
        )
        return {
            "practiceId": session.practice_id,
            "studentId": session.student_id,
            "courseId": session.course_id,
            "courseTitle": session.course_title or "",
            "chapterId": session.chapter_id,
            "sessionType": session.session_type,
            "status": session.status,
            "startedAt": to_api_time(session.started_at),
            "submittedAt": to_api_time(session.submitted_at),
            "totalScore": session.total_score,
            "fullScore": full_score,
            "correctCount": correct_count,
            "questionCount": len(questions),
            "items": items,
        }

    # ----------------------------------------------------------- 内部
    def _generator(self) -> QuestionGenerationPort:
        if self._question_gen is None:
            raise LLMUnavailableError("出题服务暂未就绪，请稍后重试")
        return self._question_gen

    # ------------------------------------------------------- 已购课程准入
    def _purchase_authoritative(self) -> bool:
        """当前课程端口能否作为「已购」授权来源。

        真实已购客户端（``PurchasedMbzCourseCatalog`` / ``MbzCourseClient``）是
        授权来源；公共目录 ``PublicMbzCourseCatalog`` 不是。适配器若显式声明
        ``purchase_authoritative`` 则以声明为准，否则按类名排除公共目录。
        """
        port = self._course_port
        if port is None:
            return False
        declared = getattr(port, "purchase_authoritative", None)
        if declared is not None:
            return bool(declared)
        return type(port).__name__ not in _NON_PURCHASE_CATALOGS

    def _local_purchased_course_ids(self, student_id: str | None) -> set[str]:
        if not student_id:
            return set()
        return set(self._repo.list_purchased_course_ids(student_id))

    def _local_purchased_courses(self, student_id: str | None) -> Sequence[CourseView]:
        if not student_id:
            return ()
        return self._repo.list_purchased_courses(student_id)

    def _purchased_course_ids(self, student_id: str | None) -> set[str]:
        """学员已购课程集合；外部已购接口异常时回退本地 student_course。"""
        if self._purchase_authoritative():
            try:
                return {
                    course.course_id
                    for course in self._course_port.list_purchased_courses()
                    if course.course_id
                }
            except ExternalServiceError:
                local = self._local_purchased_course_ids(student_id)
                if local:
                    logger.warning(
                        "purchased course api unavailable, fallback to local student_course"
                    )
                    return local
                raise
        if not student_id:
            raise BadRequestError("缺少 studentId")
        return self._local_purchased_course_ids(student_id)

    def _ensure_course_purchased(self, student_id: str, course_id: str) -> None:
        """出题/考试准入：课程不在学员已购集合内直接 403。"""
        if course_id not in self._purchased_course_ids(student_id):
            raise ForbiddenError("该课程未购买，无法出题")

    def _infer_course_id(self, video_ids: Sequence[str]) -> str | None:
        """未传 courseId 时，由视频元数据反推唯一课程。"""
        local = self._repo.get_videos(video_ids)
        course_ids = {
            video.course_id for video in local.values() if video.course_id
        }
        if not course_ids:
            external = self._external_video_map(video_ids)
            course_ids = {
                video.course_id for video in external.values() if video.course_id
            }
        if len(course_ids) == 1:
            return next(iter(course_ids))
        if len(course_ids) > 1:
            raise BadRequestError("所选视频不属于同一门课程")
        return None

    def _assert_known_videos_in_course(
        self, video_ids: Sequence[str], course_id: str
    ) -> None:
        """能核验归属的视频必须属于请求的已购课程；未知视频保持兼容放行。"""
        local = self._repo.get_videos(video_ids)
        known = {
            video_id: video.course_id
            for video_id, video in local.items()
            if video.course_id
        }
        missing = [video_id for video_id in video_ids if video_id not in local]
        if missing:
            external = self._external_video_map(missing)
            known.update(
                {
                    video_id: video.course_id
                    for video_id, video in external.items()
                    if video.course_id
                }
            )
        if any(owner != course_id for owner in known.values()):
            raise ForbiddenError("所选视频不属于该已购课程")

    def _course_title(self, course_id: str) -> str | None:
        """课程标题：本地同步缓存优先，缺失时读真实已购目录。"""
        title = self._repo.get_course_title(course_id)
        if title or not self._purchase_authoritative():
            return title
        try:
            return next(
                (
                    course.title
                    for course in self._course_port.list_purchased_courses()
                    if course.course_id == course_id
                ),
                None,
            )
        except ExternalServiceError:
            logger.warning("purchased course api unavailable when resolving title")
            return None

    def _external_video_map(
        self,
        video_ids: Sequence[str],
    ) -> dict[str, PurchasedVideo]:
        """按 videoId 取外部课程接口的视频（含 courseDocument/summary）。"""
        if self._course_port is None or not video_ids:
            return {}
        wanted = set(video_ids)
        try:
            videos = self._course_port.list_purchased_videos()
        except ExternalServiceError:
            logger.warning(
                "external course videos unavailable, fallback to local/frontend content"
            )
            return {}
        return {
            video.video_id: video
            for video in videos
            if video.video_id in wanted
        }

    def _fill_missing_summaries(
        self,
        videos: Sequence[VideoSummary],
    ) -> list[VideoSummary]:
        """summary 缺失时回退外部课程接口，过滤仍然为空的视频（FR-036）。"""
        missing_ids = [
            video.videoId for video in videos if not (video.summary or "").strip()
        ]
        external = self._external_video_map(missing_ids) if missing_ids else {}

        result: list[VideoSummary] = []
        for video in videos:
            summary = (video.summary or "").strip()
            title = (video.title or "").strip()
            if not summary:
                external_video = external.get(video.videoId)
                if external_video is not None:
                    summary = (external_video.summary or "").strip()
                    title = title or (external_video.title or "").strip()
            if summary:
                result.append(
                    VideoSummary(videoId=video.videoId, title=title, summary=summary)
                )
        return result

    def _resolve_course_document(
        self,
        course_document: str,
        video_ids: Sequence[str],
    ) -> tuple[str, list[str]]:
        """解析练习出题上下文（FR-012）：请求 ``courseDocument`` 直接读取。

        - ``courseDocument`` 有内容：直接使用，忽略本地/外部缓存；
        - ``courseDocument`` 为空：回退本地/外部接口的 ``contentMd``；
        - 两者都没有：抛 ContentMissingError（404/40410）。
        """
        provided = (course_document or "").strip()
        if provided:
            return provided, []

        records = self._repo.get_videos(video_ids)
        contents: dict[str, str] = {}
        for video_id in video_ids:
            record = records.get(video_id)
            contents[video_id] = ((record.content_md if record else "") or "").strip()

        # 本地同步缓存缺失时，回退外部课程接口返回的 courseDocument。
        if any(not content for content in contents.values()):
            external = self._external_video_map(video_ids)
            for video_id in video_ids:
                if not contents[video_id] and video_id in external:
                    contents[video_id] = (external[video_id].content_md or "").strip()

        cached: list[str] = []
        missing: list[str] = []
        for video_id in video_ids:
            content = contents[video_id]
            if content:
                cached.append(content)
            else:
                missing.append(video_id)

        if not missing:
            return "\n\n".join(cached), []

        if cached:
            warnings = [
                f"视频 {video_id} 内容缺失，已跳过，请联系教研补录"
                for video_id in missing
            ]
            return "\n\n".join(cached), warnings

        raise ContentMissingError("视频内容缺失，请联系教研补录")

    def _resolve_practice_context(
        self,
        video_ids: Sequence[str],
        course_id: str,
    ) -> tuple[str | None, str | None]:
        """解析已购课程标题与章节：只有全部视频可核验且同章时才记录章节。"""
        title = self._course_title(course_id)
        local = self._repo.get_videos(video_ids)
        external = self._external_video_map(
            [video_id for video_id in video_ids if video_id not in local]
        )
        resolved = {**local, **external}
        if len(resolved) != len(video_ids):
            return title, None
        chapter_ids = {video.chapter_id for video in resolved.values()}
        if len(chapter_ids) == 1:
            chapter_id = next(iter(chapter_ids))
            if chapter_id and chapter_id.strip():
                return title, chapter_id
        return title, None

    def _assert_videos_in_chapter(
        self,
        video_ids: Sequence[str],
        *,
        chapter_id: str,
        course_id: str | None,
    ) -> None:
        """章节考试只支持单章节；本地与外部接口的章节元数据都参与校验。"""
        local = self._repo.get_videos(video_ids)
        external = self._external_video_map(
            [video_id for video_id in video_ids if video_id not in local]
        )

        chapter_ids: set[str] = set()
        for video in local.values():
            if course_id and video.course_id and video.course_id != course_id:
                raise BadRequestError("视频不属于本次课程的章节考试")
            if video.chapter_id:
                chapter_ids.add(video.chapter_id)
        for purchased in external.values():
            if course_id and purchased.course_id and purchased.course_id != course_id:
                raise BadRequestError("视频不属于本次课程的章节考试")
            if purchased.chapter_id:
                chapter_ids.add(purchased.chapter_id)

        if not chapter_ids:
            return
        if len(chapter_ids) != 1:
            raise BadRequestError("章节考试只支持单章节")

        actual_chapter = next(iter(chapter_ids))
        # chapterId 与 courseId 相同是历史调用方式，此时只要求已知视频同章；
        # 正常请求必须与视频章节一致。
        if chapter_id and chapter_id != course_id and chapter_id != actual_chapter:
            raise BadRequestError("视频不属于本次章节考试")

    def _persist_session(
        self,
        *,
        student_id: str,
        questions: list[Question],
        session_type: str,
        course_id: str | None,
        course_title: str | None,
        chapter_id: str | None,
        video_ids: Sequence[str],
    ) -> str:
        """重编号 -> 赋分 -> 写会话与题目（同一事务）。"""
        practice_id = new_id("pr")
        renumber_questions(questions, practice_id)
        assign_points(
            questions,
            total=self._settings.total_score,
            weights=self._settings.score_weights,
        )
        allocated = total_points(questions)
        if abs(allocated - float(self._settings.total_score)) > 0.011:
            raise InternalError("题目分值分配异常")

        for question in questions:
            validate_question_points(question)
            try:
                if self._settings.grading_rubric_pilot and question.type in SUBJECTIVE_TYPES:
                    question.gradingRubric = derive_rubric(question.referenceAnswer)
                validate_question_reference(question)
            except ValueError as exc:
                logger.warning("生成题目快照无效", questionId=question.id, reason=str(exc))
                raise LLMUnavailableError("出题结果校验失败，请重新出题") from exc

        self._repo.create_session(
            SessionDraft(
                practice_id=practice_id,
                student_id=student_id,
                course_id=course_id,
                course_title=course_title,
                chapter_id=chapter_id,
                video_ids=list(video_ids),
                session_type=session_type,
                started_at=utcnow(),
            ),
            questions,
        )
        return practice_id


def _course_to_api(course: PurchasedCourse) -> dict[str, Any]:
    """已购课程的单条结构（字段与前端课程选择器对齐）。

    ``title`` 可能为空：外部 ``getUsersCourseList`` 只返回视频、不含课程标题，
    由前端用课程接口补，或先展示课程下的视频。
    """
    return {
        "courseId": course.course_id,
        "title": course.title,
        "cover": course.cover,
        "description": course.description,
        "videoCount": int(course.video_count or 0),
        "durationSeconds": int(course.duration_seconds or 0),
        "chapterCount": int(course.chapter_count or 0),
    }


def _course_view_to_api(course: CourseView) -> dict[str, Any]:
    """本地 student_course 已购课程 → 与 ``_course_to_api`` 同形结构。"""
    return {
        "courseId": course.course_id,
        "title": course.title,
        "cover": course.cover,
        "description": course.description,
        "videoCount": int(course.video_count or 0),
        "durationSeconds": int(course.duration_seconds or 0),
        "chapterCount": int(course.chapter_count or 0),
    }


def _purchased_video_to_api(video: PurchasedVideo) -> dict[str, Any]:
    """外部视频 → 与 ``_video_to_api`` 同形的结构（前端零改动）。"""
    return {
        "videoId": video.video_id,
        "chapterId": video.chapter_id,
        "title": video.title,
        "durationSeconds": int(video.duration_seconds or 0),
        "contentMd": video.content_md,
        "summary": video.summary,
        "contentMissing": not bool(video.content_md),
    }


def _video_to_api(video: VideoView) -> dict[str, Any]:
    return {
        "videoId": video.video_id,
        "chapterId": video.chapter_id or "",
        "title": video.title,
        "durationSeconds": int(video.duration_seconds or 0),
        "contentMd": video.content_md or "",
        "summary": video.summary or "",
        "contentMissing": not bool(video.content_md),
    }


def _require_student_id(student_id: str | None) -> str:
    value = (student_id or "").strip()
    if not value:
        raise BadRequestError("缺少 studentId")
    return value


def _unique_video_ids(video_ids: Sequence[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for video_id in video_ids:
        value = (video_id or "").strip()
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result
