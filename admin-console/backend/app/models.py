"""引用原项目的 SQLAlchemy 模型（只读引用，不修改原项目）。

把 ai-assistant-platform 加入 sys.path 后直接导入其模型，保证表名、
列名与原项目一致；后台只读取 Base.metadata 做表结构元数据，运行时
会根据实际数据库列做裁剪（见 app/database.py）。
"""

from __future__ import annotations

import sys
from pathlib import Path

from app.config import get_settings

settings = get_settings()
_project_root = Path(settings.project_root).expanduser()
if _project_root.exists():
    # 放在最前面，确保导入的是原项目的 shared 包
    sys.path.insert(0, str(_project_root))

try:
    from shared.infrastructure.db.base import Base
    from shared.infrastructure.db.models.business import (  # noqa: F401
        ConversationMessage,
        Lead,
        PracticeAnswer,
        PracticeQuestion,
        PracticeSession,
    )
    from shared.infrastructure.db.models.practice_review import PracticeReview  # noqa: F401
    from shared.infrastructure.db.models.sync_cache import (  # noqa: F401
        Chapter,
        Course,
        Student,
        StudentCourse,
        StudentVideoProgress,
        Video,
        VideoAnnotation,
    )
except ImportError as exc:  # pragma: no cover - 环境配置错误时给出明确提示
    raise RuntimeError(
        "无法导入 ai-assistant-platform 的模型。"
        f"请检查 ADMIN_PROJECT_ROOT（当前为 {settings.project_root}）是否正确。"
    ) from exc


TABLES = Base.metadata.tables
