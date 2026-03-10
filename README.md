# stabilo

Async resilience toolkit for Python — circuit breaker, retry with backoff, and rate limiting.

## Installation

```bash
pip install stabilo
```

## Quick Start

```python
import asyncio
from stabilo import ResilienceEngine, CircuitBreaker, RetryPolicy, InMemoryBackend

backend = InMemoryBackend()
breaker = CircuitBreaker(backend, key="my-service")
policy = RetryPolicy(max_attempts=3, base_delay=0.5)
engine = ResilienceEngine(breaker, retryer=policy, timeout=5.0)

async def call_external_api():
    ...

async def main():
    result = await engine.execute(call_external_api)
```

## Components

### CircuitBreaker

Protects against cascading failures by stopping calls to a failing service.

```python
from stabilo import CircuitBreaker, InMemoryBackend

backend = InMemoryBackend()
breaker = CircuitBreaker(
    backend,
    key="openai",
    failure_threshold_ratio=0.5,   # open after 50% failures
    recovery_timeout=30.0,         # seconds before trying again
    on_open=my_alert_hook,         # optional async callbacks
    on_close=my_recovery_hook,
)
```

**States:**
- `CLOSED` — normal operation
- `OPEN` — calls blocked, raises `CircuitOpenError`
- `HALF_OPEN` — probing if service recovered

### RetryPolicy

Retries failed calls with exponential backoff and jitter.

```python
from stabilo import RetryPolicy

policy = RetryPolicy(
    max_attempts=3,
    base_delay=0.5,
    max_delay=30.0,
    exponential=True,
    jitter=True,
    retryable=(TimeoutError, ConnectionError),  # or a callable
)
```

### ResilienceEngine

Combines circuit breaker and retry policy. Use as a decorator or call `execute()` directly.

```python
# As a decorator
@engine.protect
async def handler():
    ...

# As an async context manager (manual success/failure recording)
async with engine.protect() as ctx:
    result = await call_service()

# Direct execution
result = await engine.execute(call_service)
```

### TokenBucketLimiter

Rate limiting using the token bucket algorithm.

```python
from stabilo import TokenBucketLimiter

limiter = TokenBucketLimiter(capacity=10, refill_rate=2.0)  # 2 tokens/sec

@limiter.limit()
async def handler():
    ...
```

### Metrics

```python
breaker_metrics = engine.breaker_metrics()
print(breaker_metrics.total_calls)
print(breaker_metrics.total_open_transitions)

retry_metrics = engine.retry_metrics()
print(retry_metrics.total_retries)
print(retry_metrics.total_retry_exhausted)
```

### Logging

stabilo logs to standard Python loggers — configure them in your app:

```python
import logging
logging.getLogger("stabilo").setLevel(logging.DEBUG)
```

Loggers used:
- `stabilo.breaker` — state transitions (`INFO`/`WARNING`)
- `stabilo.engine` — retries (`DEBUG`), timeouts and exhaustion (`WARNING`)

## Exceptions

| Exception | When raised |
|-----------|-------------|
| `CircuitOpenError` | Circuit breaker is OPEN |
| `MaxRetriesExceeded` | All retry attempts exhausted |
| `RateLimitExceeded` | Token bucket is empty |

## Requirements

- Python 3.10+

## License

MIT
