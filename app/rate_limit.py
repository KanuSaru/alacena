"""In-memory rate limits (sliding window).

Protects the login against brute force and recipe generation against
abuse of the LLM quota. The app runs a single process (WEB_CONCURRENCY=1),
so no shared store such as Redis is needed.
"""

import threading
import time
from collections import defaultdict, deque


class RateLimitExceeded(Exception):
    def __init__(self, retry_after: int):
        super().__init__(f"Rate limit reached, retry in {retry_after} s")
        self.retry_after = retry_after


class RateLimiter:
    def __init__(self, max_calls: int, period_seconds: float) -> None:
        self.max_calls = max_calls
        self.period = period_seconds
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str) -> None:
        """Records a request; raises RateLimitExceeded when over the limit."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= self.period:
                hits.popleft()
            if len(hits) >= self.max_calls:
                raise RateLimitExceeded(int(self.period - (now - hits[0])) + 1)
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


login_limiter = RateLimiter(max_calls=10, period_seconds=60)          # per IP and per user
register_limiter = RateLimiter(max_calls=5, period_seconds=600)       # per IP
generate_limiter = RateLimiter(max_calls=5, period_seconds=60)        # per user
generate_daily_limiter = RateLimiter(max_calls=50, period_seconds=86_400)  # per user

ALL_LIMITERS = (login_limiter, register_limiter, generate_limiter, generate_daily_limiter)


def reset_all() -> None:
    for limiter in ALL_LIMITERS:
        limiter.reset()


def client_ip(request) -> str:
    """The client's IP for the per-IP limits.

    The leftmost X-Forwarded-For entries are whatever the client sent, so
    they can't be trusted. Each trusted proxy appends the address it saw, so
    the entry TRUSTED_PROXY_HOPS places from the right is the real client.
    Falls back to the connection's address when the header is missing or
    shorter than expected.
    """
    from app.config import settings

    hops = settings.trusted_proxy_hops
    if hops > 0:
        header = ",".join(request.headers.getlist("x-forwarded-for"))
        entries = [entry.strip() for entry in header.split(",") if entry.strip()]
        if len(entries) >= hops:
            return entries[-hops]
    return request.client.host if request.client else "unknown"


def enforce(limiter: RateLimiter, key: str, message: str) -> None:
    """For the endpoints: turns the limit into an HTTP 429."""
    from fastapi import HTTPException

    try:
        limiter.hit(key)
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429, detail=message, headers={"Retry-After": str(exc.retry_after)}
        )
