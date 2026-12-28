import logging
import time
from enum import Enum

logger = logging.getLogger(__name__)

FAILURE_THRESHOLD = 5
RECOVERY_TIMEOUT_SECONDS = 60


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """
    Protects against cascading Claude API failures.

    States:
      CLOSED   — normal operation
      OPEN     — tripped after FAILURE_THRESHOLD consecutive failures; requests blocked
      HALF_OPEN — one test request allowed after RECOVERY_TIMEOUT_SECONDS
    """

    def __init__(self):
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time: float = 0.0

    @property
    def is_open(self) -> bool:
        if self._state == CircuitState.OPEN:
            if time.monotonic() - self._last_failure_time >= RECOVERY_TIMEOUT_SECONDS:
                self._state = CircuitState.HALF_OPEN
                return False
            return True
        return False

    def record_success(self) -> None:
        self._state = CircuitState.CLOSED
        self._failure_count = 0

    def record_failure(self) -> None:
        self._failure_count += 1
        self._last_failure_time = time.monotonic()
        if self._failure_count >= FAILURE_THRESHOLD:
            self._state = CircuitState.OPEN
            logger.warning(
                "Circuit breaker OPENED after %d consecutive failures",
                self._failure_count,
            )

    @property
    def state(self) -> CircuitState:
        # Trigger HALF_OPEN promotion if the recovery timeout has elapsed
        _ = self.is_open
        return self._state
