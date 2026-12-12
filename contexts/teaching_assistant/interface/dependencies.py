"""接口层装配：把端口实现注入应用服务。

测试覆盖点（见 `tests/teaching_assistant/interface/test_routes.py`）：
- `retriever_dep`：换成内存检索，避免测试依赖 Milvus；
- `llm_dep`：由 `tests/conftest.py` 统一换成 FakeLLM；
- `db_dep`：由 conftest 换成内存 SQLite。
"""

from typing import Annotated

from fastapi import Depends

from shared.infrastructure.dependencies import LLM, AppSettings, DbSession

from ..application.qa_service import TeachingQaService
from ..domain.ports import ChunkRetrieverPort, ConversationRepositoryPort
from ..infrastructure.catalog import collection_bases
from ..infrastructure.conversation_repository import SqlConversationRepository
from ..infrastructure.retriever import VectorChunkRetriever


def retriever_dep(settings: AppSettings) -> ChunkRetrieverPort:
    return VectorChunkRetriever(
        collections=collection_bases(settings), settings=settings
    )


def repository_dep(db: DbSession) -> ConversationRepositoryPort:
    return SqlConversationRepository(db)


def service_dep(
    retriever: Annotated[ChunkRetrieverPort, Depends(retriever_dep)],
    repository: Annotated[ConversationRepositoryPort, Depends(repository_dep)],
    llm: LLM,
    settings: AppSettings,
) -> TeachingQaService:
    return TeachingQaService(
        retriever=retriever,
        repository=repository,
        llm=llm,
        relative_score_floor=settings.teaching_relative_score_floor,
        top_k=settings.retrieval_top_k,
        score_threshold=settings.teaching_score_threshold,
    )


ServiceDep = Annotated[TeachingQaService, Depends(service_dep)]
