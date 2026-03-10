import asyncio
import pytest
from unittest.mock import AsyncMock

from stabilo.backend import InMemoryBackend
from stabilo.breaker import CircuitBreaker
from stabilo.retry import RetryPolicy
from stabilo.engine import ResilienceEngine
from stabilo.exceptions import CircuitOpenError, MaxRetriesExceeded


def make_engine(max_attempts=2, timeout=None, threshold=1.1, retryable=(Exception,)):
    backend = InMemoryBackend()
    breaker = CircuitBreaker(backend, key="test", failure_threshold_ratio=threshold)
    policy = RetryPolicy(
        max_attempts=max_attempts,
        base_delay=0,
        jitter=False,
        retryable=retryable
    )
    return ResilienceEngine(breaker, retryer=policy, timeout=timeout)


async def test_successful_call_returns_result():
    engine = make_engine()
    result = await engine.execute(AsyncMock(return_value=42))
    assert result == 42


async def test_successful_call_no_retries():
    engine = make_engine()
    await engine.execute(AsyncMock(return_value="ok"))
    assert engine.retry_metrics().total_retries == 0


async def test_retries_on_failure_then_succeeds():
    engine = make_engine(max_attempts=2)
    call_count = 0

    async def flaky():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise RuntimeError("fail")
        return "ok"

    result = await engine.execute(flaky)
    assert result == "ok"
    assert call_count == 3
    assert engine.retry_metrics().total_retries == 2


async def test_max_retries_exhausted_raises():
    engine = make_engine(max_attempts=2)
    with pytest.raises(MaxRetriesExceeded):
        await engine.execute(AsyncMock(side_effect=RuntimeError("boom")))


async def test_max_retries_exhausted_metrics():
    engine = make_engine(max_attempts=2)
    with pytest.raises(MaxRetriesExceeded):
        await engine.execute(AsyncMock(side_effect=RuntimeError()))
    assert engine.retry_metrics().total_retry_exhausted == 1


async def test_non_retryable_raises_immediately():
    engine = make_engine(max_attempts=5, retryable=(ValueError,))
    with pytest.raises(RuntimeError):
        await engine.execute(AsyncMock(side_effect=RuntimeError("fatal")))
    assert engine.retry_metrics().total_retries == 0


async def test_circuit_open_not_retried():
    engine = make_engine(max_attempts=3, threshold=0.5)

    # Открываем breaker напрямую через API
    await engine._breaker.before_call()
    await engine._breaker.record_failure()

    retries_before = engine.retry_metrics().total_retries

    # Breaker OPEN -> CircuitOpenError, без retry
    with pytest.raises(CircuitOpenError):
        await engine.execute(AsyncMock(return_value=1))

    assert engine.retry_metrics().total_retries == retries_before


async def test_timeout_raises():
    engine = make_engine(timeout=0.01)

    async def slow():
        await asyncio.sleep(1)

    with pytest.raises(asyncio.TimeoutError):
        await engine.execute(slow)


async def test_protect_decorator():
    engine = make_engine()

    @engine.protect
    async def handler():
        return "protected"

    result = await handler()
    assert result == "protected"


async def test_is_open_introspection():
    engine = make_engine(threshold=0.5)
    assert await engine.is_open() is False

    # Открываем breaker напрямую через API
    await engine._breaker.before_call()
    await engine._breaker.record_failure()

    assert await engine.is_open() is True


async def test_breaker_metrics_via_engine():
    engine = make_engine()
    await engine.execute(AsyncMock(return_value=1))

    m = engine.breaker_metrics()
    assert m.total_calls == 1
    assert m.total_success == 1
