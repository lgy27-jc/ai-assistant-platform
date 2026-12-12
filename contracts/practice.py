"""跨上下文练习/批改契约（组长维护；消费者驱动契约）。

出题 / 批改生产者实现这里的端口；练习编排者与生产者只依赖本文件。
字段名与 API 契约保持一致（camelCase），避免前后端二次映射。

**这是跨人契约**：组长维护，志豪使用 `QuestionGenerationPort`，仕麒实现 `GradingPort`。
改字段/签名必须组长同意并同步双方；详细语义见 `docs/port-contract.md`。

边界（很重要）：
1. **固定 100 分制由组长在 shared 统一定义**：`shared/common/util/scoring.py` +
   `Settings.total_score / score_weights`；出题不负责算分，练习编排者在落库前用
   `allocate_points_for_types` 把分值写到 `Question.points`，批改按该分值给 `maxScore`。
2. 题目 ID：生产者在单次返回内唯一即可，练习侧落库前会重编号为
   `{practiceId}-{序号}`，作答 / 回顾统一使用重编号后的 ID。
3. 出题语义：练习**单次合并调用** `generate_by_video`，不要求逐视频并行；
   服务端有 `video.contentMd` 缓存则优先，否则用前端 `courseDocument` 兜底。
   章节考试只支持单章节，摘要一次融合。
"""

from enum import Enum
from typing import Any, Protocol

from pydantic import BaseModel, Field


class QuestionType(str, Enum):
    """四种题型（与 API / DB 同一套取值，不要再造 multi_choice 等别名）。"""

    INDEFINITE = "indefinite"
    ESSAY = "essay"
    CODE = "code"
    SCENARIO = "scenario"


class Option(BaseModel):
    label: str
    text: str


class RubricItem(BaseModel):
    id: str
    criterion: str
    weight: int = Field(strict=True, gt=0)


class GradingRubric(BaseModel):
    version: str
    items: list[RubricItem]


class Question(BaseModel):
    """一道题（含参考答案）。

    - `indefinite`：`options` 非空，`referenceAnswer` 为 0 基下标升序数组；
    - `essay`：`referenceAnswer` 为要点文本；
    - `code`：`code` 含 `___(N)___` 占位，`blanks` 为空数，`referenceAnswer` 为逐空答案数组；
    - `scenario`：`scenario` 为情境描述，`stem` 为提问。
    """

    id: str
    type: QuestionType
    stem: str
    options: list[Option] = Field(default_factory=list)
    code: str | None = None
    blanks: int = 0
    scenario: str | None = None
    referenceAnswer: Any = None
    gradingRubric: GradingRubric | None = None
    explanation: str = ""
    # 由练习编排者用 shared 的 100 分制分配器赋值；出题侧填 0 即可
    points: float = 0.0
    # 来源追踪，可为空；v1.5 不要求按视频并行
    videoId: str | None = None


class VideoRef(BaseModel):
    videoId: str


class VideoSummary(BaseModel):
    videoId: str
    title: str
    summary: str


class QuestionCounts(BaseModel):
    indefinite: int = 0
    essay: int = 0
    code: int = 0
    scenario: int = 0


class GradeResult(BaseModel):
    """单题判分结果（由 exam_grading 返回，practice 落库）。

    总分与题型权重由 **shared 统一策略** 决定；批改领域按 `Question.points` 给分：

    - `score`：得分，批改失败时可为 None；
    - `maxScore`：本题满分，等于 `Question.points`；
    - `isCorrect`：是否正确，由批改领域判定；
    - `needsManualReview`：批改失败/需人工复核时为 True。
    """

    questionId: str
    isCorrect: bool
    score: float | None = None
    maxScore: float
    feedback: str = ""
    needsManualReview: bool = False
    reference: Any | None = None
    rubricResult: dict[str, Any] | None = None


class QuestionGenerationPort(Protocol):
    """出题生产者实现：题量规划、单次合并出题、单章节考试。"""

    def plan_counts(
        self,
        contentLength: int,
        *,
        hasCodeBlock: bool = False,
        chapterExam: bool = False,
    ) -> QuestionCounts:
        """确定性题量规划（供练习侧追溯/测试；正常出题由 generate_* 内部自行调用）。"""
        ...

    def generate_by_video(
        self,
        *,
        studentId: str,
        courseDocument: str,
        videos: list[VideoRef],
    ) -> list[Question]:
        """按一份内容出题（单次合并调用，不要求逐视频并行）。

        内容优先级：服务端 `video.contentMd` 缓存优先，缺失时使用
        `courseDocument`；`videos` 只作为来源元数据，题目 `videoId` 可为空。
        """
        ...

    def generate_chapter_exam(
        self,
        *,
        studentId: str,
        chapterId: str,
        courseId: str,
        courseTitle: str,
        videos: list[VideoSummary],
    ) -> list[Question]:
        """章节考试：只支持单章节，融合各视频摘要，固定 20/5/1/1（无代码块时 20/5/0/1）。

        补题后仍不足应抛 LLMUnavailableError（503），不返回残卷。
        """
        ...


class GradingPort(Protocol):
    """批改生产者实现：单题判分。

    `maxScore` 必须等于题目分值（由 shared 的 100 分制分配器给出）；
    判分细则（部分分、及格线、主观题 rubric）由实现方（exam_grading）决定；
    practice 只汇总 `totalScore = Σscore`、`fullScore = ΣmaxScore`（默认 100）。
    """

    def grade(
        self,
        *,
        practiceId: str,
        question: Question,
        answer: Any,
    ) -> GradeResult:
        ...
