"""Small single-process limiter for the local MVP.

For a multi-worker/production deployment, replace this with a shared Redis limiter.
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request, status


class InMemoryRateLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, *, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            events = self._events[key]
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many attempts. Please try again later.",
                    headers={"Retry-After": str(window_seconds)},
                )
            events.append(now)
            if len(self._events) > 10_000:
                stale = [entry for entry, values in self._events.items() if not values or values[-1] <= cutoff]
                for entry in stale[:2_000]:
                    self._events.pop(entry, None)


rate_limiter = InMemoryRateLimiter()


def client_ip(request: Request) -> str:
    # Do not trust X-Forwarded-For unless a trusted proxy is explicitly configured.
    return request.client.host if request.client else "unknown"
