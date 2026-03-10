import time 
import asyncio
from functools import wraps

from .exceptions import RateLimitExceeded


class TokenBucketLimiter: 
    def __init__(self, capacity: int, refill_rate: float): 
        self.capacity = capacity
        self.refill_rate = refill_rate
        self._tokens = capacity
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> bool:
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_refill
            self._tokens = min(self.capacity, self._tokens + elapsed * self.refill_rate)
            self._last_refill = now

            if self._tokens >= 1:
                self._tokens -= 1
                return True

            return False
    
    def limit(self):
        def decorator(func):
            @wraps(func)
            async def wrapper(*args, **kwargs):
                if not await self.acquire():
                    raise RateLimitExceeded()
                return await func(*args, **kwargs)
            return wrapper
        return decorator