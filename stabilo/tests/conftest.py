import pytest
from stabilo.backend import InMemoryBackend
from stabilo.breaker import CircuitBreaker
from stabilo.retry import RetryPolicy
from stabilo.engine import ResilienceEngine


@pytest.fixture
def backend():
    return InMemoryBackend()


@pytest.fixture
def breaker(backend):
    return CircuitBreaker(backend, key="test", failure_threshold_ratio=0.5)


@pytest.fixture
def policy():
    return RetryPolicy(max_attempts=2, base_delay=0, jitter=False)


@pytest.fixture
def engine(breaker, policy):
    return ResilienceEngine(breaker, retryer=policy)
