import pytest

from shared.infrastructure.auth.dependencies import get_identity
from shared.infrastructure.auth.mbz_identity import MbzIdentity


@pytest.fixture
def login_as(app):
    """Bind an offline test to its existing student without overriding ownership checks."""

    def set_identity(student_id: str) -> None:
        app.dependency_overrides[get_identity] = lambda: MbzIdentity(studentId=student_id)

    return set_identity
