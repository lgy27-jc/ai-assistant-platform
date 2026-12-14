"""从组卷到回顾与学情，只有模型输出使用离线样本。"""

import pytest
from sqlalchemy import select

from shared.infrastructure.db.models import PracticeQuestion, PracticeSession, Video
from tests.exam_paper_generation.infrastructure.test_adapter import _chapter_responder
from tests.learning_analytics.integration.test_grading_flow import (
    install_claimed_student_identity,
)

PRACTICE = "/api/v1/practice"


@pytest.fixture(autouse=True)
def _trust_claimed_student(client, monkeypatch):
    install_claimed_student_identity(client, monkeypatch)


@pytest.mark.parametrize(
    ("endpoint", "video_chapters", "expected_chapter"),
    [
        ("chapter-exam", ("ch1", "ch1"), "ch1"),
        ("generate", ("ch1", "ch1"), "ch1"),
        ("generate", ("ch1", "ch2"), None),
        ("generate", ("ch1", None), None),
        ("generate", ("ch1", ""), None),
        ("generate", ("   ",), None),
    ],
    ids=[
        "chapter-exam-ch1-ch1", "generate-ch1-ch1", "generate-ch2-None",
        "missing-video", "empty-chapter", "whitespace-chapter",
    ],
)
def test_sourceless_questions_follow_only_a_known_chapter(
    client, db_session, fake_llm, seed_purchase, endpoint, video_chapters, expected_chapter
):
    videos = {f"v{i}": chapter for i, chapter in enumerate(video_chapters, 1)}
    for video, chapter in videos.items():
        if chapter is None:
            continue  # 请求仍含该视频，但本地没有对应缓存。
        db_session.add(Video(videoId=video, chapterId=chapter, courseId="course", title=video))
    seed_purchase(db_session, "learner", "course")
    db_session.commit()
    fake_llm.responder = _chapter_responder
    payload = {
        "studentId": "learner",
        "videos": [{"videoId": video, "summary": "变量的定义"} for video in videos],
    }
    if endpoint == "chapter-exam":
        payload.update(chapterId="ch1", courseId="course")
    else:
        payload["courseDocument"] = "变量的定义与使用"
    response = client.post(f"{PRACTICE}/{endpoint}", json=payload)
    assert response.status_code == 200, response.text
    paper = response.json()["data"]
    pid = paper["practiceId"]
    questions = paper["questions"]
    if endpoint == "chapter-exam":
        assert len(questions) == 26
    assert db_session.get(PracticeSession, pid).chapterId == expected_chapter
    sources = db_session.scalars(
        select(PracticeQuestion.videoId).where(PracticeQuestion.practiceId == pid)
    ).all()
    assert sources == [None] * len(questions)

    fake_llm.responder = None
    fake_llm.set_responses(['{"score":100,"feedback":"达标"}'] * len(questions))
    answers = [
        {"questionId": q["id"], "answer": [0] if q["type"] == "indefinite" else "作答"}
        for q in questions
    ]
    response = client.post(
        f"{PRACTICE}/grade",
        json={"studentId": "learner", "practiceId": pid, "answers": answers},
    )
    assert response.status_code == 200
    grade = response.json()["data"]
    detail = client.get(f"{PRACTICE}/{pid}", params={"studentId": "learner"}).json()["data"]
    assert detail["status"] == "submitted"
    for view in (grade, detail):
        assert view["correctCount"] == view["questionCount"] == len(questions)
        assert view["totalScore"] == view["fullScore"] == 100
    assert {item["questionId"]: item["score"] for item in detail["items"]} == {
        q["id"]: q["points"] for q in questions
    }
    data = client.get("/api/v1/analytics/student/learner").json()["data"]
    assert data["profile"]["overallAccuracy"] == 1
    assert data["profile"]["subjectiveAverageScore"] == 1
    assert data["weakPoints"] == []
    chapters = [row["chapterId"] for row in data["masteryTrend"]]
    assert chapters == ([] if expected_chapter is None else [expected_chapter])
