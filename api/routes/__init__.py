"""路由聚合入口（组长维护）。

组员新交付领域时**不需要改这个文件**：只要在自己的
`contexts/<name>/interface/routes.py` 里定义名为 `router` 的 APIRouter，
这里会自动发现并挂载。前缀与标签由 `DOMAIN_ROUTERS` 统一声明。

两条硬规则（违反会直接报错，避免联调时才发现路径不对）：
1. 领域路由**不要自带 `/api` 前缀**，前缀由这里统一加；
2. `routes.py` 里不要在模块顶层做重活（下载模型、连外部系统），否则启动变慢/失败。
"""

import importlib
from dataclasses import dataclass

from fastapi import FastAPI

from shared.infrastructure.config import get_settings
from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class DomainRouter:
    module: str
    prefix: str
    tags: tuple[str, ...]


DOMAIN_ROUTERS: tuple[DomainRouter, ...] = (
    DomainRouter("contexts.sales_assistant.interface.routes", "/api/v1/sales", ("售前咨询",)),
    DomainRouter(
        "contexts.teaching_assistant.interface.routes", "/api/v1/teaching", ("智能助教",)
    ),
    DomainRouter(
        "contexts.learning_analytics.interface.routes", "/api/v1/analytics", ("学情分析",)
    ),
    DomainRouter("contexts.self_practice.interface.routes", "/api/v1/practice", ("自主练习",)),
    DomainRouter("contexts.admin_console.interface.routes", "/api/v1/admin", ("后台管理",)),
)


def _is_missing_domain_module(spec: DomainRouter, exc: ModuleNotFoundError) -> bool:
    """只有「路由模块或其父包不存在」才算未交付；领域内部缺依赖必须暴露。"""
    name = exc.name or ""
    return name == spec.module or spec.module.startswith(name + ".")


def include_domain_routers(app: FastAPI) -> list[str]:
    """自动挂载已交付的领域路由，返回成功挂载的模块名列表。"""
    if not get_settings().domain_auto_mount:
        logger.info("domain auto mount disabled by settings")
        return []

    mounted: list[str] = []
    for spec in DOMAIN_ROUTERS:
        try:
            module = importlib.import_module(spec.module)
        except ModuleNotFoundError as exc:
            if _is_missing_domain_module(spec, exc):
                logger.debug("domain router not delivered yet", module=spec.module)
                continue
            logger.error(
                "domain router import failed",
                module=spec.module,
                missing=exc.name,
            )
            raise

        router = getattr(module, "router", None)
        if router is None:
            raise RuntimeError(f"{spec.module} 必须定义名为 router 的 APIRouter")

        router_prefix = getattr(router, "prefix", "") or ""
        if router_prefix.rstrip("/").startswith("/api"):
            raise RuntimeError(
                f"{spec.module} 的 APIRouter 不要自带 /api 前缀："
                f"统一前缀由 api/routes 提供（当前 prefix={router_prefix!r}）"
            )

        app.include_router(router, prefix=spec.prefix, tags=list(spec.tags))
        mounted.append(spec.module)
        logger.info("domain router mounted", module=spec.module, prefix=spec.prefix)

    return mounted
