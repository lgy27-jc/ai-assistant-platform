"""SSE 事件协议与流式响应。"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from shared.infrastructure.web.sse import sse_event, sse_response


def test_sse_event_format():
    assert sse_event({"a": 1}, event="meta") == 'event: meta\ndata: {"a": 1}\n\n'
    assert sse_event("hello", event="delta") == "event: delta\ndata: hello\n\n"


def test_sse_response_streams_events():
    app = FastAPI()

    @app.get("/stream")
    def stream():
        return sse_response(
            [
                sse_event({"traceId": "t-1"}, event="meta"),
                sse_event({"text": "你"}, event="delta"),
                sse_event({"ok": True}, event="done"),
            ]
        )

    response = TestClient(app).get("/stream")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: meta" in response.text
    assert "event: done" in response.text


def test_sse_error_becomes_event():
    app = FastAPI()

    @app.get("/boom")
    def boom():
        def broken():
            yield sse_event({"text": "a"}, event="delta")
            raise RuntimeError("SECRET")

        return sse_response(broken())

    response = TestClient(app).get("/boom")
    assert response.status_code == 200
    assert "event: error" in response.text
    assert "SECRET" not in response.text
