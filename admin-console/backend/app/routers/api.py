"""后台业务接口：元数据、概览、下拉选项、通用 CRUD。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import crud
from app.database import get_db
from app.errors import bad_request, ok
from app.resources import all_meta
from app.security import require_admin

router = APIRouter(dependencies=[Depends(require_admin)])


class RegradeRequest(BaseModel):
    score: float = Field(..., description="补评分（0 ~ 该题满分）")
    reviewer: str = Field(..., min_length=1, max_length=64, description="补评人")
    reason: str = Field(..., min_length=1, max_length=2000, description="补评原因")
    operationId: str | None = Field(default=None, max_length=64, description="幂等键，可选")


def _parse_pagination(page: int, page_size: int) -> tuple[int, int]:
    if page < 1:
        raise bad_request("page 必须从 1 开始")
    if page_size < 1 or page_size > crud.PAGE_SIZE_MAX:
        raise bad_request(f"pageSize 必须在 1-{crud.PAGE_SIZE_MAX} 之间")
    return page, page_size


@router.get("/meta")
def meta() -> dict:
    return ok(all_meta())


@router.get("/overview")
def overview(session: Session = Depends(get_db)) -> dict:
    return ok(crud.overview(session))


@router.get("/lookup/{resource_key}")
def lookup(
    resource_key: str,
    keyword: str = Query(default="", max_length=128),
    limit: int = Query(default=200, ge=1, le=500),
    session: Session = Depends(get_db),
) -> dict:
    resource = crud.get_resource(resource_key)
    return ok(
        {
            "items": crud.lookup_rows(
                session, resource, keyword=keyword.strip(), limit=limit
            )
        }
    )


@router.get("/data/{resource_key}")
def list_items(
    resource_key: str,
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=crud.PAGE_SIZE_DEFAULT, alias="pageSize"),
    grouped: bool = Query(default=False),
    session: Session = Depends(get_db),
) -> dict:
    resource = crud.get_resource(resource_key)
    page, page_size = _parse_pagination(page, page_size)
    params = {
        key: value
        for key, value in request.query_params.items()
        if key not in {"page", "pageSize", "grouped"}
    }
    if grouped and resource.group_by:
        return ok(
            crud.list_grouped_rows(session, resource, params, page=page, page_size=page_size)
        )
    return ok(crud.list_rows(session, resource, params, page=page, page_size=page_size))


@router.get("/data/{resource_key}/{pk_value}")
def get_item(
    resource_key: str,
    pk_value: str,
    session: Session = Depends(get_db),
) -> dict:
    resource = crud.get_resource(resource_key)
    return ok(crud.get_row(session, resource, pk_value))


@router.post("/data/{resource_key}")
def create_item(
    resource_key: str,
    payload: dict[str, Any] = Body(default_factory=dict),
    session: Session = Depends(get_db),
) -> dict:
    resource = crud.get_resource(resource_key)
    return ok(crud.create_row(session, resource, payload))


@router.post("/data/practice_answers/{answer_id}/regrade")
def regrade_answer(
    answer_id: str,
    payload: RegradeRequest,
    session: Session = Depends(get_db),
) -> dict:
    return ok(
        crud.regrade_answer(
            session,
            answer_id,
            score=payload.score,
            reviewer=payload.reviewer,
            reason=payload.reason,
            operation_id=payload.operationId,
        )
    )


@router.put("/data/{resource_key}/{pk_value}")
def update_item(
    resource_key: str,
    pk_value: str,
    payload: dict[str, Any] = Body(default_factory=dict),
    session: Session = Depends(get_db),
) -> dict:
    resource = crud.get_resource(resource_key)
    return ok(crud.update_row(session, resource, pk_value, payload))


@router.delete("/data/{resource_key}/{pk_value}")
def delete_item(
    resource_key: str,
    pk_value: str,
    session: Session = Depends(get_db),
) -> dict:
    resource = crud.get_resource(resource_key)
    return ok(crud.delete_row(session, resource, pk_value))
