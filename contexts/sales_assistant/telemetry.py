"""按业务调用的最终结果记录外部依赖状态。"""

from dataclasses import dataclass
from threading import Lock

from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)


@dataclass
class Streak:
    failures: int = 0
    successes: int = 0
    unhealthy: bool = False


class ServiceOutcomes:
    def __init__(self):
        self._services: dict[str, Streak] = {}
        self._lock = Lock()

    def record(self, dependency: str, success: bool) -> None:
        with self._lock:
            state = self._services.setdefault(dependency, Streak())
            if success:
                state.failures = 0
                state.successes += 1
                if state.unhealthy and state.successes == 3:
                    state.unhealthy = False
                    logger.info("sales dependency recovered", dependency=dependency)
                return
            state.successes = 0
            state.failures += 1
            logger.warning(
                "sales dependency failed",
                dependency=dependency,
                consecutive_failures=state.failures,
            )
            if not state.unhealthy and state.failures == 3:
                state.unhealthy = True
                logger.error("sales dependency unhealthy", dependency=dependency)


outcomes = ServiceOutcomes()
