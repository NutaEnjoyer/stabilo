import time
import pytest
from unittest.mock import AsyncMock, patch

from stabilo.backend import InMemoryBackend
from stabilo.breaker import CircuitBreaker
from stabilo.exceptions import CircuitOpenError
from stabilo._types import BreakerStatus


def make_breaker(threshold=0.5, recovery_timeout=30.0, **hooks):
    backend = InMemoryBackend()
    return CircuitBreaker(
        backend, key="test",
        failure_threshold_ratio=threshold,
        recovery_timeout=recovery_timeout,
        **hooks
    )


async def test_starts_closed():
    b = make_breaker()
    assert await b.is_open() is False
    state = await b.current_state()
    assert state.status == BreakerStatus.CLOSED


async def test_single_failure_opens_fresh_breaker():
    # Свежая история: 1 отказ = 100% >= 0.5 -> OPEN
    b = make_breaker()
    await b.before_call()
    await b.record_failure()
    assert await b.is_open() is True


async def test_stays_closed_below_threshold():
    # 10 успехов, затем 1 отказ -> 1/11 ≈ 0.09 < 0.5
    b = make_breaker()
    for _ in range(10):
        await b.before_call()
        await b.record_success()
    await b.before_call()
    await b.record_failure()
    assert await b.is_open() is False


async def test_open_raises_circuit_open_error():
    b = make_breaker()
    await b.before_call()
    await b.record_failure()

    with pytest.raises(CircuitOpenError):
        await b.before_call()


async def test_open_to_half_open_after_timeout():
    b = make_breaker(recovery_timeout=1.0)
    await b.before_call()
    await b.record_failure()

    with patch("time.time", return_value=time.time() + 2.0):
        await b.before_call()  # не должен кинуть исключение
        state = await b.current_state()
        assert state.status == BreakerStatus.HALF_OPEN


async def test_open_still_raises_before_timeout():
    b = make_breaker(recovery_timeout=60.0)
    await b.before_call()
    await b.record_failure()

    with pytest.raises(CircuitOpenError):
        await b.before_call()


async def test_half_open_to_closed_after_required_successes():
    b = make_breaker(recovery_timeout=0.0)
    await b.before_call()
    await b.record_failure()

    with patch("time.time", return_value=time.time() + 1.0):
        await b.before_call()  # -> HALF_OPEN

    # half_open_required_successes=3 по умолчанию
    for _ in range(3):
        await b.record_success()

    state = await b.current_state()
    assert state.status == BreakerStatus.CLOSED


async def test_half_open_to_open_on_failure():
    b = make_breaker(recovery_timeout=0.0)
    await b.before_call()
    await b.record_failure()

    with patch("time.time", return_value=time.time() + 1.0):
        await b.before_call()  # -> HALF_OPEN

    await b.record_failure()

    assert await b.is_open() is True


async def test_on_open_hook_called():
    hook = AsyncMock()
    b = make_breaker(on_open=hook)
    await b.before_call()
    await b.record_failure()
    hook.assert_called_once()


async def test_on_close_hook_called():
    hook = AsyncMock()
    b = make_breaker(recovery_timeout=0.0, on_close=hook)
    await b.before_call()
    await b.record_failure()

    with patch("time.time", return_value=time.time() + 1.0):
        await b.before_call()

    for _ in range(3):
        await b.record_success()

    hook.assert_called_once()


async def test_on_half_open_hook_called():
    hook = AsyncMock()
    b = make_breaker(recovery_timeout=0.0, on_half_open=hook)
    await b.before_call()
    await b.record_failure()

    with patch("time.time", return_value=time.time() + 1.0):
        await b.before_call()

    hook.assert_called_once()


async def test_metrics_calls_success_failure():
    b = make_breaker()
    await b.before_call()
    await b.record_success()
    await b.before_call()
    await b.record_failure()

    m = b.get_metrics()
    assert m.total_calls == 2
    assert m.total_success == 1
    assert m.total_failure == 1


async def test_metrics_open_transition_counted():
    b = make_breaker()
    await b.before_call()
    await b.record_failure()

    assert b.get_metrics().total_open_transitions == 1


async def test_metrics_close_transition_counted():
    b = make_breaker(recovery_timeout=0.0)
    await b.before_call()
    await b.record_failure()

    with patch("time.time", return_value=time.time() + 1.0):
        await b.before_call()

    for _ in range(3):
        await b.record_success()

    assert b.get_metrics().total_close_transitions == 1


async def test_failure_ratio_introspection():
    b = make_breaker()
    await b.before_call()
    await b.record_success()
    await b.before_call()
    await b.record_failure()

    ratio = await b.failure_ratio()
    assert ratio == pytest.approx(0.5)
