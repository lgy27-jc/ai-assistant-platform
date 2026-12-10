"""FastAPI 应用入口。"""

from fastapi import FastAPI
from api.routes.health import router as health_router

app = FastAPI(title="AI Assistant Platform")
app.include_router(health_router)
