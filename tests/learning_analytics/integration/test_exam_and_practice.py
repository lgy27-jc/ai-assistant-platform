"""FR-038: two histories, one report. The only code identifier in the sample is total."""

from collections import Counter
from datetime import datetime

import pytest
from sqlalchemy import select

from composition.dependencies import question_adapter_dep
from contexts.self_practice.interface.dependencies import get_course_client
from shared.infrastructure.db.models import PracticeAnswer, Video
from tests.exam_paper_generation.infrastructure.test_adapter import _chapter_responder
from tests.learning_analytics.integration.test_grading_flow import FixedPaper
from tests.learning_analytics.support import install_claimed_student_identity

PRACTICE = "/api/v1/practice"
STUDENT = {"studentId": "combined"}
REPORT = "/api/v1/analytics/student/combined"


@pytest.fixture(autouse=True)
def _trust_claimed_student(client, monkeypatch):
    install_claimed_student_identity(client, monkeypatch)


def exam_material(db, blocks):
    videos = []
    for index in range(10):
        title = f"累加练习{index}"
        summary = f"计算第{index}组的累计值"
        if index < len(blocks):
            lines = ["total = 0"] + [f"total += {n}" for n in range(1, blocks[index])]
            summary += "\n```python\n" + "\n".join(lines) + "\n```"
        video_id = f"v{index}" if index else "v"  # FixedPaper references video v.
        db.add(
            Video(
                videoId=video_id,
                courseId="course",
                chapterId="ch",
                title=title,
                summary=summary,
                contentMd=f"# {title}\n{summary}",
            )
        )
        videos.append({"videoId": video_id, "title": title, "summary": summary})
    db.commit()
    return dict(STUDENT, courseId="course", chapterId="ch", courseTitle="入门", videos=videos)


def start_exam(client, db, model, blocks, seed_purchase):
    client.app.dependency_overrides[get_course_client] = lambda: None
    seed_purchase(db, STUDENT["studentId"], "course")
    model.responder = _chapter_responder
    response = client.post(f"{PRACTICE}/chapter-exam", json=exam_material(db, blocks))
    model.responder = None
    assert response.status_code == 200, response.text
    assert "referenceAnswer" not in response.text and "explanation" not in response.text
    return response.json()["data"]


@pytest.mark.parametrize("blocks", [(), (14,), (8, 7)])
def test_only_one_qualifying_block_can_trigger_a_code_question(
    client, db_session, fake_llm, seed_purchase, blocks
):
    exam = start_exam(client, db_session, fake_llm, blocks, seed_purchase)
    assert Counter(q["type"] for q in exam["questions"]) == {
        "indefinite": 20,
        "essay": 5,
        "scenario": 1,
    }
    assert sum(q["points"] for q in exam["questions"]) == pytest.approx(100)
    assert exam["warnings"] == []


def submit_and_check_review(client, paper, answers, *, score, correct):
    pid = paper["practiceId"]
    payload = dict(
        STUDENT,
        practiceId=pid,
        answers=[
            {"questionId": q["id"], "answer": answer}
            for q, answer in zip(paper["questions"], answers, strict=True)
        ],
    )
    response = client.post(f"{PRACTICE}/grade", json=payload)
    assert response.status_code == 200
    grade = response.json()["data"]
    repeat = client.post(f"{PRACTICE}/grade", json=payload)
    assert (repeat.status_code, repeat.json()["code"]) == (409, 40910)
    review = client.get(f"{PRACTICE}/{pid}", params=STUDENT).json()["data"]
    for view in (grade, review):
        assert view["practiceId"] == pid
        assert view["totalScore"] == score
        assert view["fullScore"] == 100
        assert view["correctCount"] == correct
        assert view["questionCount"] == len(answers)
    results = {r["questionId"]: r for r in grade["results"]}
    items = {r["questionId"]: r for r in review["items"]}
    assert len(results) == len(items) == len(answers)
    for answer in payload["answers"]:
        key = answer["questionId"]
        assert items[key]["answer"] == answer["answer"]
        assert all(items[key][field] == value for field, value in results[key].items())
        assert items[key]["feedback"] and items[key]["referenceAnswer"]
    return review


def history(client, kind=None):
    params = dict(STUDENT, sessionType=kind) if kind else STUDENT
    return client.get(f"{PRACTICE}/history", params=params).json()["data"]["sessions"]


def check_report(client, accuracy, average):
    data = client.get(REPORT).json()["data"]
    assert data["profile"]["overallAccuracy"] == pytest.approx(accuracy)
    assert data["profile"]["subjectiveAverageScore"] == pytest.approx(average)
    assert [
        (row["chapterId"], row["periodDate"], row["accuracy"]) for row in data["masteryTrend"]
    ] == [("ch", "2026-12-12", pytest.approx(accuracy))]
    assert data["weakPoints"] == []


def test_exam_and_pending_practice_have_separate_histories_and_shared_stats(
    client, db_session, fake_llm, monkeypatch, seed_purchase
):
    # Keep both submissions on one Beijing day, with distinct times for history ordering.
    monkeypatch.setattr(
        "contexts.self_practice.application.service.utcnow", lambda: datetime(2026, 12, 12, 1)
    )
    exam = start_exam(client, db_session, fake_llm, (15,), seed_purchase)
    questions = exam["questions"]
    assert Counter(q["type"] for q in questions) == {
        "indefinite": 20,
        "essay": 5,
        "code": 1,
        "scenario": 1,
    }
    code = next(q for q in questions if q["type"] == "code")
    assert code["code"].count("___(1)___") == 1
    fake_llm.set_responses(['{"score":100,"feedback":"符合要点"}'] * 6)
    answers = {"indefinite": [0], "code": ["total"], "essay": "逐项求和", "scenario": "累计结果"}
    wrong = next(q["id"] for q in questions if q["type"] == "indefinite")
    review = submit_and_check_review(
        client,
        exam,
        [[1] if q["id"] == wrong else answers[q["type"]] for q in questions],
        score=98,
        correct=26,
    )
    assert all(item["explanation"] for item in review["items"])
    earned = Counter()
    for item in review["items"]:
        earned[item["type"]] += item["score"]
    assert earned == {"indefinite": 38, "essay": 40, "code": 10, "scenario": 10}
    assert [item["questionId"] for item in review["items"] if not item["isCorrect"]] == [wrong]
    check_report(client, 26 / 27, 1)

    monkeypatch.setattr(
        "contexts.self_practice.application.service.utcnow", lambda: datetime(2026, 12, 12, 2)
    )
    client.app.dependency_overrides[question_adapter_dep] = FixedPaper
    generation = client.post(
        f"{PRACTICE}/generate",
        json=dict(STUDENT, videos=[{"videoId": "v"}], courseDocument="累计值"),
    )
    assert generation.status_code == 200, generation.text
    practice = generation.json()["data"]
    assert history(client, "practice") == []
    fake_llm.set_responses(['{"score":60,"feedback":"达标"}', "invalid", "invalid"])
    pending = submit_and_check_review(
        client, practice, [[0, 2], "定义", ["len(a)", ""], "方案"], score=69, correct=2
    )
    assert [item["score"] for item in pending["items"]] == [40, 24, 5, None]
    assert pending["items"][-1]["needsManualReview"]
    assert client.get(f"{PRACTICE}/{exam['practiceId']}", params=STUDENT).json()["data"] == review
    exams, practices = history(client, "chapter_exam"), history(client, "practice")
    assert [row["practiceId"] for row in exams] == [exam["practiceId"]]
    assert exams[0]["courseTitle"] == "入门"
    assert [row["practiceId"] for row in practices] == [practice["practiceId"]]
    for row, detail in ((exams[0], review), (practices[0], pending)):
        for key in (
            "sessionType",
            "submittedAt",
            "totalScore",
            "fullScore",
            "correctCount",
            "questionCount",
        ):
            assert row[key] == detail[key]
    assert history(client) == practices + exams
    check_report(client, 28 / 30, 6.6 / 7)
    rows = db_session.scalars(select(PracticeAnswer).where(PracticeAnswer.studentId == "combined"))
    assert Counter(row.practiceId for row in rows) == {
        exam["practiceId"]: 27,
        practice["practiceId"]: 4,
    }
