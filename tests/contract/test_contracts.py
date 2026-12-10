"""跨领域契约：统一信封、路由前缀、trace、CORS。"""

DOCS_PATHS = {"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}


def test_unknown_route_uses_envelope(client):
    response = client.get("/api/v1/not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == 40400
    assert body["traceId"]


def test_method_not_allowed_uses_envelope(client):
    response = client.post("/health")
    assert response.status_code == 405
    assert response.json()["code"] == 40500


def test_health_envelope(client):
    body = client.get("/health").json()
    assert set(body) == {"code", "message", "data", "traceId"}
    assert body["code"] == 0


def test_all_business_routes_use_v1_prefix(app):
    # FastAPI 0.162 的 app.routes 含 _IncludedRouter（path=None），用 OpenAPI 路径校验更稳。
    for path in app.openapi()["paths"]:
        if path in DOCS_PATHS:
            continue
        assert path.startswith("/api/v1") or path == "/health", path


def test_cors_allows_frontend_and_exposes_trace(client):
    response = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code in (200, 204)
    assert response.headers.get("access-control-allow-origin") in {
        "*",
        "http://localhost:5173",
    }

    plain = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert "x-trace-id" in plain.headers.get("access-control-expose-headers", "").lower()
