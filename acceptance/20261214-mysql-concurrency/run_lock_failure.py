"""锁内失败恢复验收（B 重做）：合法试卷 + 取锁后注入异常 + 重试。

背景：原 B 用例用 `points=0` 触发 500，但该错误发生在 `try_claim_submission()` 之前，
只能证明「快照预检失败后可重投」，不能证明「取锁后失败会释放锁」。本脚本用**合法试卷**，
让批改器在**取得提交锁之后**抛出受控异常（`InternalError`），并在异常发生的瞬间读取数据库，
取得 `status=submitting`、`submit_started_at` 非空的现场证据；随后断言回滚干净并可重试成功。

不依赖 pytest、不接公开接口，仅在隔离 MySQL 上运行：

    python acceptance/20261214-mysql-concurrency/run_lock_failure.py \
        --dsn "mysql+pymysql://root@127.0.0.1:3307/conc_20261214?charset=utf8mb4" \
        --sha 9e6f168 \
        --out D:/new-assistant/_pt_a1/lock_failure.json

注入点：把 LLM 端口换成脚本替身，第一次批改调用抛 `InternalError`（适配器会原样上抛），
第二次调用返回合法评分。产品代码与公共层均不修改。
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from api.main import create_app  # noqa: E402
from shared.common.exception import InternalError  # noqa: E402
from shared.infrastructure.db.base import utcnow  # noqa: E402
from shared.infrastructure.db.models import (  # noqa: E402
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)
from shared.infrastructure.dependencies import (  # noqa: E402
    LazyLLM,
    db_dep,
    lazy_llm_dep,
    llm_dep,
)
from shared.infrastructure.llm import FakeLLMAdapter  # noqa: E402

OPTIONS = [
    {"label": "A", "text": "选项A"},
    {"label": "B", "text": "选项B"},
    {"label": "C", "text": "选项C"},
    {"label": "D", "text": "选项D"},
]
GRADE_PATH = "/api/v1/practice/grade"


def mask_dsn(dsn: str) -> str:
    parts = urlsplit(dsn)
    if not parts.password:
        return dsn
    netloc = parts.netloc.replace(f":{parts.password}@", ":***@")
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def server_info(engine) -> dict[str, Any]:
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "select @@version as version, @@port as port, @@datadir as datadir, "
                "@@transaction_isolation as isolation"
            )
        ).one()
        return dict(row._mapping)


def seed_legal_paper(session: Session, *, practice_id: str, student_id: str) -> list[str]:
    """一张合法混合卷：50 分客观题 + 50 分主观题，参考要点与分值都合规。"""
    question_ids = [f"{practice_id}-q1", f"{practice_id}-q2"]
    session.add(
        PracticeSession(
            practiceId=practice_id,
            studentId=student_id,
            courseId="course-lock",
            courseTitle="锁内失败验收课程",
            chapterId="chapter-lock",
            videoIds=[],
            sessionType="practice",
            status="in_progress",
            startedAt=utcnow(),
            submittedAt=None,
            submitStartedAt=None,
            totalScore=None,
            fullScore=100.0,
            correctCount=None,
            questionCount=2,
        )
    )
    session.add(
        PracticeQuestion(
            questionId=question_ids[0],
            practiceId=practice_id,
            videoId=None,
            questionType="indefinite",
            content={"stem": "锁内失败验收-客观题", "options": OPTIONS},
            referenceAnswer=[0],
            explanation="",
            points=50.0,
            status="active",
        )
    )
    session.add(
        PracticeQuestion(
            questionId=question_ids[1],
            practiceId=practice_id,
            videoId=None,
            questionType="essay",
            content={"stem": "锁内失败验收-主观题"},
            referenceAnswer=["要点一", "要点二"],
            explanation="",
            points=50.0,
            status="active",
        )
    )
    session.commit()
    return question_ids


def snapshot(engine, practice_id: str) -> dict[str, Any]:
    with Session(engine) as session:
        practice = session.get(PracticeSession, practice_id)
        answers = session.scalars(
            select(PracticeAnswer).where(PracticeAnswer.practiceId == practice_id)
        ).all()
        return {
            "status": practice.status if practice else None,
            "submitStartedAt": (
                practice.submitStartedAt.isoformat()
                if practice and practice.submitStartedAt
                else None
            ),
            "submittedAt": (
                practice.submittedAt.isoformat() if practice and practice.submittedAt else None
            ),
            "answerRows": len(answers),
            "distinctQuestions": len({row.questionId for row in answers}),
            "totalScore": float(practice.totalScore) if practice and practice.totalScore is not None else None,
            "correctCount": int(practice.correctCount or 0) if practice else None,
            "manualRows": sum(1 for row in answers if row.gradingStatus == "manual"),
        }


def build_client(engine, llm: FakeLLMAdapter) -> TestClient:
    application = create_app()

    def _db():
        with Session(engine) as session:
            yield session

    application.dependency_overrides[db_dep] = _db
    application.dependency_overrides[llm_dep] = lambda: llm
    application.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: llm)
    return TestClient(application, raise_server_exceptions=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="锁内失败与重试验收（隔离 MySQL）")
    parser.add_argument("--dsn", required=True)
    parser.add_argument("--sha", default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    started_at = utcnow().isoformat()
    engine = create_engine(args.dsn, future=True)
    run_id = uuid.uuid4().hex[:6]
    practice_id = f"lockfail-{run_id}"
    student_id = "student-lock"

    with Session(engine) as session:
        question_ids = seed_legal_paper(
            session, practice_id=practice_id, student_id=student_id
        )
    payload = {
        "practiceId": practice_id,
        "studentId": student_id,
        "answers": [
            {"questionId": question_ids[0], "answer": [0]},
            {"questionId": question_ids[1], "answer": "我的作答"},
        ],
    }

    captured: list[dict[str, Any]] = []
    state = {"fail_next": True}

    def responder(prompt: str, **kwargs: Any) -> str:
        if state["fail_next"]:
            state["fail_next"] = False
            # 此刻已通过 try_claim_submission，处于提交锁内；直接读库留证。
            captured.append({"stage": "grading-call", **snapshot(engine, practice_id)})
            raise InternalError("模拟判分异常（取锁后）")
        return json.dumps({"score": 100.0, "feedback": "达标"}, ensure_ascii=False)

    llm = FakeLLMAdapter(responder=responder)
    client = build_client(engine, llm)

    first = client.post(GRADE_PATH, json=payload)
    after_failure = snapshot(engine, practice_id)
    retry = client.post(GRADE_PATH, json=payload)
    after_retry = snapshot(engine, practice_id)

    lock_snapshot = captured[0] if captured else {}
    checks = {
        "lockHeldDuringGrading": lock_snapshot.get("status") == "submitting"
        and lock_snapshot.get("submitStartedAt") is not None,
        "noAnswersBeforeGrading": lock_snapshot.get("answerRows") == 0,
        "failureIs500": first.status_code == 500
        and first.json().get("code") == 50000,
        "failureIsInjectedFault": first.json().get("message") == "模拟判分异常（取锁后）",
        "failureLeavesNoRows": after_failure["answerRows"] == 0,
        "failureKeepsDraft": after_failure["status"] == "in_progress",
        "failureReleasesLock": after_failure["submitStartedAt"] is None,
        "failureNotSubmitted": after_failure["submittedAt"] is None,
        "retrySucceeds": retry.status_code == 200,
        "retryWritesAllQuestions": after_retry["answerRows"] == 2
        and after_retry["distinctQuestions"] == 2,
        "retryTotalIs100": after_retry["totalScore"] == 100.0,
        "retryCorrectCountIs2": after_retry["correctCount"] == 2,
        "retryNoManualRows": after_retry["manualRows"] == 0,
    }

    report = {
        "run": "20261214-lock-failure",
        "runId": run_id,
        "startedAt": started_at,
        "startedAtNote": "UTC；本机为 Asia/Shanghai (+08:00)",
        "sha": args.sha,
        "dsn": mask_dsn(args.dsn),
        "server": server_info(engine),
        "practiceId": practice_id,
        "checks": checks,
        "passed": all(checks.values()),
        "failedChecks": [name for name, ok in checks.items() if not ok],
        "detail": {
            "lockSnapshotDuringGrading": lock_snapshot,
            "first": {
                "status": first.status_code,
                "code": first.json().get("code"),
                "message": first.json().get("message"),
                "traceId": first.json().get("traceId"),
            },
            "afterFailure": after_failure,
            "retry": {
                "status": retry.status_code,
                "code": retry.json().get("code"),
                "traceId": retry.json().get("traceId"),
            },
            "afterRetry": after_retry,
            "llmCalls": len(llm.calls),
        },
    }

    text_output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text_output, encoding="utf-8")
    print(text_output)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
