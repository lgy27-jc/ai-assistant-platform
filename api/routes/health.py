"""健康检查路由。"""

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health():
    return {"code": 0, "message": "ok", "data": {"status": "healthy"}, "traceId": ""}
