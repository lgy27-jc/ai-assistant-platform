"""FastAPI 依赖装配（组合根）。

出题/批改的具体实现由 composition 注入，self_practice 只依赖端口。
批改端点不再依赖出题端口，避免一个生产者缺失拖垮另一个用例。
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends

from composition.dependencies import grading_adapter_dep, question_adapter_dep
from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.domain.course import CourseCatalogPort
from contexts.self_practice.infrastructure.mbz_course_client import (
    MbzCourseClient,
    build_course_client_from_env,
)
from contexts.self_practice.infrastructure.repository import PracticeRepository
from contracts.practice import GradingPort, QuestionGenerationPort

# 身份依赖从 shared re-export（同一函数对象）：dependency_overrides[get_identity]
# 的 key 必须与各领域实际 Depends 的对象一致，包装一层会让测试覆写静默失效。
from shared.infrastructure.auth.dependencies import (  # noqa: F401
    _bearer_token,
    get_identity,
    resolve_student_id,
)
from shared.infrastructure.dependencies import AppSettings, DbSession


@lru_cache(maxsize=1)
def get_course_client() -> CourseCatalogPort | None:
    """外部已购课程客户端（进程内单例，复用登录 token）。

    未配置 `MBZ_MEMBER_MOBILE` / `MBZ_MEMBER_PASSWORD` / `MBZ_TOKEN` 时返回 None，
    接口会返回 502 并提示配置，而不是静默返回空列表。
    """
    client: MbzCourseClient | None = build_course_client_from_env()
    return client


def get_read_service(
    db: DbSession,
    settings: AppSettings,
    course_port: CourseCatalogPort | None = Depends(get_course_client),
) -> PracticeService:
    """只读用例（课程/视频/历史/详情）：不依赖出题 LLM，外部异常时仍可用。"""
    return PracticeService(
        repository=PracticeRepository(db),
        settings=settings,
        course_port=course_port,
    )


def get_practice_service(
    db: DbSession,
    settings: AppSettings,
    question_gen: QuestionGenerationPort = Depends(question_adapter_dep),
    course_port: CourseCatalogPort | None = Depends(get_course_client),
) -> PracticeService:
    """出题用例（发起练习/章节考试）：需要出题端口。"""
    return PracticeService(
        repository=PracticeRepository(db),
        question_gen=question_gen,
        settings=settings,
        course_port=course_port,
    )


def get_grading_service(
    db: DbSession,
    settings: AppSettings,
    grading: GradingPort = Depends(grading_adapter_dep),
) -> PracticeService:
    """提交判分用例：只注入批改端口，不依赖出题适配器。"""
    return PracticeService(
        repository=PracticeRepository(db),
        settings=settings,
        grading=grading,
    )
