"""显式初始化开发数据库：`python -m api.init_db [--reset]`。

通常由 `api.main` 的 lifespan 在 dev + SQLite 时自动完成；
本命令用于测试重置、或组员想明确确认表结构已就绪时手动执行。
生产环境请改用 Alembic 迁移。
"""

import argparse
import sys

from shared.infrastructure.config import get_settings
from shared.infrastructure.db.session import create_all, drop_all


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="初始化开发数据库")
    parser.add_argument("--reset", action="store_true", help="先删表再建表（仅开发环境）")
    args = parser.parse_args(argv if argv is not None else [])

    settings = get_settings()
    if args.reset:
        drop_all()
        print("[init_db] 已删除全部表")
    create_all()
    print(f"[init_db] 表已就绪：{settings.database_url}")


if __name__ == "__main__":
    main(sys.argv[1:])
