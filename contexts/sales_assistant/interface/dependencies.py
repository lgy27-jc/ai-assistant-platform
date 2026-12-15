"""售前领域组合根。公开路由保持使用仓库已有依赖。"""

from typing import Annotated

from fastapi import Depends
from pydantic_settings import BaseSettings

from contexts.sales_assistant.application.service import SalesService
from contexts.sales_assistant.infrastructure.catalog import CourseCatalog
from contexts.sales_assistant.infrastructure.faq import DenseFaq, MarkdownFaq
from contexts.sales_assistant.infrastructure.repositories import SalesRepository
from shared.infrastructure.config import Settings
from shared.infrastructure.dependencies import AppSettings, DbSession, LazyLLMDep, Memory


class _FaqSettings(BaseSettings):
    """与共享配置按同一优先级读取环境变量和项目 .env。"""

    model_config = Settings.model_config
    sales_faq_mode: str = ""


def sales_demo_enabled(settings: Settings) -> bool:
    """售前咨询为正式功能，dev/prod 均启用（函数名保留以兼容现有引用）。"""
    return True


def service_dep(
    db: DbSession, settings: AppSettings, llm: LazyLLMDep, memory: Memory
) -> SalesService:
    # 本地首次启动无需预建索引。显式发布的向量库故障时不能改读未发布的文件。
    mode = _FaqSettings().sales_faq_mode.strip().lower()
    use_file = mode == "markdown" or (not mode and settings.is_dev)
    faq = MarkdownFaq() if use_file else DenseFaq(settings)
    # 已提交的回执与会话归属检查不依赖模型服务。
    return SalesService(SalesRepository(db), CourseCatalog(db, settings, memory), faq, llm.get)


SalesChat = Annotated[SalesService, Depends(service_dep)]
