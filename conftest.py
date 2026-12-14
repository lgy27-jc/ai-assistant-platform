"""仓库根测试夹具：对所有测试目录生效（包括 contexts/**/tests）。

组长维护，只处理跨目录共享的测试隔离，不修改组员业务代码。
"""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def legacy_sales_catalog_and_quota(monkeypatch):
    """旧版售前测试用演示岗位名，生产 course_tree.json 已是真实数据。

    仅把测试侧的 local_tree 数据目录指向测试夹具；生产文件与组员代码都不变。
    同时固定每日限额为需求值，避免 .env 的 debug 值影响断言。
    """
    catalog = pytest.importorskip("contexts.sales_assistant.infrastructure.catalog")
    monkeypatch.setitem(
        catalog.local_tree.__wrapped__.__globals__,
        "DATA_DIR",
        Path(__file__).parent / "tests" / "fixtures",
    )
    catalog.local_tree.cache_clear()
    monkeypatch.setenv("PRACTICE_DAILY_LIMIT", "2")
    monkeypatch.setenv("CHAPTER_EXAM_DAILY_LIMIT", "1")
    yield
    catalog.local_tree.cache_clear()
