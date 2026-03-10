import asyncio
import logging
from typing import Callable, Awaitable, TypeVar, Optional
from functools import wraps

from .metrics import BreakerMetrics, RetryMetrics
from .state import BreakerState
from .breaker import CircuitBreaker
from .retry import RetryPolicy
from .exceptions import CircuitOpenError, MaxRetriesExceeded
from .context import ResilienceContext


T = TypeVar("T")

logger = logging.getLogger("stabilo.engine")


class ResilienceEngine:

    def __init__(
        self,
        breaker: CircuitBreaker,
        retryer: RetryPolicy,
        timeout: Optional[float] = None
    ):
        self._breaker = breaker
        self._retryer = retryer
        self.timeout = timeout
        self._retry_metrics = RetryMetrics()
    
    def protect(self, func=None):
        if func is None:
            return ResilienceContext(self)
        
        @wraps(func)
        async def wrapper(*args, **kwargs):
            return await self.execute(lambda: func(*args, **kwargs))
        
        return wrapper

    async def current_state(self) -> BreakerState:
        return await self._breaker.current_state()
    
    async def failure_ratio(self) -> float:
        return await self._breaker.failure_ratio()

    async def is_open(self) -> bool:
        return await self._breaker.is_open()
    
    def breaker_metrics(self) -> BreakerMetrics:
        return self._breaker.get_metrics()

    def retry_metrics(self) -> RetryMetrics:
        return self._retry_metrics

    async def execute(
        self,
        func: Callable[[], Awaitable[T]]
    ) -> T: 
        
        last_error = None

        for attempt in range(self._retryer.max_attempts + 1):

            await self._breaker.before_call()

            try:
                if self.timeout:
                    result = await asyncio.wait_for(func(), self.timeout)
                else:
                    result = await func()

                await self._breaker.record_success()
                return result
            
            except asyncio.TimeoutError:
                logger.warning("Call timed out after %.1fs", self.timeout)
                raise
            
            except Exception as e:
                last_error = e
                if isinstance(e, CircuitOpenError):
                    raise

                await self._breaker.record_failure()

                if not self._retryer.is_retryable(e):
                    raise
                if attempt < self._retryer.max_attempts:
                    self._retry_metrics.total_retries += 1
                    delay = self._retryer._compute_delay(attempt)
                    logger.debug(
                        "Retry attempt %d/%d after %.2fs due to: %s",
                        attempt + 1, self._retryer.max_attempts, delay, type(e).__name__
                    )
                    await self._retryer.wait(attempt)

        self._retry_metrics.total_retry_exhausted += 1
        logger.warning(
            "Max retries (%d) exhausted. Last error: %s",
            self._retryer.max_attempts, type(last_error).__name__
        )
        raise MaxRetriesExceeded() from last_error 
    