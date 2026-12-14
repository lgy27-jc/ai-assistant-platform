"""售前领域组合根。公开路由保持使用仓库已有依赖。"""

import os
from typing import Annotated

from fastapi import Depends

from contexts.sales_assistant.application.service import SalesService
from contexts.sales_assistant.infrastructure.catalog import CourseCatalog
from contexts.sales_assistant.infrastructure.faq import DenseFaq, MarkdownFaq
from contexts.sales_assistant.infrastructure.repositories import SalesRepository
from shared.common.exception import NotFoundError
from shared.infrastructure.config import Settings
from shared.infrastructure.dependencies import AppSettings, DbSession, LazyLLMDep, Memory


def sales_demo_enabled(settings: Settings) -> bool:
    return settings.environment == "dev" and settings.database_url.startswith(
        ("sqlite:", "sqlite+")
    )


def require_sales_demo(settings: AppSettings) -> None:
    if not sales_demo_enabled(settings):
        raise NotFoundError("当前环境未启用售前咨询演示")


def service_dep(
    db: DbSession, settings: AppSettings, llm: LazyLLMDep, memory: Memory
) -> SalesService:
    # 本地演示可显式启用仓库 Markdown。默认使用共享 Milvus/BGE-M3 稠密索引。
    faq = (
        MarkdownFaq()
        if settings.is_dev and os.getenv("SALES_FAQ_MODE") == "markdown"
        else DenseFaq(settings)
    )
    # 已提交的回执与会话归属检查不依赖模型服务。
    return SalesService(SalesRepository(db), CourseCatalog(db, settings, memory), faq, llm.get)


SalesChat = Annotated[SalesService, Depends(service_dep)]
