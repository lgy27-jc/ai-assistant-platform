"""初始化售前 SQLite 表和单组销售名单。

从仓库根目录运行 python -m contexts.sales_assistant.infrastructure.init_demo。
不带参数只建表。指定 --rep 员工ID 姓名（可重复）只追加指定销售。
"""

import argparse
import sys
from collections.abc import Sequence

from sqlalchemy import Engine, func, inspect, select

from contexts.sales_assistant.infrastructure.demo_tables import DEMO_REP_IDS, DemoBase, SalesRep
from shared.infrastructure.db.session import create_all, get_engine, session_scope


def create_demo_tables(engine: Engine) -> None:
    """在 SQLite 建立售前表，保留旧版留资明细并允许重复启动。"""
    with engine.begin() as connection:
        # 串行执行表存在检查和建表，避免多个本地进程同时初始化。
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        DemoBase.metadata.create_all(connection)
        columns = inspect(connection).get_columns("sales_demo_lead_touch")
        if not any(column["name"] == "remark" for column in columns):
            connection.exec_driver_sql("ALTER TABLE sales_demo_lead_touch ADD COLUMN remark TEXT")


def main(argv: Sequence[str] = ()) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rep", nargs=2, action="append", metavar=("ID", "姓名"))
    args = parser.parse_args(argv)
    roster = {}
    for rep_id, name in args.rep or ():
        rep_id, name = rep_id.strip(), name.strip()
        if not rep_id or not name or len(rep_id) > 64 or len(name) > 64:
            parser.error("员工 ID 和姓名须为 1 至 64 个字符")
        if rep_id in DEMO_REP_IDS or rep_id in roster:
            parser.error("员工 ID 不可重复或使用系统保留值")
        roster[rep_id] = name

    engine = get_engine()
    if engine.dialect.name != "sqlite":
        raise SystemExit("售前名单初始化仅允许 SQLite")
    if not roster:
        create_all(engine)
    create_demo_tables(engine)
    with session_scope() as db:
        position = db.scalar(select(func.max(SalesRep.position))) or 0
        for rep_id, name in roster.items():
            if db.get(SalesRep, rep_id) is None:
                position += 1
                db.add(SalesRep(rep_id=rep_id, name=name, position=position))
    print("售前 SQLite 表和销售名单已就绪")


if __name__ == "__main__":
    main(sys.argv[1:])
