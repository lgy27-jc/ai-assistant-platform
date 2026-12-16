"""开发启动脚本：python run.py

使用 ai-assistant-platform 的 conda 环境 assistant 运行即可：
  D:/anaconda3/envs/assistant/python.exe run.py
"""

from __future__ import annotations

import sys

# 只读引用原项目模型，避免在其目录下生成新的 __pycache__
sys.dont_write_bytecode = True

import uvicorn  # noqa: E402
from app.config import get_settings  # noqa: E402

if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        log_level="info",
    )
