import pytest

from contexts.sales_assistant.domain.models import CourseTree, Direction, Job
from contexts.sales_assistant.infrastructure import catalog

REAL_CATALOG_DIR = catalog.DATA_DIR


@pytest.fixture
def real_course_catalog(monkeypatch):
    """Use the production snapshot for tests that verify real MBZ IDs."""
    monkeypatch.setattr(catalog, "DATA_DIR", REAL_CATALOG_DIR)
    catalog.local_tree.cache_clear()
    yield
    catalog.local_tree.cache_clear()


@pytest.fixture
def synthetic_course_tree(monkeypatch):
    """Keep the sales demo scenarios independent of the MBZ snapshot refresh."""
    tree = CourseTree(directions=(
        Direction(id="ai", name="人工智能"),
        Direction(id="frontend", name="前端开发", jobs=(
            Job(id="fe_web", name="Web 前端工程师", courseIds=("c_frontend",)),
        )),
        Direction(id="backend", name="后端开发", jobs=(
            Job(id="be_java", name="Java 开发工程师", courseIds=("c_java",)),
            Job(id="be_python", name="Python 后端工程师", courseIds=("c_python",)),
        )),
        Direction(id="database", name="数据库开发"),
    ))
    with monkeypatch.context() as patch:
        patch.setattr(catalog, "local_tree", lambda: tree)
        yield tree
