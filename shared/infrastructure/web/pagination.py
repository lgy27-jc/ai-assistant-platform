"""统一分页：`page`（1 基）/ `pageSize`（默认 20，上限 100）。

列表接口一律返回 `data = {items, total, page, pageSize}`，前端只需要一套表格/分页组件。
"""

from collections.abc import Sequence
from typing import Any, Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

T = TypeVar("T")

MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20


class PageQuery(BaseModel):
    """分页参数（作为 FastAPI 依赖使用，见 `page_params`）。"""

    page: int = Field(default=1, ge=1, description="页码，从 1 开始")
    pageSize: int = Field(
        default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE, description="每页条数，最大 100"
    )

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.pageSize

    @property
    def limit(self) -> int:
        return self.pageSize


class PageResult(BaseModel, Generic[T]):
    """分页响应体。"""

    items: list[T]
    total: int
    page: int
    pageSize: int


def page_params(
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    pageSize: int = Query(
        DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE, description="每页条数，最大 100"
    ),
) -> PageQuery:
    """FastAPI 依赖：`params: PageQuery = Depends(page_params)`。"""
    return PageQuery(page=page, pageSize=pageSize)


def paginate_items(items: Sequence[Any], page: int, page_size: int) -> PageResult[Any]:
    """对内存列表分页（适用于小数据或已聚合结果）。"""
    total = len(items)
    start = max((page - 1) * page_size, 0)
    return PageResult(
        items=list(items[start : start + page_size]),
        total=total,
        page=page,
        pageSize=page_size,
    )


def paginate_query(
    session: Session,
    statement: Any,
    *,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> tuple[list[Any], int]:
    """对 SQLAlchemy select 分页，返回 `(rows, total)`。

    仅支持 `select(Model)` 单实体查询；内部用 `session.scalars`，因此
    `select(col1, col2, ...)` 只会返回第一列。聚合/多列分页请在调用方手写
    `offset/limit`，不要依赖本函数。
    """
    total = int(session.scalar(select(func.count()).select_from(statement.subquery())) or 0)
    rows = session.scalars(
        statement.offset(max((page - 1) * page_size, 0)).limit(page_size)
    ).all()
    return list(rows), total
