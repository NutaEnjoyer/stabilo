
class ResilienceContext:
    def __init__(self, engine):
        self.engine = engine

    async def __aenter__(self):
        await self.engine._breaker.before_call()
        return self
    
    async def __aexit__(self, exc_type, exc, tb):
        if exc is None:
            await self.engine._breaker.record_success()
        else:
            await self.engine._breaker.record_failure()
        return False
