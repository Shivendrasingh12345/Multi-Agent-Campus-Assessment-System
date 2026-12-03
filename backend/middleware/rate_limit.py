"""
Sliding-window login rate limiter keyed by client IP and email.
"""

import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException, status

from ..core.config import get_settings


class LoginRateLimiter:
    def __init__(self) -> None:
        self._attempts: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        settings = get_settings()
        now = time.monotonic()
        window = settings.login_rate_limit_window_seconds
        q = self._attempts[key]
        while q and (now - q[0]) > window:
            q.popleft()
        if len(q) >= settings.login_rate_limit_max_attempts:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Please try again later.",
            )

    def record_failure(self, key: str) -> None:
        self._attempts[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        self._attempts.pop(key, None)

    def clear_all(self) -> None:
        self._attempts.clear()


login_rate_limiter = LoginRateLimiter()
