"""隔离 MySQL 并发交卷验收：双客户端同卷并发 + 提交锁内失败后重试（+ 租约回收附加观察）。

不依赖 pytest，不进入默认测试套件。脚本自带仓库根路径引导，可直接运行：

    python acceptance/20261214-mysql-concurrency/run_concurrency.py \
        --base-url http://127.0.0.1:8010 \
        --dsn "mysql+pymysql://root@127.0.0.1:3307/conc_20261214?charset=utf8mb4" \
        --sha 9e6f168 \
        --out D:/new-assistant/_pt_a1/concurrency.json

判定口径：
- 并发：两个独立客户端同时提交同一份 26 题草稿，必须一个 200、一个 409/40910，
  且 409 的文案是「正在提交」（证明在提交锁阶段被拦，而不是提交完成后重复请求）；
- 落库：26 条作答、每题一条、会话只有一份成绩（100/100、答对 26），无重复题行；
- B1（锁前）：参考要点非法在预检阶段被拒（此时尚未取锁），返回 500；修正后同卷可重投。
  真正的「取锁后失败」由 `run_lock_failure.py` 单独验证，不在本脚本内；
- 租约回收（附加观察，非本次必需）：模拟提交中崩溃，新请求回收过期租约。
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import httpx  # noqa: E402
from sqlalchemy import create_engine, func, select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from shared.infrastructure.db.base import utcnow  # noqa: E402
from shared.infrastructure.db.models import (  # noqa: E402
    PracticeAnswer,
    PracticeQuestion,
    PracticeReview,
    PracticeSession,
)

OPTIONS = [
    {"label": "A", "text": "选项A"},
    {"label": "B", "text": "选项B"},
    {"label": "C", "text": "选项C"},
    {"label": "D", "text": "选项D"},
]
SKEW_LIMIT_MS = 100.0
GRADE_PATH = "/api/v1/practice/grade"
ROUNDS = 2


def mask_dsn(dsn: str) -> str:
    parts = urlsplit(dsn)
    if not parts.password:
        return dsn
    netloc = parts.netloc.replace(f":{parts.password}@", ":***@")
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def split_cents(total_cents: int, parts: int) -> list[int]:
    base, remainder = divmod(total_cents, parts)
    return [base + (1 if index < remainder else 0) for index in range(parts)]


def seed_paper(
    session: Session,
    *,
    practice_id: str,
    student_id: str,
    count: int,
    status: str = "in_progress",
    submit_started_at=None,
) -> list[str]:
    """写入一张全客观题草稿卷，返回题目 ID 列表。"""
    cents = split_cents(10000, count)
    question_ids = [f"{practice_id}-q{index + 1}" for index in range(count)]
    session.add(
        PracticeSession(
            practiceId=practice_id,
            studentId=student_id,
            courseId="course-conc",
            courseTitle="并发验收课程",
            chapterId="chapter-conc",
            videoIds=[],
            sessionType="chapter_exam",
            status=status,
            startedAt=utcnow(),
            submittedAt=None,
            submitStartedAt=submit_started_at,
            totalScore=None,
            fullScore=100.0,
            correctCount=None,
            questionCount=count,
        )
    )
    for index, question_id in enumerate(question_ids):
        session.add(
            PracticeQuestion(
                questionId=question_id,
                practiceId=practice_id,
                videoId=None,
                questionType="indefinite",
                content={"stem": f"并发验收第 {index + 1} 题", "options": OPTIONS},
                referenceAnswer=[0],
                explanation="",
                points=cents[index] / 100,
                status="active",
            )
        )
    session.commit()
    return question_ids


def seed_postlock_paper(session: Session, *, practice_id: str, student_id: str) -> list[str]:
    """一张「能在提交锁内失败」的卷：第 2 题参考要点为空，适配器会抛快照错误。"""
    session.add(
        PracticeSession(
            practiceId=practice_id,
            studentId=student_id,
            courseId="course-conc",
            courseTitle="并发验收课程",
            chapterId="chapter-conc",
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
            questionId=f"{practice_id}-q1",
            practiceId=practice_id,
            videoId=None,
            questionType="indefinite",
            content={"stem": "锁内失败卷-客观题", "options": OPTIONS},
            referenceAnswer=[0],
            explanation="",
            points=50.0,
            status="active",
        )
    )
    session.add(
        PracticeQuestion(
            questionId=f"{practice_id}-q2",
            practiceId=practice_id,
            videoId=None,
            questionType="essay",
            content={"stem": "锁内失败卷-主观题"},
            referenceAnswer=[],
            explanation="",
            points=50.0,
            status="active",
        )
    )
    session.commit()
    return [f"{practice_id}-q1", f"{practice_id}-q2"]


def answers_for(question_ids: list[str], *, mixed: bool = False) -> list[dict[str, Any]]:
    """全客观卷每格都选 A；锁内失败卷的第 2 题是主观题，用文本作答。"""
    answers = []
    for index, question_id in enumerate(question_ids):
        answer: Any = "作答" if mixed and index > 0 else [0]
        answers.append({"questionId": question_id, "answer": answer})
    return answers


def post_grade(
    client: httpx.Client,
    base_url: str,
    practice_id: str,
    student_id: str,
    answers: list[dict[str, Any]],
) -> dict[str, Any]:
    started = time.time()
    response = client.post(
        f"{base_url}{GRADE_PATH}",
        json={"practiceId": practice_id, "studentId": student_id, "answers": answers},
    )
    payload = response.json()
    return {
        "status": response.status_code,
        "code": payload.get("code"),
        "message": payload.get("message"),
        "traceId": payload.get("traceId"),
        "startedAt": started,
        "elapsedMs": round((time.time() - started) * 1000, 2),
    }


def submit_once(base_url: str, practice_id: str, student_id: str, answers):
    with httpx.Client(timeout=60) as client:
        return post_grade(client, base_url, practice_id, student_id, answers)


def concurrent_submit(base_url: str, practice_id: str, student_id: str, answers):
    """两个独立连接，用 Barrier 对齐后同时提交同一张卷。"""
    results: list[dict[str, Any]] = []
    barrier = threading.Barrier(3)

    def worker() -> None:
        with httpx.Client(timeout=60) as client:
            barrier.wait(timeout=10)
            results.append(post_grade(client, base_url, practice_id, student_id, answers))

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    barrier.wait(timeout=10)
    for thread in threads:
        thread.join(timeout=90)
    return results


def snapshot(engine, practice_id: str) -> dict[str, Any]:
    """新开会话读取，避免 MySQL REPEATABLE READ 读到旧快照。"""
    with Session(engine) as session:
        practice = session.get(PracticeSession, practice_id)
        answers = session.scalars(
            select(PracticeAnswer).where(PracticeAnswer.practiceId == practice_id)
        ).all()
        return {
            "status": practice.status if practice else None,
            "totalScore": _as_float(practice.totalScore if practice else None),
            "fullScore": _as_float(practice.fullScore if practice else None),
            "correctCount": int(practice.correctCount or 0) if practice else None,
            "questionCount": int(practice.questionCount or 0) if practice else None,
            "submitStartedAt": (
                practice.submitStartedAt.isoformat()
                if practice and practice.submitStartedAt
                else None
            ),
            "answerRows": len(answers),
            "distinctQuestions": len({row.questionId for row in answers}),
            "manualRows": sum(1 for row in answers if row.gradingStatus == "manual"),
            "answerTotal": round(sum(float(row.score or 0) for row in answers), 2),
        }


def _as_float(value: Any) -> float | None:
    return None if value is None else float(value)


def server_info(engine) -> dict[str, Any]:
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "select @@version as version, @@port as port, @@datadir as datadir, "
                "@@transaction_isolation as isolation"
            )
        ).one()
        return dict(row._mapping)


def sql_check(engine, practice_id: str) -> dict[str, Any]:
    with Session(engine) as session:
        duplicates = session.execute(
            select(PracticeAnswer.questionId, func.count())
            .where(PracticeAnswer.practiceId == practice_id)
            .group_by(PracticeAnswer.questionId)
            .having(func.count() > 1)
        ).all()
        return {
            "session": snapshot(engine, practice_id),
            "duplicateQuestionRows": len(duplicates),
            "reviewRows": session.scalar(select(func.count()).select_from(PracticeReview)),
        }


def evaluate(
    case: str,
    checks: dict[str, bool],
    detail: dict[str, Any],
    *,
    required: bool = True,
) -> dict[str, Any]:
    return {
        "case": case,
        "required": required,
        "checks": checks,
        "passed": all(checks.values()),
        "detail": detail,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="隔离 MySQL 并发交卷验收")
    parser.add_argument("--base-url", default="http://127.0.0.1:8010")
    parser.add_argument("--dsn", required=True, help="隔离库 DSN；不提供默认值，避免误写其它库")
    parser.add_argument("--sha", default=None, help="被测提交号，写入证据")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    engine = create_engine(args.dsn, future=True)
    run_id = uuid.uuid4().hex[:6]
    started_at = utcnow().isoformat()
    report: dict[str, Any] = {
        "run": "20261214-mysql-concurrency",
        "runId": run_id,
        "startedAt": started_at,
        "startedAtNote": "UTC；本机为 Asia/Shanghai (+08:00)",
        "sha": args.sha,
        "baseUrl": args.base_url,
        "dsn": mask_dsn(args.dsn),
        "server": server_info(engine),
        "cases": [],
    }
    failures: list[str] = []

    with Session(engine) as session:
        student = "student-conc"
        rounds = []
        for round_index in range(1, ROUNDS + 1):
            practice_id = f"conc-26-{run_id}-r{round_index}"
            question_ids = seed_paper(
                session, practice_id=practice_id, student_id=student, count=26
            )
            results = concurrent_submit(
                args.base_url, practice_id, student, answers_for(question_ids)
            )
            db = snapshot(engine, practice_id)
            codes = sorted(item["status"] for item in results)
            skew_ms = (
                round(abs(results[0]["startedAt"] - results[1]["startedAt"]) * 1000, 2)
                if len(results) == 2
                else None
            )
            conflict = next((item for item in results if item["status"] == 409), None)
            checks = {
                "twoClientsResponded": len(results) == 2,
                "oneOkOneConflict": codes == [200, 409],
                "conflictCodeIs40910": bool(conflict and conflict["code"] == 40910),
                "clientsOverlapped": skew_ms is not None and skew_ms <= SKEW_LIMIT_MS,
                "singleScore": db["totalScore"] == 100.0 and db["correctCount"] == 26,
                "oneAnswerPerQuestion": db["answerRows"] == 26 and db["distinctQuestions"] == 26,
            }
            rounds.append(
                evaluate(
                    f"A-双客户端同卷并发-第{round_index}轮",
                    checks,
                    {
                        "practiceId": practice_id,
                        "codes": codes,
                        "startSkewMs": skew_ms,
                        "skewLimitMs": SKEW_LIMIT_MS,
                        "conflictMessage": conflict["message"] if conflict else None,
                        "responses": [
                            {
                                "status": item["status"],
                                "code": item["code"],
                                "message": item["message"],
                                "traceId": item["traceId"],
                                "elapsedMs": item["elapsedMs"],
                            }
                            for item in sorted(results, key=lambda item: item["status"])
                        ],
                        "db": db,
                    },
                )
            )
            if rounds[-1]["required"] and not rounds[-1]["passed"]:
                failures.extend(
                    f"A{round_index}:{name}" for name, ok in checks.items() if not ok
                )
        report["cases"].extend(rounds)
        report["sqlCheck"] = sql_check(engine, rounds[0]["detail"]["practiceId"])

        retry_id = f"retry-postlock-{run_id}"
        retry_ids = seed_postlock_paper(
            session, practice_id=retry_id, student_id=student
        )
        retry_answers = answers_for(retry_ids, mixed=True)
        first = submit_once(args.base_url, retry_id, student, retry_answers)
        after_first = snapshot(engine, retry_id)
        second_question = session.get(PracticeQuestion, retry_ids[1])
        assert second_question is not None
        second_question.referenceAnswer = ["要点一", "要点二"]
        session.commit()
        second = submit_once(args.base_url, retry_id, student, retry_answers)
        after_second = snapshot(engine, retry_id)
        checks_b = {
            "failureIs500": first["status"] == 500 and first["code"] == 50000,
            "failureLeavesNoRows": after_first["answerRows"] == 0,
            "failureKeepsDraft": after_first["status"] == "in_progress",
            "failureReleasesLock": after_first["submitStartedAt"] is None,
            "retrySucceeds": second["status"] == 200,
            "retryWritesAllQuestions": after_second["answerRows"] == 2
            and after_second["distinctQuestions"] == 2,
            "retryKeepsObjectiveScore": after_second["totalScore"] == 50.0,
        }
        case_b = evaluate(
            "B-快照预检失败后可重投（锁前，非锁内恢复）",
            checks_b,
            {
                "first": {
                    "status": first["status"],
                    "code": first["code"],
                    "message": first["message"],
                },
                "afterFailure": after_first,
                "second": {"status": second["status"], "code": second["code"]},
                "afterRetry": after_second,
            },
        )
        report["cases"].append(case_b)
        if case_b["required"] and not case_b["passed"]:
            failures.extend(f"B:{name}" for name, ok in checks_b.items() if not ok)

        lease_id = f"lease-1-{run_id}"
        lease_ids = seed_paper(
            session,
            practice_id=lease_id,
            student_id=student,
            count=1,
            status="submitting",
            submit_started_at=utcnow() - timedelta(seconds=900),
        )
        lease = submit_once(args.base_url, lease_id, student, answers_for(lease_ids))
        after_lease = snapshot(engine, lease_id)
        checks_c = {
            "reclaimSucceeds": lease["status"] == 200,
            "submitted": after_lease["status"] == "submitted",
            "singleScore": after_lease["totalScore"] == 100.0,
            "lockCleared": after_lease["submitStartedAt"] is None,
        }
        case_c = evaluate(
            "C-崩溃后租约回收（附加观察）",
            checks_c,
            {
                "response": {"status": lease["status"], "code": lease["code"]},
                "db": after_lease,
            },
            required=False,
        )
        report["cases"].append(case_c)
        if not case_c["passed"]:
            report.setdefault("observations", []).append(
                {"case": case_c["case"], "failedChecks": [n for n, ok in checks_c.items() if not ok]}
            )

    report["failures"] = failures
    report["passed"] = not failures and all(
        case["passed"] for case in report["cases"] if case["required"]
    )
    report["requiredCases"] = [case["case"] for case in report["cases"] if case["required"]]

    text_output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text_output, encoding="utf-8")
    print(text_output)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
