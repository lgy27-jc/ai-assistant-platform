"""FastAPI 依赖装配（组合根）。

出题/批改的具体实现由 composition 注入，self_practice 只依赖端口。
批改端点不再依赖出题端口，避免一个生产者缺失拖垮另一个用例。
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends, Header

from composition.dependencies import grading_adapter_dep, question_adapter_dep
from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.domain.course import CourseCatalogPort
from contexts.self_practice.infrastructure.mbz_course_client import (
    MbzCourseClient,
    build_course_client_from_env,
)
from contexts.self_practice.infrastructure.repository import PracticeRepository
from contracts.practice import GradingPort, QuestionGenerationPort
from shared.common.exception import ForbiddenError, UnauthorizedError
from shared.infrastructure.auth.mbz_identity import MbzIdentity, verify_token
from shared.infrastructure.dependencies import AppSettings, DbSession


def _bearer_token(authorization: str | None, token_header: str | None) -> str:
    """从 Authorization: Bearer 或 token 请求头取凭证（与 /auth/me 一致）。"""
    value = (token_header or "").strip()
    if not value and authorization:
        parts = authorization.split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            value = parts[1].strip()
        elif len(parts) == 1:
            value = parts[0].strip()
    if not value:
        raise UnauthorizedError("缺少登录凭证")
    return value


def get_identity(
    settings: AppSettings,
    authorization: str | None = Header(default=None),
    token: str | None = Header(default=None, alias="token"),
) -> MbzIdentity:
    """解析请求头里的码帮主 token，反问上游得到可信 studentId。

    失败抛 ``UnauthorizedError``（401/40100）；不使用 JWT payload 当身份。
    """
    credential = _bearer_token(authorization, token)
    return verify_token(credential, settings=settings)


def resolve_student_id(identity: MbzIdentity, claimed: str | None) -> str:
    """以 token 身份为准；客户端同时传了不同的 studentId 时拒绝。"""
    value = (claimed or "").strip()
    if value and value != identity.studentId:
        raise ForbiddenError("身份与登录凭证不一致")
    return identity.studentId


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
