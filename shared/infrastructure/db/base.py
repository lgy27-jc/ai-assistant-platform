"""SQLAlchemy 声明基类、时间工具与跨方言文本类型。

时间函数统一从 `shared.common.util.date_util` 导出，避免两处实现漂移。
`LongText` 在 MySQL 上使用 LONGTEXT，避免课件 Markdown 超过 TEXT 的 64KB 上限。
"""

from sqlalchemy import Text
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import DeclarativeBase

from shared.common.util.date_util import china_today_start_utc, utcnow

__all__ = ["Base", "utcnow", "china_today_start_utc", "LongText"]


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""


# 复用同一个类型实例即可；SQLite 下退化为普通 TEXT。
LongText = Text().with_variant(LONGTEXT(), "mysql")
