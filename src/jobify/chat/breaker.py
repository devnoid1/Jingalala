"""A circuit breaker for the AI provider chain.

Why: when the first provider is down or rate-limited, every run used to try it first and wait out its timeout (up to
CHAT_TIMEOUT_S) before moving to the next one. With a burst of users that turns one bad provider into minutes of
dead time per run and fills every worker slot. After LLM_BREAKER_FAILURES failures in a row a provider is skipped for
LLM_BREAKER_COOLDOWN_S; the first call after the cooldown is the probe, and one failure re-opens it at once.

State is per process (each Celery worker process learns on its own; no extra service, no Redis traffic).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from src.config import settings


@dataclass
class _State:
    fails: int = 0
    open_until: float = 0.0


class CircuitBreaker:
    def __init__(self, failures: int | None = None, cooldown_s: float | None = None, clock: Callable[[], float] = time.monotonic):
        self._failures, self._cooldown, self._clock = failures, cooldown_s, clock
        self._state: dict[str, _State] = {}

    @property
    def threshold(self) -> int:
        return max(1, self._failures if self._failures is not None else settings.llm_breaker_failures)

    @property
    def cooldown(self) -> float:
        return self._cooldown if self._cooldown is not None else settings.llm_breaker_cooldown_s

    def allow(self, key: str) -> bool:
        return self._clock() >= self._state.get(key, _State()).open_until

    def success(self, key: str) -> None:
        self._state.pop(key, None)

    def failure(self, key: str) -> None:
        st = self._state.setdefault(key, _State())
        st.fails += 1
        if st.fails >= self.threshold:
            st.open_until = self._clock() + self.cooldown

    def reset(self) -> None:
        self._state.clear()


breaker = CircuitBreaker()
