"""FastAPI 应用入口。"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect

from app.config import get_settings
from app.database import engine, existing_columns
from app.errors import new_trace_id, ok, register_exception_handlers, trace_id_var
from app.resources import RESOURCE_MAP
from app.routers import api, auth

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("admin")

settings = get_settings()


def _log_startup() -> None:
    logger.info("后台服务启动：%s", settings.app_name)
    logger.info("数据源：%s", settings.database_url)
    db_path = settings.sqlite_path
    if db_path and not Path(db_path).exists():
        logger.warning("数据库文件不存在：%s", db_path)
    if "rubric_result" not in existing_columns("practice_answer"):
        logger.info(
            "提示：当前数据库 practice_answer 表没有 rubric_result 列，"
            "后台已按实际列自适应，不会修改原库结构。"
        )
    else:
        logger.info("practice_answer.rubric_result 列已存在，答题记录可查看逐项批改证据。")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _log_startup()
    yield


app = FastAPI(
    title=settings.app_name,
    description="码帮智教育智能体平台 · 独立后台管理系统",
    version="1.0.0",
    docs_url="/docs",
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=settings.cors_origin_list != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def trace_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
    trace_id = new_trace_id()
    token = trace_id_var.set(trace_id)
    try:
        response = await call_next(request)
    finally:
        trace_id_var.reset(token)
    response.headers["X-Trace-Id"] = trace_id
    return response


register_exception_handlers(app)

app.include_router(auth.router, prefix="/admin-api/auth")
app.include_router(api.router, prefix="/admin-api")


@app.get("/admin-api/health")
def health() -> dict:
    table_names = set(inspect(engine).get_table_names())
    expected = {resource.table for resource in RESOURCE_MAP.values()}
    missing = sorted(expected - table_names)
    answer_columns = existing_columns("practice_answer")
    db_path = settings.sqlite_path
    return ok(
        {
            "status": "ok" if not missing else "degraded",
            "app": settings.app_name,
            "environment": settings.environment,
            "databaseUrl": settings.database_url,
            "databaseFileExists": bool(db_path) and Path(db_path).exists(),
            "tables": len(table_names),
            "missingTables": missing,
            "practiceAnswerHasRubricResult": "rubric_result" in answer_columns,
            "projectRoot": settings.project_root,
            "serverTime": datetime.now(timezone(timedelta(hours=8))).isoformat(
                timespec="seconds"
            ),
        }
    )


@app.get("/")
def root() -> dict:
    return ok(
        {
            "name": settings.app_name,
            "docs": "/docs",
            "health": "/admin-api/health",
            "frontend": "http://127.0.0.1:5174",
        }
    )


