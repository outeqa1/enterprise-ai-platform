"""Authenticated, process-local request limiting for the local API."""

from collections import defaultdict, deque
from threading import Lock
from time import monotonic
from typing import Annotated

from fastapi import Depends, HTTPException

from app.agents.auth import authenticate
from app.config import get_settings


class RequestLimiter:
    def __init__(self) -> None:
        self._requests: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, owner: str, limit: int, now: float | None = None) -> None:
        current = monotonic() if now is None else now
        with self._lock:
            queue = self._requests[owner]
            while queue and queue[0] <= current - 60:
                queue.popleft()
            if len(queue) >= limit:
                retry = max(1, int(60 - (current - queue[0])) + 1)
                raise HTTPException(status_code=429, detail="Rate limit exceeded", headers={"Retry-After": str(retry)})
            queue.append(current)


limiter = RequestLimiter()


def require_access(owner: Annotated[str, Depends(authenticate)]) -> str:
    limiter.check(owner, get_settings().request_limit_per_minute)
    return owner
