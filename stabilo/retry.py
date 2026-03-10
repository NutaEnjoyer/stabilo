import random
import asyncio 
from typing import Union, Tuple, Type, Callable


class RetryPolicy:
    def __init__(
        self,
        max_attempts: int = 3,
        base_delay: float = 0.5,
        max_delay: float = 30.0,
        exponential: bool = True,
        jitter: bool = True,
        retryable: Union[Tuple[Type[Exception], ...], Callable[[Exception], bool]] = (Exception, )
    ):
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential = exponential
        self.jitter = jitter
        self.retryable = retryable


    def is_retryable(self, exc: Exception) -> bool:
        if isinstance(self.retryable, tuple):
            return isinstance(exc, self.retryable)
        return self.retryable(exc)

    def _compute_delay(self, attempt: int) -> float: 
        if self.exponential:
            delay = self.base_delay * (2 ** attempt)
        else:
            delay = self.base_delay
        
        delay = min(delay * 0.5, self.max_delay)

        if self.jitter:
            delay = random.uniform(0, delay)
        
        return delay
    
    async def wait(self, attempt: int):
        delay = self._compute_delay(attempt)
        await asyncio.sleep(delay)

    