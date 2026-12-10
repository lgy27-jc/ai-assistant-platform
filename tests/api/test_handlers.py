"""异常处理器：所有错误统一转为 {code, message, data, traceId}。"""

from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from api.handlers import register_exception_handlers
from shared.common.exception import BadRequestError, NotFoundError
from shared.infrastructure.config import Settings
from shared.infrastructure.observability import TraceIdMiddleware


class Payload(BaseModel):
    studentId: str


def _client() -> TestClient:
    app = FastAPI()
    app.add_middleware(TraceIdMiddleware)
    register_exception_handlers(app)

    @app.get("/bad-request")
    def bad_request():
        raise BadRequestError("视频内容缺失")

    @app.get("/not-found")
    def not_found():
        raise NotFoundError()

    @app.get("/boom")
    def boom():
        raise RuntimeError("SECRET-INTERNAL-DETAIL")

    @app.post("/validate")
    def validate(payload: Payload):
        return {}

    return TestClient(app, raise_server_exceptions=False)


def test_app_exception_handler():
    response = _client().get("/bad-request")
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == 40000
    assert body["message"] == "视频内容缺失"
    assert body["data"] is None  # 非 debug 不回传 details
    assert body["traceId"]


def test_not_found_handler():
    response = _client().get("/not-found")
    assert response.status_code == 404
    assert response.json()["code"] == 40400


def test_unexpected_error_hides_details():
    response = _client().get("/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["code"] == 50000
    assert "SECRET-INTERNAL-DETAIL" not in response.text


def test_validation_error_handler():
    response = _client().post("/validate", json={})
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == 40000
    assert body["data"][0]["field"][-1] == "studentId"


def test_exception_details_with_datetime_are_json_safe(monkeypatch):
    """details 里带 datetime 时不能 500（JSONResponse 必须先 jsonable_encoder）。"""
    monkeypatch.setattr("api.handlers.get_settings", lambda: Settings(debug=True))
    app = FastAPI()
    app.add_middleware(TraceIdMiddleware)
    register_exception_handlers(app)

    @app.get("/bad-with-time")
    def bad_with_time():
        raise BadRequestError("内容缺失", details={"at": datetime(2026, 12, 10, 4, 0, 0)})

    response = TestClient(app, raise_server_exceptions=False).get("/bad-with-time")
    assert response.status_code == 400
    assert response.json()["data"]["at"].startswith("2026-12-10T")


def test_method_not_allowed_maps_to_40500():
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/only-get")
    def only_get():
        return {}

    response = TestClient(app).post("/only-get")
    assert response.status_code == 405
    assert response.json()["code"] == 40500
