"""Exercise real grading, persistence and analytics with controlled inputs."""

import json

import pytest
from sqlalchemy import select

from composition.dependencies import question_adapter_dep
from contracts.practice import Option, Question
from shared.common.exception import BadRequestError, InternalError
from shared.infrastructure.db.models import PracticeAnswer, PracticeQuestion, PracticeSession, Video
from shared.infrastructure.dependencies import lazy_llm_dep, llm_dep
from shared.infrastructure.testing import reset_caches

PRACTICE = "/api/v1/practice"
REPORT = "/api/v1/analytics/student/flow"


class FixedPaper:
    def generate_by_video(self, **kwargs):
        return [
            Question(
                id="a",
                type="indefinite",
                stem="选项",
                videoId="v",
                options=[Option(label=x, text=x) for x in "ABCD"],
                referenceAnswer=[0, 2],
            ),
            Question(id="b", type="essay", stem="论述", videoId="v", referenceAnswer=["要点"]),
            Question(
                id="c",
                type="code",
                stem="代码",
                videoId="v",
                blanks=2,
                code="___(1)___ + ___(2)___",
                referenceAnswer=["len(a)", "sum(a)"],
            ),
            Question(id="d", type="scenario", stem="场景", videoId="v", referenceAnswer="条件"),
        ]


@pytest.fixture
def no_model_key(client, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    reset_caches()
    for dependency in (llm_dep, lazy_llm_dep):
        monkeypatch.delitem(client.app.dependency_overrides, dependency)


def test_objective_paper_can_be_submitted_without_model_key(client, no_model_key):
    class ObjectivePaper(FixedPaper):
        def generate_by_video(self, **kwargs):
            questions = super().generate_by_video(**kwargs)
            return [q for q in questions if q.type in {"indefinite", "code"}]

    client.app.dependency_overrides[question_adapter_dep] = ObjectivePaper
    paper_data = client.post(
        f"{PRACTICE}/generate",
        json={"studentId": "flow", "videos": [{"videoId": "v"}], "courseDocument": "变量"},
    ).json()["data"]
    answers = {"indefinite": [0, 2], "code": ["len(a)", "sum(a)"]}
    assert {q["type"] for q in paper_data["questions"]} == set(answers)
    response = client.post(
        f"{PRACTICE}/grade",
        json={
            "studentId": "flow",
            "practiceId": paper_data["practiceId"],
            "answers": [
                {"questionId": q["id"], "answer": answers[q["type"]]}
                for q in paper_data["questions"]
            ],
        },
    )
    assert response.status_code == 200
    assert response.json()["data"]["totalScore"] == 100


@pytest.fixture
def paper(client, db_session):
    db_session.add(Video(videoId="v", chapterId="ch", title="测试章"))
    db_session.commit()
    client.app.dependency_overrides[question_adapter_dep] = FixedPaper
    response = client.post(
        f"{PRACTICE}/generate",
        json={"studentId": "flow", "videos": [{"videoId": "v"}], "courseDocument": "固定测试输入"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert [q["points"] for q in data["questions"]] == [40, 40, 10, 10]
    return {
        "studentId": "flow",
        "practiceId": data["practiceId"],
        "answers": [
            {"questionId": q["id"], "answer": answer}
            for q, answer in zip(
                data["questions"], [[0, 2], "定义", ["len(a)", ""], "方案"], strict=True
            )
        ],
    }


@pytest.mark.parametrize("pending", [True, False])
def test_grade_history_and_analytics(client, paper, db_session, fake_llm, pending):
    fake_llm.set_responses(
        [
            '{"score":60,"feedback":"论述达标"}',
            "invalid" if pending else '{"score":80,"feedback":"方案合理"}',
        ]
    )
    response = client.post(f"{PRACTICE}/grade", json=paper)
    assert response.status_code == 200
    grade = response.json()["data"]
    results = grade["results"]
    assert [r["score"] for r in results] == [40, 24, 5, None if pending else 8]
    assert results[-1]["needsManualReview"] is pending
    graded = [r for r in results if r["score"] is not None]
    assert sum(r["maxScore"] for r in graded) == (90 if pending else 100)
    last = db_session.scalar(
        select(PracticeAnswer).where(
            PracticeAnswer.questionId == paper["answers"][-1]["questionId"]
        )
    )
    assert last.gradingStatus == ("manual" if pending else "auto")
    assert last.score == results[-1]["score"]
    history = client.get(f"{PRACTICE}/history?studentId=flow").json()["data"]["sessions"]
    assert len(history) == 1
    for obj in (grade, history[0]):
        assert obj["practiceId"] == paper["practiceId"]
        assert (obj["totalScore"], obj["fullScore"]) == (69 if pending else 77, 100)
        assert (obj["correctCount"], obj["questionCount"]) == (2 if pending else 3, 4)
    data = client.get(REPORT).json()["data"]
    rate = 2 / 3 if pending else 3 / 4
    assert data["profile"]["overallAccuracy"] == pytest.approx(rate)
    assert data["profile"]["subjectiveAverageScore"] == pytest.approx(0.6 if pending else 0.7)
    assert data["masteryTrend"] == [
        {
            "chapterId": "ch",
            "chapterTitle": "ch",
            "periodDate": history[0]["submittedAt"][:10],
            "accuracy": pytest.approx(rate),
        }
    ]


def test_omitted_essay_and_repeat_do_not_call_model(client, paper, fake_llm):
    paper["answers"].pop(1)
    fake_llm.set_responses(['{"score":90,"feedback":"方案合理"}'])
    result = client.post(f"{PRACTICE}/grade", json=paper).json()["data"]
    assert result["results"][1]["score"] == 0
    assert len(fake_llm.calls) == 1
    repeat = client.post(f"{PRACTICE}/grade", json=paper)
    assert (repeat.status_code, repeat.json()["code"]) == (409, 40910)
    assert len(fake_llm.calls) == 1
    assert client.get(REPORT).json()["data"]["profile"]["subjectiveAverageScore"] == pytest.approx(
        0.45
    )


def test_model_error_log_matches_request_trace(client, paper, fake_llm, caplog):
    def unavailable(*args, **kwargs):
        raise ConnectionError("offline")

    fake_llm.responder = unavailable
    response = client.post(f"{PRACTICE}/grade", json=paper, headers={"X-Trace-Id": "flow-42"})
    assert response.status_code == 200
    events = [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name == "contexts.exam_grading.infrastructure.adapter"
    ]
    assert {event["questionId"] for event in events} == {
        paper["answers"][i]["questionId"] for i in (1, 3)
    }
    for event in events:
        assert event["traceId"] == response.headers["X-Trace-Id"] == "flow-42"
        assert event["practiceId"] == paper["practiceId"]
        assert event["exception"] == "ConnectionError"


class SnapshotConvertedToManual(AssertionError):
    """K01 only: the practice service silently persisted an invalid snapshot."""


def test_invalid_snapshot_aborts_submission(client, paper, db_session):
    qid = paper["answers"][0]["questionId"]
    db_session.get(PracticeQuestion, qid).points = 0
    db_session.commit()
    response = client.post(f"{PRACTICE}/grade", json=paper)
    session = db_session.get(PracticeSession, paper["practiceId"])
    rows = db_session.scalars(
        select(PracticeAnswer).where(PracticeAnswer.practiceId == paper["practiceId"])
    ).all()
    if (
        response.status_code == 200
        and session.status == "submitted"
        and any(
            row.questionId == qid and row.gradingStatus == "manual" and row.score is None
            for row in rows
        )
    ):
        raise SnapshotConvertedToManual(qid)
    assert (response.status_code, response.json()["code"]) == (500, 50000)
    assert session.status == "in_progress"
    assert not rows


def test_missing_key_preserves_blank_rejection_and_mixed_paper_scores(client, paper, no_model_key):
    blank = client.post(
        f"{PRACTICE}/grade", json={**paper, "answers": [], "confirmBlank": True}
    )
    assert (blank.status_code, blank.json()["code"]) == (400, 40000)
    response = client.post(f"{PRACTICE}/grade", json=paper)
    assert response.status_code == 200
    results = response.json()["data"]["results"]
    assert [item["score"] for item in results] == [40, None, 5, None]
    assert [item["needsManualReview"] for item in results] == [False, True, False, True]
    profile = client.get(REPORT).json()["data"]["profile"]
    assert profile["overallAccuracy"] == 0.5
    assert profile["subjectiveAverageScore"] is None


def test_confirmed_blank_paper_does_not_affect_analytics(client, paper, db_session, fake_llm):
    before = client.get(REPORT).json()["data"]
    for item, empty in zip(paper["answers"], [[], "  ", ["", "  "], None], strict=True):
        item["answer"] = empty
    response = client.post(f"{PRACTICE}/grade", json={**paper, "confirmBlank": True})
    assert (response.status_code, response.json()["code"]) == (400, 40000)
    session = db_session.get(PracticeSession, paper["practiceId"])
    assert session.status == "in_progress"
    assert session.submitStartedAt is None
    assert session.submittedAt is None
    assert db_session.scalars(select(PracticeAnswer)).all() == []
    assert client.get(REPORT).json()["data"] == before
    assert not fake_llm.calls


@pytest.mark.parametrize(
    ("error", "expected"), [(InternalError, (500, 50000)), (BadRequestError, (400, 40000))]
)
def test_error_after_claim_releases_lock_and_allows_retry(
    client, paper, db_session, fake_llm, error, expected
):
    def fail_grading(*args, **kwargs):
        raise error("模拟判分异常")

    fake_llm.responder = fail_grading
    response = client.post(f"{PRACTICE}/grade", json=paper)
    assert (response.status_code, response.json()["code"]) == expected
    assert len(fake_llm.calls) == 1
    session = db_session.get(PracticeSession, paper["practiceId"])
    assert (session.status, session.submitStartedAt, session.submittedAt) == (
        "in_progress", None, None
    )
    assert db_session.scalars(select(PracticeAnswer)).all() == []
    profile = client.get(REPORT).json()["data"]["profile"]
    assert profile["lastActiveAt"] is None
    assert profile["overallAccuracy"] is None

    fake_llm.responder = None
    fake_llm.set_responses(['{"score":100,"feedback":"达标"}'] * 2)
    retry = client.post(f"{PRACTICE}/grade", json=paper)
    assert retry.status_code == 200
    assert retry.json()["data"]["totalScore"] == 95
    db_session.refresh(session)
    assert (session.status, session.submitStartedAt) == ("submitted", None)
    assert len(db_session.scalars(select(PracticeAnswer)).all()) == 4
    assert client.get(REPORT).json()["data"]["profile"]["overallAccuracy"] == 0.75


def test_unsubmitted_and_foreign_requests_never_expose_or_write_results(
    client, paper, db_session, fake_llm
):
    url = f"{PRACTICE}/{paper['practiceId']}"
    for response, expected in [
        (client.get(url, params={"studentId": "flow"}), (400, 40000)),
        (client.get(url, params={"studentId": "other"}), (403, 40300)),
        (client.post(f"{PRACTICE}/grade", json={**paper, "studentId": "other"}), (403, 40300)),
    ]:
        assert (response.status_code, response.json()["code"]) == expected
        assert not response.json().get("data")
        assert "referenceAnswer" not in response.text
    assert not fake_llm.calls
    assert db_session.scalars(select(PracticeAnswer)).all() == []
    assert db_session.get(PracticeSession, paper["practiceId"]).status == "in_progress"


def test_wrong_but_nonblank_objective_answers_are_graded_without_inference(
    client, paper, fake_llm
):
    first, _, code, _ = paper["answers"]
    first["answer"] = [1]
    code["answer"] = ["wrong", "wrong"]
    paper["answers"] = [first, code]
    response = client.post(f"{PRACTICE}/grade", json=paper)
    assert response.status_code == 200
    assert response.json()["data"]["totalScore"] == 0
    assert not fake_llm.calls
    data = client.get(REPORT).json()["data"]
    assert data["profile"]["overallAccuracy"] == 0
    assert data["profile"]["subjectiveAverageScore"] == 0
    assert data["masteryTrend"][0]["accuracy"] == 0
    assert data["weakPoints"][0]["chapterId"] == "ch"
