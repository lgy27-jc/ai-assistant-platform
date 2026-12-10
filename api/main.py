"""FastAPI 应用入口。"""

from fastapi import FastAPI

from api.routes import health

app = FastAPI(title="AI Assistant Platform")
app.include_router(health.router)
