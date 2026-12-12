"""FastAPI 应用入口：组合根。

只在这里装配中间件、异常处理器与路由，业务逻辑一律下沉到 `contexts`。
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.handlers import register_exception_handlers
from api.routes import include_domain_routers
from api.routes.health import router as health_router
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.db.session import create_all
from shared.infrastructure.observability import (
    TRACE_HEADER,
    RequestLogMiddleware,
    TraceIdMiddleware,
    configure_logging,
    get_logger,
)

logger = get_logger(__name__)


def prepare_database(settings: Settings | None = None) -> bool:
    """开发态自动建表（幂等）；生产走 Alembic，不自动建表。"""
    settings = settings or get_settings()
    if settings.environment == "dev" and settings.database_url.startswith("sqlite"):
        create_all()
        logger.info("dev sqlite tables ready", database_url=settings.database_url)
        return True
    return False


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # 放在 lifespan 而不是 import 期：测试导入 api.main 不会污染本地数据库。
    prepare_database()
    yield


def check_llm_configuration(settings: Settings) -> None:
    """启动时给出明确的 LLM 配置结论（不静默降级到假模型）。"""
    provider = (settings.llm_provider or "").strip().lower()
    if provider == "deepseek":
        if not settings.deepseek_api_key:
            logger.error(
                "DEEPSEEK_API_KEY 未配置：所有 LLM 接口将返回 503。"
                "请在 .env 或系统环境变量中配置 DEEPSEEK_API_KEY 后重启。"
            )
        else:
            logger.info(
                f"LLM_PROVIDER=deepseek 已就绪（model={settings.llm_model}）"
            )
    elif provider == "fake":
        if settings.environment.strip().lower() == "prod":
            logger.error("生产环境禁止 LLM_PROVIDER=fake：请改为 deepseek 并配置 KEY")
        else:
            logger.warning("LLM_PROVIDER=fake：仅用于自动化测试，生产环境必须改为 deepseek")
    else:
        logger.error(f"不支持的 LLM_PROVIDER={provider!r}：只能是 deepseek 或 fake（测试）")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(logging.DEBUG if settings.debug else logging.INFO)
    check_llm_configuration(settings)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
    )

    # 注意：后 add 的中间件位于外层。CORS 必须在最外层（预检请求不经过内层）。
    app.add_middleware(RequestLogMiddleware)
    app.add_middleware(TraceIdMiddleware)
    origins = settings.cors_origin_list or ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        # 通配 origin 与 credentials 不能同时开（浏览器会拒绝）
        allow_credentials="*" not in origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[TRACE_HEADER],
    )

    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(health_router, prefix="/api/v1")
    include_domain_routers(app)

    return app


app = create_app()
