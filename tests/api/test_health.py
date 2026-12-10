"""健康检查接口冒烟测试。"""

from fastapi.testclient import TestClient

from api.main import create_app


def test_health_returns_unified_envelope():
    client = TestClient(create_app())
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    assert body["message"] == "ok"
    assert body["data"]["status"] == "healthy"
    assert body["data"]["database"] == "ok"
    assert "llmConfigured" in body["data"]
    assert body["traceId"]
    assert response.headers["X-Trace-Id"] == body["traceId"]


def test_prefixed_health_echoes_incoming_trace_id():
    client = TestClient(create_app())
    response = client.get("/api/v1/health", headers={"X-Trace-Id": "t-fixed-123"})

    assert response.status_code == 200
    assert response.json()["traceId"] == "t-fixed-123"
    assert response.headers["X-Trace-Id"] == "t-fixed-123"
