import asyncio

from ..backend import InMemoryBackend
from ..breaker import CircuitBreaker
from ..engine import ResilienceEngine


backend = InMemoryBackend()
breaker = CircuitBreaker(backend, key="openai")
engine = ResilienceEngine(breaker, retries=2, timeout=2)

async def unstable(): 
    raise RuntimeError("boom")


async def with_lib():
    await engine.execute(unstable)


if __name__ == "__main__":
    asyncio.run(with_lib())
    