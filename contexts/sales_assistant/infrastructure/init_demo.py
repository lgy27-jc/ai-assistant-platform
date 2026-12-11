"""SQLite 演示专用，正式迁移由组长确认。

从仓库根目录运行 python -m contexts.sales_assistant.infrastructure.init_demo。
"""

from sqlalchemy import Engine

from contexts.sales_assistant.infrastructure.demo_tables import DemoBase, SalesRep
from shared.infrastructure.db.session import create_all, get_engine, session_scope


def create_demo_tables(engine: Engine) -> None:
    """在开发 SQLite 库建立演示表，允许重复启动。"""
    with engine.begin() as connection:
        # 串行执行表存在检查和建表，避免多个本地进程同时初始化。
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        DemoBase.metadata.create_all(connection)


def main() -> None:
    engine = get_engine()
    if engine.dialect.name != "sqlite":
        raise SystemExit("售前演示初始化仅允许 SQLite")
    create_all(engine)
    create_demo_tables(engine)
    with session_scope() as db:
        for position, label in enumerate(("A", "B"), 1):
            rep_id = f"sales_demo_{label.lower()}"
            if db.get(SalesRep, rep_id) is None:
                db.add(SalesRep(rep_id=rep_id, name=f"演示销售 {label}", position=position))
    print("售前 SQLite 演示表和销售名单已就绪")


if __name__ == "__main__":
    main()
