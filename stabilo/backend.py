import asyncio
from typing import Dict, Optional
from .state import BreakerState


class StateBackend:
    async def get(self, key: str) -> Optional[BreakerState]:
        raise NotImplementedError
    
    async def compare_and_set(
            self,
            key: str,
            expected: BreakerState,
            new: BreakerState
    ) -> bool:
        raise NotImplementedError
    

class InMemoryBackend(StateBackend):
    def __init__(self):
        self._data: Dict[str, BreakerState] = {}
        self._locks: Dict[str, asyncio.Lock] = {}

    async def get(self, key: str) -> Optional[BreakerState]:
        self._locks.setdefault(key, asyncio.Lock())

        async with self._locks[key]:
            return self._data.get(key)
        
    
    async def compare_and_set(
            self,
            key: str,
            expected: Optional[BreakerState],
            new: BreakerState
    ) -> bool:
        self._locks.setdefault(key, asyncio.Lock())
            
        async with self._locks[key]:
            current = self._data.get(key)

            if current is None:
                if expected is None:
                    self._data[key] = new
                    return True
                return False
            
            if current.version != expected.version:
                return False
            
            self._data[key] = new
            return True