"""后台服务配置。

所有环境变量统一使用 ADMIN_ 前缀，避免与 ai-assistant-platform 自身的
DATABASE_URL 等变量冲突。默认直连原项目的开发 SQLite 库。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent

# admin-console 位于 ai-assistant-platform 仓库内，默认项目根目录就是仓库根
# （即 backend/../.. 的父目录），不再硬编码某台机器的绝对路径。
# 也可通过 ADMIN_PROJECT_ROOT 显式覆盖。
DEFAULT_PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATABASE_URL = f"sqlite:///{(DEFAULT_PROJECT_ROOT / 'ai_assistant.db').as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ADMIN_",
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "码帮智 · 后台管理系统"
    environment: str = "dev"
    host: str = "127.0.0.1"
    port: int = 8100

    database_url: str = DEFAULT_DATABASE_URL
    project_root: str = str(DEFAULT_PROJECT_ROOT)
    db_busy_timeout_ms: int = 30000

    username: str = "admin"
    password: str = "admin123"
    token_secret: str = "please-change-this-to-a-random-secret"
    token_ttl_minutes: int = 720

    cors_origins: str = "*"

    @property
    def cors_origin_list(self) -> list[str]:
        value = (self.cors_origins or "").strip()
        if not value or value == "*":
            return ["*"]
        return [item.strip() for item in value.split(",") if item.strip()]

    @property
    def sqlite_path(self) -> str:
        """从 DATABASE_URL 中提取 SQLite 文件路径，便于健康检查展示。"""
        url = self.database_url
        if not url.startswith("sqlite"):
            return ""
        _, _, raw = url.partition("///")
        return raw


@lru_cache
def get_settings() -> Settings:
    return Settings()
