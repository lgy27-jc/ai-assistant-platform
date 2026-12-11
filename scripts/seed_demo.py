"""演示数据种子：一条命令让四个页面都有数据可看。

用法（项目根目录）：

    python -m scripts.seed_demo            # 幂等写入，可重复执行
    python -m scripts.seed_demo --reset    # 清空后重建（仅开发环境）

写入内容：
- 4 门课程 / 5 个章节 / 10 个视频（含 contentMd、summary、时长）
- 2 名学员、已购课程、学习进度
- 3 次已提交练习/考试（含四种题型、作答、判分），供学情看板与历史回顾展示

注意：这是**演示数据**，不是业务实现；组员改自己的领域代码不需要动这里。
"""

from __future__ import annotations

import argparse
from datetime import timedelta
from pathlib import Path
from typing import Any

from shared.common.util.date_util import utcnow
from shared.common.util.scoring import allocate_points_for_types
from shared.infrastructure.config import get_settings
from shared.infrastructure.db.models.business import (
    ConversationMessage,
    Lead,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)
from shared.infrastructure.db.models.sync_cache import (
    Chapter,
    Course,
    Student,
    StudentCourse,
    StudentVideoProgress,
    Video,
)
from shared.infrastructure.db.session import create_all, drop_all, session_scope

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "data" / "docs"


def _section(filename: str, index: int) -> str:
    """把课件按二级标题切段，取第 index 段；越界时退回整篇。"""
    path = DOCS_DIR / filename
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8")
    parts = text.split("\n## ")
    if index + 1 < len(parts):
        return parts[index + 1]
    return text


def _courses() -> list[Course]:
    return [
        Course(
            courseId="c_python",
            title="Python 基础",
            direction="后端开发",
            job="Python 后端工程师",
            description="从语法到面向对象，配套练习与章节考试。",
            durationMinutes=120,
            sortOrder=1,
        ),
        Course(
            courseId="c_java",
            title="Java 后端",
            direction="后端开发",
            job="Java 开发工程师",
            description="Java 语法、集合与面向对象。",
            durationMinutes=100,
            sortOrder=2,
        ),
        Course(
            courseId="c_frontend",
            title="前端工程化",
            direction="前端开发",
            job="Web 前端工程师",
            description="HTML/CSS/JavaScript 与组件化基础。",
            durationMinutes=80,
            sortOrder=3,
        ),
        Course(
            courseId="c_db",
            title="MySQL 数据库",
            direction="数据库开发",
            job="数据库工程师",
            description="SQL、索引与事务基础。",
            durationMinutes=60,
            sortOrder=4,
        ),
    ]


def _chapters() -> list[Chapter]:
    return [
        Chapter(
            chapterId="ch_py_1",
            courseId="c_python",
            documentId="doc_python",
            title="变量、类型与流程控制",
            contentMd=_section("01-python-basics.md", 1),
            sortOrder=1,
        ),
        Chapter(
            chapterId="ch_py_2",
            courseId="c_python",
            documentId="doc_python",
            title="函数、异常与面向对象",
            contentMd=_section("02-oop.md", 1),
            sortOrder=2,
        ),
        Chapter(
            chapterId="ch_java_1",
            courseId="c_java",
            documentId="doc_java",
            title="Java 基础语法",
            contentMd="Java 是静态类型语言，变量需要声明类型。",
            sortOrder=1,
        ),
        Chapter(
            chapterId="ch_fe_1",
            courseId="c_frontend",
            documentId="doc_frontend",
            title="HTML 与 CSS",
            contentMd="HTML 负责结构，CSS 负责样式。",
            sortOrder=1,
        ),
        Chapter(
            chapterId="ch_db_1",
            courseId="c_db",
            documentId="doc_db",
            title="SQL 与索引",
            contentMd="SQL 用于查询与修改数据，索引用于加速检索。",
            sortOrder=1,
        ),
    ]


def _videos() -> list[Video]:
    return [
        Video(
            videoId="v_py_1",
            chapterId="ch_py_1",
            courseId="c_python",
            title="变量与数据类型",
            durationSeconds=1200,
            sortOrder=1,
            contentMd=_section("01-python-basics.md", 0),
            summary="Python 变量无需声明类型；常见类型有 int/float/str/bool/None。",
        ),
        Video(
            videoId="v_py_2",
            chapterId="ch_py_1",
            courseId="c_python",
            title="运算符与流程控制",
            durationSeconds=1800,
            sortOrder=2,
            contentMd=_section("01-python-basics.md", 2),
            summary="算术与比较运算符；if/for/while 控制流程，缩进决定代码块。",
        ),
        Video(
            videoId="v_py_3",
            chapterId="ch_py_2",
            courseId="c_python",
            title="函数与异常处理",
            durationSeconds=1800,
            sortOrder=3,
            contentMd=_section("01-python-basics.md", 4),
            summary="def 定义函数、关键字参数；try/except/finally 处理异常。",
        ),
        Video(
            videoId="v_py_4",
            chapterId="ch_py_2",
            courseId="c_python",
            title="面向对象与多态",
            durationSeconds=2400,
            sortOrder=4,
            contentMd=_section("02-oop.md", 3),
            summary="类与实例、封装、继承与多态；用组合代替滥用继承。",
        ),
        Video(
            videoId="v_java_1",
            chapterId="ch_java_1",
            courseId="c_java",
            title="变量与类型",
            durationSeconds=1800,
            sortOrder=1,
            contentMd="Java 变量需要声明类型，如 int count = 0;",
            summary="静态类型、基本类型与引用类型的区别。",
        ),
        Video(
            videoId="v_java_2",
            chapterId="ch_java_1",
            courseId="c_java",
            title="集合与泛型",
            durationSeconds=2400,
            sortOrder=2,
            contentMd="List/Map 是常用集合，泛型保证类型安全。",
            summary="List 有序可重复，Map 以键值对存储。",
        ),
        Video(
            videoId="v_fe_1",
            chapterId="ch_fe_1",
            courseId="c_frontend",
            title="HTML 结构",
            durationSeconds=1800,
            sortOrder=1,
            contentMd="HTML 用标签描述页面结构。",
            summary="常用标签与语义化结构。",
        ),
        Video(
            videoId="v_fe_2",
            chapterId="ch_fe_1",
            courseId="c_frontend",
            title="CSS 布局",
            durationSeconds=2400,
            sortOrder=2,
            contentMd="Flex 布局通过主轴与交叉轴排列元素。",
            summary="Flex 布局的主轴、交叉轴与常见对齐方式。",
        ),
        Video(
            videoId="v_db_1",
            chapterId="ch_db_1",
            courseId="c_db",
            title="SQL 查询",
            durationSeconds=1500,
            sortOrder=1,
            contentMd="SELECT 用于查询，WHERE 过滤，JOIN 关联多表。",
            summary="SELECT/WHERE/JOIN 的基本用法。",
        ),
        Video(
            videoId="v_db_2",
            chapterId="ch_db_1",
            courseId="c_db",
            title="索引与事务",
            durationSeconds=2100,
            sortOrder=2,
            contentMd="索引加速查询，事务保证一致性。",
            summary="B+ 树索引与事务 ACID。",
        ),
    ]


def _basic_records() -> list[Any]:
    now = utcnow()
    records: list[Any] = []
    records.extend(_courses())
    records.extend(_chapters())
    records.extend(_videos())
    records.extend(
        [
            Student(studentId="stu_1", name="张同学", isVip=True),
            Student(studentId="stu_2", name="李同学", isVip=False),
            StudentCourse(id="sc_1", studentId="stu_1", courseId="c_python", purchasedAt=now - timedelta(days=30)),
            StudentCourse(id="sc_2", studentId="stu_1", courseId="c_frontend", purchasedAt=now - timedelta(days=20)),
            StudentCourse(id="sc_3", studentId="stu_2", courseId="c_java", purchasedAt=now - timedelta(days=10)),
            StudentVideoProgress(
                id="svp_1", studentId="stu_1", videoId="v_py_1", chapterId="ch_py_1",
                completedAt=now - timedelta(days=5),
            ),
            StudentVideoProgress(
                id="svp_2", studentId="stu_1", videoId="v_py_2", chapterId="ch_py_1",
                completedAt=now - timedelta(days=4),
            ),
            StudentVideoProgress(
                id="svp_3", studentId="stu_1", videoId="v_py_3", chapterId="ch_py_2",
                completedAt=now - timedelta(days=3),
            ),
            StudentVideoProgress(
                id="svp_4", studentId="stu_1", videoId="v_py_4", chapterId="ch_py_2",
                completedAt=now - timedelta(days=2),
            ),
            StudentVideoProgress(
                id="svp_5", studentId="stu_1", videoId="v_fe_1", chapterId="ch_fe_1",
                completedAt=now - timedelta(days=1),
            ),
            StudentVideoProgress(
                id="svp_6", studentId="stu_2", videoId="v_java_1", chapterId="ch_java_1",
                completedAt=now - timedelta(days=2),
            ),
        ]
    )
    return records


def _question(
    practice_id: str,
    index: int,
    video_id: str,
    question_type: str,
    content: dict[str, Any],
    reference: Any,
    explanation: str,
) -> PracticeQuestion:
    return PracticeQuestion(
        questionId=f"{practice_id}-{index:02d}",
        practiceId=practice_id,
        videoId=video_id,
        questionType=question_type,
        content=content,
        referenceAnswer=reference,
        explanation=explanation,
    )


def _answer(
    practice_id: str,
    index: int,
    question_type: str,
    content: Any,
    is_correct: bool,
    score: float,
    max_score: float,
    feedback: str,
    answered_at: Any,
) -> PracticeAnswer:
    return PracticeAnswer(
        answerId=f"{practice_id}-a{index:02d}",
        practiceId=practice_id,
        questionId=f"{practice_id}-{index:02d}",
        studentId="stu_1",
        answerContent=content,
        isCorrect=is_correct,
        score=score,
        maxScore=max_score,
        feedback=feedback,
        gradingStatus="auto",
        answeredAt=answered_at,
    )


def _practice_records() -> list[Any]:
    now = utcnow()
    records: list[Any] = []

    # 1) 三天前的自主练习：2/4 正确
    p1 = "pr_demo_1"
    started1 = now - timedelta(days=3)
    records.append(
        PracticeSession(
            practiceId=p1,
            studentId="stu_1",
            courseId="c_python",
            courseTitle="Python 基础",
            chapterId="ch_py_1",
            videoIds=["v_py_1", "v_py_2", "v_py_3", "v_py_4"],
            sessionType="practice",
            status="submitted",
            startedAt=started1,
            submittedAt=started1 + timedelta(minutes=35),
            totalScore=3.1,
            fullScore=4.0,
            correctCount=3,
            questionCount=4,
        )
    )
    records.extend(
        [
            _question(
                p1, 1, "v_py_1", "indefinite",
                {
                    "stem": "下列哪些属于 Python 的内置类型？",
                    "options": [
                        {"label": "A", "text": "int"},
                        {"label": "B", "text": "float"},
                        {"label": "C", "text": "varchar"},
                        {"label": "D", "text": "bool"},
                    ],
                },
                [0, 1, 3],
                "int/float/bool 都是内置类型，varchar 是 SQL 类型。",
            ),
            _question(
                p1, 2, "v_py_2", "essay",
                {"stem": "说明 = 与 == 的区别，并各举一个例子。"},
                "= 是赋值，== 是比较；例如 a = 1 赋值，a == 1 判断相等。",
                "考察赋值与比较运算符。",
            ),
            _question(
                p1, 3, "v_py_3", "code",
                {
                    "stem": "补全函数，返回列表平均值（空列表返回 0）。",
                    "code": "def average(scores):\n    if not scores:\n        return 0\n    return ___(1)___\n",
                    "blanks": 1,
                },
                ["sum(scores) / len(scores)"],
                "先判空，再求和除以长度。",
            ),
            _question(
                p1, 4, "v_py_4", "scenario",
                {
                    "scenario": "团队要为一组动物统一实现叫声，并支持后续新增种类。",
                    "stem": "请设计类结构并说明如何体现多态。",
                },
                "定义 Animal 基类与 speak 方法，子类重写；调用方只依赖 Animal。",
                "考察继承与多态。",
            ),
            _answer(p1, 1, "indefinite", [0, 1, 3], True, 1.0, 1.0, "正确", started1 + timedelta(minutes=20)),
            _answer(p1, 2, "essay", "= 是赋值，== 是比较。", True, 0.8, 1.0, "要点完整，例子可以更具体。", started1 + timedelta(minutes=30)),
            _answer(p1, 3, "code", ["sum(scores)/len(scores)"], False, 0.5, 1.0, "表达式基本正确，注意空格与空列表保护。", started1 + timedelta(minutes=32)),
            _answer(p1, 4, "scenario", "定义 Animal，子类重写 speak。", True, 0.8, 1.0, "思路正确，可补充新增类型的扩展性。", started1 + timedelta(minutes=35)),
        ]
    )

    # 2) 一天前的章节考试：1/4 正确，制造薄弱点（ch_py_2 正确率 0）
    p2 = "pr_demo_2"
    started2 = now - timedelta(days=1)
    records.append(
        PracticeSession(
            practiceId=p2,
            studentId="stu_1",
            courseId="c_python",
            courseTitle="Python 基础",
            chapterId="ch_py_1",
            videoIds=["v_py_1", "v_py_2", "v_py_3", "v_py_4"],
            sessionType="chapter_exam",
            status="submitted",
            startedAt=started2,
            submittedAt=started2 + timedelta(minutes=50),
            totalScore=1.6,
            fullScore=4.0,
            correctCount=1,
            questionCount=4,
        )
    )
    records.extend(
        [
            _question(
                p2, 1, "v_py_3", "indefinite",
                {
                    "stem": "关于函数默认参数，下列说法正确的是？",
                    "options": [
                        {"label": "A", "text": "默认参数在函数定义时求值一次"},
                        {"label": "B", "text": "默认参数每次调用都会重新求值"},
                        {"label": "C", "text": "可变对象不适合直接作默认值"},
                        {"label": "D", "text": "默认参数必须放在参数列表末尾"},
                    ],
                },
                [0, 2, 3],
                "默认参数在定义时求值，可变默认值会跨调用共享。",
            ),
            _question(
                p2, 2, "v_py_3", "essay",
                {"stem": "简述 try/except/else/finally 的执行顺序。"},
                "正常执行 try → else → finally；异常时 try 中断 → except → finally。",
                "考察异常处理流程。",
            ),
            _question(
                p2, 3, "v_py_1", "code",
                {
                    "stem": "补全代码，把字符串列表转换为整数列表。",
                    "code": "raw = ['1', '2', '3']\nnumbers = [___(1)___ for item in raw]\n",
                    "blanks": 1,
                },
                ["int(item)"],
                "列表推导式中对每个元素调用 int()。",
            ),
            _question(
                p2, 4, "v_py_4", "scenario",
                {
                    "scenario": "已有 Animal 基类，新增 Bird 时希望不影响现有调用方。",
                    "stem": "说明应如何扩展，并指出违反开闭原则的做法。",
                },
                "新增 Bird 子类并重写 speak；修改调用方做类型判断会违反开闭原则。",
                "考察多态与开闭原则。",
            ),
            _answer(p2, 1, "indefinite", [0, 1], False, 0.0, 1.0, "漏选 C、D，且 B 错误。", started2 + timedelta(minutes=40)),
            _answer(p2, 2, "essay", "先执行 try，再执行 except，最后 finally。", False, 0.2, 1.0, "缺少 else 分支，顺序描述不完整。", started2 + timedelta(minutes=45)),
            _answer(p2, 3, "code", ["int(item)"], True, 1.0, 1.0, "正确", started2 + timedelta(minutes=47)),
            _answer(p2, 4, "scenario", "新增子类即可。", False, 0.4, 1.0, "未指出违反开闭原则的做法。", started2 + timedelta(minutes=50)),
        ]
    )

    # 3) 六天前的练习：3/4 正确，供趋势图
    p3 = "pr_demo_3"
    started3 = now - timedelta(days=6)
    records.append(
        PracticeSession(
            practiceId=p3,
            studentId="stu_1",
            courseId="c_python",
            courseTitle="Python 基础",
            chapterId="ch_py_1",
            videoIds=["v_py_1", "v_py_2"],
            sessionType="practice",
            status="submitted",
            startedAt=started3,
            submittedAt=started3 + timedelta(minutes=25),
            totalScore=3.2,
            fullScore=4.0,
            correctCount=3,
            questionCount=4,
        )
    )
    records.extend(
        [
            _question(
                p3, 1, "v_py_1", "indefinite",
                {
                    "stem": "下列哪些是合法的变量名？",
                    "options": [
                        {"label": "A", "text": "user_name"},
                        {"label": "B", "text": "2count"},
                        {"label": "C", "text": "_temp"},
                        {"label": "D", "text": "class"},
                    ],
                },
                [0, 2],
                "变量名不能以数字开头，也不能使用关键字。",
            ),
            _question(
                p3, 2, "v_py_2", "essay",
                {"stem": "说明 for 与 while 的适用场景。"},
                "for 适合已知序列/次数；while 适合条件驱动的循环。",
                "考察循环选择。",
            ),
            _question(
                p3, 3, "v_py_1", "code",
                {
                    "stem": "补全代码，判断整数是否为偶数。",
                    "code": "def is_even(number):\n    return ___(1)___\n",
                    "blanks": 1,
                },
                ["number % 2 == 0"],
                "用取余判断奇偶。",
            ),
            _question(
                p3, 4, "v_py_2", "scenario",
                {
                    "scenario": "需要统计一段文本中每个单词出现的次数。",
                    "stem": "选择合适的数据结构并说明理由。",
                },
                "使用 dict 计数，键为单词、值为次数，查找为 O(1)。",
                "考察字典的适用场景。",
            ),
            _answer(p3, 1, "indefinite", [0, 2], True, 1.0, 1.0, "正确", started3 + timedelta(minutes=15)),
            _answer(p3, 2, "essay", "for 遍历序列，while 判断条件。", True, 0.8, 1.0, "表述清楚。", started3 + timedelta(minutes=20)),
            _answer(p3, 3, "code", ["number % 2 == 0"], True, 1.0, 1.0, "正确", started3 + timedelta(minutes=22)),
            _answer(p3, 4, "scenario", "用列表保存。", False, 0.4, 1.0, "列表查找是 O(n)，建议字典。", started3 + timedelta(minutes=25)),
        ]
    )
    return _apply_scoring(records)


def _apply_scoring(records: list[Any]) -> list[Any]:
    """把演示题目的原始 0~1 分，换算成 shared 的固定 100 分制。"""
    questions = [item for item in records if isinstance(item, PracticeQuestion)]
    answers = [item for item in records if isinstance(item, PracticeAnswer)]
    sessions = [item for item in records if isinstance(item, PracticeSession)]

    by_practice: dict[str, list[PracticeQuestion]] = {}
    for question in questions:
        by_practice.setdefault(question.practiceId, []).append(question)

    settings = get_settings()
    for question_list in by_practice.values():
        points = allocate_points_for_types(
            [q.questionType for q in question_list],
            total=settings.total_score,
            weights=settings.score_weights,
        )
        for question, value in zip(question_list, points, strict=True):
            question.points = value

    question_map = {question.questionId: question for question in questions}
    for answer in answers:
        question = question_map[answer.questionId]
        old_max = answer.maxScore or 1.0
        ratio = (answer.score or 0.0) / old_max
        answer.maxScore = question.points
        answer.score = round(ratio * question.points, 2)

    for session in sessions:
        session_questions = by_practice.get(session.practiceId, [])
        session_answers = [a for a in answers if a.practiceId == session.practiceId]
        session.fullScore = round(sum(q.points for q in session_questions), 2)
        session.totalScore = round(sum(a.score or 0.0 for a in session_answers), 2)
        session.correctCount = sum(1 for a in session_answers if a.isCorrect)
        session.questionCount = len(session_questions)

    return records


def _conversation_records() -> list[Any]:
    now = utcnow()
    return [
        Lead(
            leadId="lead_demo_1",
            name="王同学",
            phone="13800000001",
            direction="后端开发",
            job="Java 开发",
            remark="想了解就业班",
            source="sales",
            status="new",
            conversationId="conv_demo_sales",
            createdAt=now - timedelta(days=2),
            updatedAt=now - timedelta(days=2),
        ),
        ConversationMessage(
            messageId="msg_demo_s1",
            conversationId="conv_demo_sales",
            userId="visitor_1",
            role="user",
            message="想学编程，不知道选哪个方向",
            source="sales",
            meta={"intent": "direction_guide"},
            createTime=now - timedelta(days=2, minutes=3),
        ),
        ConversationMessage(
            messageId="msg_demo_s2",
            conversationId="conv_demo_sales",
            userId="visitor_1",
            role="assistant",
            message="可以先从目标岗位倒推：想做服务端选后端开发……",
            source="sales",
            meta={"intent": "direction_guide", "direction": "后端开发"},
            createTime=now - timedelta(days=2, minutes=2),
        ),
        ConversationMessage(
            messageId="msg_demo_t1",
            conversationId="conv_demo_teaching",
            userId="stu_1",
            role="user",
            message="什么是多态？",
            source="teaching",
            createTime=now - timedelta(days=1, minutes=10),
        ),
        ConversationMessage(
            messageId="msg_demo_t2",
            conversationId="conv_demo_teaching",
            userId="stu_1",
            role="assistant",
            message="多态指同一接口在不同类型上有不同实现……",
            source="teaching",
            sources=[
                {"chapterId": "ch_py_2", "chapterTitle": "函数、异常与面向对象",
                 "headingPath": "第3章 > 多态", "score": 0.82}
            ],
            createTime=now - timedelta(days=1, minutes=9),
        ),
    ]


def seed(reset: bool = False) -> None:
    settings = get_settings()
    if reset:
        drop_all()
        print(f"[seed] 已清空 {settings.database_url}")
    create_all()

    basic = _basic_records()
    practice = _practice_records()
    conversations = _conversation_records()

    with session_scope() as session:
        for record in [*basic, *practice, *conversations]:
            session.merge(record)

    sessions = sum(isinstance(item, PracticeSession) for item in practice)
    questions = sum(isinstance(item, PracticeQuestion) for item in practice)
    answers = sum(isinstance(item, PracticeAnswer) for item in practice)
    messages = sum(isinstance(item, ConversationMessage) for item in conversations)
    leads = sum(isinstance(item, Lead) for item in conversations)
    print(
        "[seed] 完成："
        f"课程 4 / 章节 5 / 视频 10 / 学员 2 / "
        f"练习会话 {sessions} / 题目 {questions} / 作答 {answers} / "
        f"会话记录 {messages} / 线索 {leads}"
    )
    print("[seed] 演示 ID：stu_1、c_python、pr_demo_2（章节考试）、pr_demo_1（练习）")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="写入演示数据")
    parser.add_argument("--reset", action="store_true", help="先清空再写入（仅开发环境）")
    args = parser.parse_args(argv)
    seed(reset=args.reset)


if __name__ == "__main__":
    main()
