import pytest
from stabilo.retry import RetryPolicy


def test_is_retryable_tuple_match():
    policy = RetryPolicy(retryable=(ValueError,))
    assert policy.is_retryable(ValueError("oops")) is True


def test_is_retryable_tuple_no_match():
    policy = RetryPolicy(retryable=(ValueError,))
    assert policy.is_retryable(RuntimeError("nope")) is False


def test_is_retryable_callable_true():
    policy = RetryPolicy(retryable=lambda e: "retry" in str(e))
    assert policy.is_retryable(Exception("please retry me")) is True


def test_is_retryable_callable_false():
    policy = RetryPolicy(retryable=lambda e: "retry" in str(e))
    assert policy.is_retryable(Exception("fatal")) is False


def test_compute_delay_exponential_no_jitter():
    policy = RetryPolicy(base_delay=1.0, max_delay=100.0, exponential=True, jitter=False)
    # delay = base * 2^attempt * 0.5
    assert policy._compute_delay(0) == pytest.approx(0.5)   # 1.0 * 1 * 0.5
    assert policy._compute_delay(1) == pytest.approx(1.0)   # 1.0 * 2 * 0.5
    assert policy._compute_delay(2) == pytest.approx(2.0)   # 1.0 * 4 * 0.5


def test_compute_delay_linear_no_jitter():
    policy = RetryPolicy(base_delay=1.0, max_delay=100.0, exponential=False, jitter=False)
    assert policy._compute_delay(0) == pytest.approx(0.5)
    assert policy._compute_delay(5) == pytest.approx(0.5)


def test_compute_delay_respects_max_delay():
    policy = RetryPolicy(base_delay=100.0, max_delay=5.0, exponential=True, jitter=False)
    assert policy._compute_delay(10) <= 5.0


def test_compute_delay_jitter_within_range():
    policy = RetryPolicy(base_delay=1.0, max_delay=100.0, exponential=False, jitter=True)
    for _ in range(20):
        delay = policy._compute_delay(0)
        assert 0 <= delay <= 0.5


async def test_wait_does_not_raise():
    policy = RetryPolicy(base_delay=0, jitter=False)
    await policy.wait(0)  # просто убедиться что не падает
