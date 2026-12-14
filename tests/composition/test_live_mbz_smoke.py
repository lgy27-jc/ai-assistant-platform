"""真实 MBZ 公共数据 → 组员领域生成逻辑的端到端冒烟测试。

用 pytest.mark.live 标记：默认随 pytest 运行（MockTransport 无需外网时）；
`MBZ_LIVE_SMOKE=1` 时连真实 www.mbz-edu.cn 验证 FR-010/012/036。
默认测试环境关闭公共目录注入，这里直接用真实客户端并覆盖依赖。
"""

import json
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from contexts.self_practice.interface.dependencies import get_course_client
from shared.infrastructure.dependencies import LazyLLM, db_dep, llm_dep, lazy_llm_dep
from shared.infrastructure.llm import FakeLLMAdapter
from shared.infrastructure.testing import build_test_engine


def _requested_count(prompt: str, marker: str) -> int:
    import re

    match = re.search(rf"生成 (\d+) 道{marker}", prompt)
    return int(match.group(1)) if match else 1


def _responder(prompt: str, **_: object) -> str:
    """按 prompt 声明的题量返回足量题目（与出题生产者单测口径一致）。"""
    if "不定项选择题" in prompt:
        count = _requested_count(prompt, "不定项选择题")
        return json.dumps(
            {
                "questions": [
                    {
                        "stem": f"不定项 {i}",
                        "options": [
                            {"label": label, "text": "内容"} for label in "ABCD"
                        ],
                        "correctLabels": ["A"],
                        "explanation": "解析",
                    }
                    for i in range(max(count, 1))
                ]
            },
            ensure_ascii=False,
        )
    if "论述题" in prompt:
        count = _requested_count(prompt, "论述题")
        return json.dumps(
            {
                "questions": [
                    {
                        "stem": f"论述 {i}",
                        "referenceAnswer": ["要点一", "要点二", "要点三"],
                        "explanation": "解析",
                    }
                    for i in range(max(count, 1))
                ]
            },
            ensure_ascii=False,
        )
    if "场景分析题" in prompt:
        count = _requested_count(prompt, "场景分析题")
        return json.dumps(
            {
                "questions": [
                    {
                        "scenario": f"场景 {i}",
                        "stem": f"请分析 {i}",
                        "referenceAnswer": ["条件一"],
                        "explanation": "解析",
                    }
                    for i in range(max(count, 1))
                ]
            },
            ensure_ascii=False,
        )
    return "{}"


@pytest.mark.skipif(
    os.getenv("MBZ_LIVE_SMOKE") != "1",
    reason="设置 MBZ_LIVE_SMOKE=1 后连接真实 www.mbz-edu.cn",
)
def test_live_data_feeds_practice_and_exam(monkeypatch):
    monkeypatch.setenv("MBZ_PUBLIC_CATALOG_ENABLED", "true")
    from api.main import create_app
    from composition.course_catalog import PublicMbzCourseCatalog

    app = create_app()
    engine = build_test_engine("sqlite://")

    def _db():
        with Session(engine) as session:
            yield session

    fake = FakeLLMAdapter(responder=_responder)
    catalog = PublicMbzCourseCatalog(cache_ttl=600)
    app.dependency_overrides[db_dep] = _db
    app.dependency_overrides[llm_dep] = lambda: fake
    app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: fake)
    app.dependency_overrides[get_course_client] = lambda: catalog

    client = TestClient(app, raise_server_exceptions=False)
    courses = client.get("/api/v1/practice/courses").json()["data"]["courses"]
    assert courses
    course_id = courses[0]["courseId"]

    videos = client.get(
        "/api/v1/practice/available-videos",
        params={"courseId": course_id, "scope": "course"},
    ).json()["data"]["videos"]
    assert videos
    assert any(item.get("summary") for item in videos)
    assert any(item.get("contentMd") for item in videos)

    exam = client.post(
        "/api/v1/practice/chapter-exam",
        json={
            "studentId": "live_smoke",
            "chapterId": course_id,
            "courseId": course_id,
            "courseTitle": courses[0]["title"],
            "videos": [
                {
                    "videoId": item["videoId"],
                    "title": item["title"],
                    "summary": item.get("summary") or "知识点",
                }
                for item in videos[:2]
            ],
        },
    )
    assert exam.status_code == 200, exam.text
    assert exam.json()["code"] == 0
    assert exam.json()["data"]["questions"]

    practice = client.post(
        "/api/v1/practice/generate",
        json={
            "studentId": "live_smoke",
            "courseDocument": videos[0]["contentMd"],
            "videos": [{"videoId": videos[0]["videoId"]}],
        },
    )
    assert practice.status_code == 200, practice.text
    assert practice.json()["code"] == 0
    assert practice.json()["data"]["questions"]
