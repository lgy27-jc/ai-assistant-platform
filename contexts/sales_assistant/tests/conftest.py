import pytest

from contexts.sales_assistant.domain.models import CourseTree, Direction, Job
from contexts.sales_assistant.infrastructure import catalog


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
    monkeypatch.setattr(catalog, "local_tree", lambda: tree)
    return tree
