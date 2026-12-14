"""身份依赖 re-export 一致性：防止 wrapper 导致 dependency_overrides 静默失效。"""

from contexts.self_practice.interface.dependencies import _bearer_token as practice_bearer
from contexts.self_practice.interface.dependencies import get_identity as practice_identity
from contexts.self_practice.interface.dependencies import resolve_student_id as practice_resolve
from shared.infrastructure.auth.dependencies import _bearer_token as shared_bearer
from shared.infrastructure.auth.dependencies import get_identity as shared_identity
from shared.infrastructure.auth.dependencies import resolve_student_id as shared_resolve


def test_identity_helpers_are_reexported_not_wrapped():
    """练习侧必须 re-export shared 的同一函数对象。

    若包装一层，``client.app.dependency_overrides[get_identity]`` 的 key 会变成新函数，
    验收/练习测试的登录替身会在不报错的情况下静默失效。
    """
    assert practice_identity is shared_identity
    assert practice_resolve is shared_resolve
    assert practice_bearer is shared_bearer
