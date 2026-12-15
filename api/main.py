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
from api.routes.auth import router as auth_router
from api.routes.health import router as health_router
from contexts.self_practice.interface.dependencies import get_course_client
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.db.schema_check import missing_schema_items
from shared.infrastructure.db.session import create_all, get_engine
from shared.infrastructure.observability import (
    TRACE_HEADER,
    RequestLogMiddleware,
    TraceIdMiddleware,
    configure_logging,
    get_logger,
)

logger = get_logger(__name__)


def prepare_database(settings: Settings | None = None) -> bool:
    """开发态自动建表（幂等）+ 旧库结构检查；生产走 Alembic，不自动建表。

    ``create_all()`` 只建缺失的表、不补已有表的列。旧开发库若建于某次迁移之前，
    会在运行期报 500（如 practice_answer 缺 rubric_result）。这里在建表后检查
    关键结构；缺失时明确提示先备份再迁移，不带残缺结构启动。
    """
    settings = settings or get_settings()
    if settings.environment == "dev" and settings.database_url.startswith("sqlite"):
        create_all()
        # 内存库（测试/临时）每次全新建表，不存在旧库缺列问题，跳过检查。
        url = settings.database_url
        if url not in {"sqlite://", "sqlite:///:memory:"}:
            missing = missing_schema_items(get_engine())
            if missing:
                raise RuntimeError(
                    "本地开发库结构落后于代码，缺少：" + "、".join(missing)
                    + "。请先备份 ai_assistant.db，再执行 `alembic upgrade head`"
                    "（Windows 需先设 PYTHONUTF8=1；数据可丢弃时可直接"
                    " `python -m scripts.seed_demo --reset`）。详见 README 故障排查章节。"
                )
        logger.info("dev sqlite tables ready", database_url=url)
        return True
    return False


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # 放在 lifespan 而不是 import 期：测试导入 api.main 不会污染本地数据库。
    prepare_database()
    start_teaching_warmup()
    yield


def start_teaching_warmup(settings: Settings | None = None) -> bool:
    """按配置开关在服务启动时后台预热助教模型；默认关闭。

    预热只是把「第一次提问才加载模型」挪到启动时（非阻塞后台线程、失败不影响启动），
    让用户登录后即可直接提问。默认关闭是因为测试、部署与只看接口的本地启动不该
    无条件占内存；需要时在 .env 里设 TEACHING_WARMUP_ON_STARTUP=true。
    助教模块未交付（路由自动挂载会跳过）时静默跳过，不让启动失败。
    """
    settings = settings or get_settings()
    if not settings.teaching_warmup_on_startup:
        return False
    try:
        from contexts.teaching_assistant.infrastructure.warmup import start_warm_up
    except ModuleNotFoundError:
        logger.warning("未找到助教预热模块，跳过启动预热")
        return False
    started = start_warm_up(settings)
    if started:
        logger.info("助教模型启动预热已在后台开始，完成后登录即可直接提问")
    return started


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
            # Pydantic 的环境变量优先于 .env：若系统变量里留着已轮换的旧 key，
            # 会静默覆盖 .env 的新 key，表现为 LLM 接口 401/503 却看不出原因。
            # 打印脱敏前缀让人能识别当前进程用的是哪把 key（不输出完整内容）。
            hint = settings.deepseek_api_key[:8]
            logger.info(
                f"LLM_PROVIDER=deepseek 已就绪（model={settings.llm_model}，key={hint}…）"
            )
    elif provider == "fake":
        if settings.environment.strip().lower() == "prod":
            logger.error("生产环境禁止 LLM_PROVIDER=fake：请改为 deepseek 并配置 KEY")
        else:
            logger.warning("LLM_PROVIDER=fake：仅用于自动化测试，生产环境必须改为 deepseek")
    else:
        logger.error(f"不支持的 LLM_PROVIDER={provider!r}：只能是 deepseek 或 fake（测试）")


def has_mbz_purchased_credentials(settings: Settings | None = None) -> bool:
    """是否已配置真实已购凭据（token 或账号密码）。"""
    settings = settings or get_settings()
    return bool(
        (settings.mbz_token or "").strip()
        or (
            (settings.mbz_member_mobile or "").strip()
            and (settings.mbz_member_password or "").strip()
        )
    )


def install_course_catalog(app: FastAPI, settings: Settings) -> bool:
    """组长侧装配：按凭据情况注入正确的课程目录，不修改组员代码。

    - 有凭据：注入 ``PurchasedMbzCourseCatalog``，走真实登录 + 课程级响应 +
      课程详情，修复组员客户端"把课程当视频"的旧假设；一次登录缓存 token。
    - 无凭据：注入 ``PublicMbzCourseCatalog``，免登录拿真实课件内容。
    - 开关关闭：保持组员原客户端（测试默认关闭，避免触网）。
    """
    if not settings.mbz_public_catalog_enabled:
        return False

    if has_mbz_purchased_credentials(settings):
        from composition.purchased_catalog import PurchasedMbzCourseCatalog

        catalog = PurchasedMbzCourseCatalog(settings)
        mode = "purchased"
    else:
        from composition.course_catalog import PublicMbzCourseCatalog

        catalog = PublicMbzCourseCatalog(
            settings, cache_ttl=settings.mbz_public_catalog_cache_minutes * 60
        )
        mode = "public"

    app.dependency_overrides[get_course_client] = lambda: catalog
    logger.info(
        "MBZ course catalog injected",
        mode=mode,
        base_url=settings.course_api_base_url or settings.mbz_base_url,
    )
    return True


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
    install_course_catalog(app, settings)

    app.include_router(health_router)
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/v1")
    include_domain_routers(app)

    return app


app = create_app()
