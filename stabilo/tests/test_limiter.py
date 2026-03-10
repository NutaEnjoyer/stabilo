import pytest
from stabilo.limiter import TokenBucketLimiter
from stabilo.exceptions import RateLimitExceeded


async def test_acquire_within_capacity():
    limiter = TokenBucketLimiter(capacity=3, refill_rate=0)
    for _ in range(3):
        assert await limiter.acquire() is True


async def test_acquire_returns_false_when_exhausted():
    limiter = TokenBucketLimiter(capacity=2, refill_rate=0)
    await limiter.acquire()
    await limiter.acquire()
    assert await limiter.acquire() is False


async def test_decorator_allows_within_limit():
    limiter = TokenBucketLimiter(capacity=2, refill_rate=0)

    @limiter.limit()
    async def handler():
        return "ok"

    assert await handler() == "ok"
    assert await handler() == "ok"


async def test_decorator_raises_when_exhausted():
    limiter = TokenBucketLimiter(capacity=1, refill_rate=0)

    @limiter.limit()
    async def handler():
        return "ok"

    await handler()
    with pytest.raises(RateLimitExceeded):
        await handler()


async def test_tokens_refill_over_time(monkeypatch):
    import time as time_module

    limiter = TokenBucketLimiter(capacity=1, refill_rate=10)  # 10 токенов/сек

    # Исчерпать токены
    await limiter.acquire()
    assert await limiter.acquire() is False

    # Симулировать прошедшее время через _last_refill
    limiter._last_refill -= 1.0  # как будто прошла 1 секунда

    assert await limiter.acquire() is True
