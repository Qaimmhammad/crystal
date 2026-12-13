from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request


class RateLimiter:
    def __init__(self, window: int = 60) -> None:
        self.window = window
        self.buckets: dict[tuple[str, str], tuple[int, float]] = {}
        self.lock = Lock()
        self.next_cleanup = 0.0

    def check(self, request: Request, action: str, limit: int) -> None:
        client = request.client.host if request.client else "unknown"
        key = (action, client)
        with self.lock:
            now = monotonic()
            if now >= self.next_cleanup:
                self.buckets = {
                    k: bucket for k, bucket in self.buckets.items() if bucket[1] > now
                }
                self.next_cleanup = now + self.window
            count, expires = self.buckets.get(key, (0, now + self.window))
            if expires <= now:
                count, expires = 0, now + self.window
            if count >= limit:
                raise HTTPException(
                    429, "Too many requests", headers={"Retry-After": str(max(1, int(expires - now) + 1))}
                )
            self.buckets[key] = (count + 1, expires)


throttle = RateLimiter()
