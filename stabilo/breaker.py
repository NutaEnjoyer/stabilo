import time
import logging
from typing import Callable, Awaitable, Optional
from ._types import BreakerStatus
from .state import BreakerState, evolve, add_result, failure_rating
from .exceptions import CircuitOpenError
from .backend import StateBackend
from .metrics import BreakerMetrics


logger = logging.getLogger("stabilo.breaker")


class CircuitBreaker: 
    
    def __init__(
        self,
        backend: StateBackend,
        key: str,
        failure_threshold_ratio: float = 0.5,
        recovery_timeout: float = 30.0,
        on_open: Optional[Callable[[BreakerState], Awaitable[None]]] = None,
        on_half_open: Optional[Callable[[BreakerState], Awaitable[None]]] = None,
        on_close: Optional[Callable[[BreakerState], Awaitable[None]]] = None
    ):
        self.backend = backend
        self.key = key
        self.failure_threshold_ratio = failure_threshold_ratio
        self.recovery_timeout = recovery_timeout
        self.on_open = on_open
        self.on_half_open = on_half_open
        self.on_close = on_close

        self.metrics = BreakerMetrics()

    async def _get_state(self) -> BreakerState:
        state = await self.backend.get(self.key)
        if state is None:
            state = BreakerState.initial()
            await self.backend.compare_and_set(self.key, None, state)
        return state
    
    async def _trigger_hook(self, state: BreakerState, new_state: BreakerState) -> None:
        if state.status == new_state.status:
            return
        
        logger.info(
            "Circuit breaker [%s]: %s -> %s",
            self.key, state.status.name, new_state.status.name
        )

        try:
            if new_state.status == BreakerStatus.OPEN and self.on_open:
                logger.warning("Circuit breaker [%s]: OPEN (failure ratio exceeded)", self.key)
                await self.on_open(new_state)

            elif new_state.status == BreakerStatus.HALF_OPEN and self.on_half_open:
                logger.info("Circuit breaker [%s]: HALF_OPEN (probing recovery)", self.key)
                await self.on_half_open(new_state)

            elif new_state.status == BreakerStatus.CLOSED and self.on_close:
                logger.info("Circuit breaker [%s]: CLOSED (recovered)", self.key)
                await self.on_close(new_state)

        except Exception:
            pass
        
        # Metrics
        if state.status != new_state.status:
            if new_state.status == BreakerStatus.OPEN:
                self.metrics.total_open_transitions += 1
            elif new_state.status == BreakerStatus.HALF_OPEN:
                self.metrics.total_half_open_transitions += 1
            elif new_state.status == BreakerStatus.CLOSED:
                self.metrics.total_close_transitions += 1

    
    async def before_call(self):
        while True:
            state = await self._get_state()

            if state.status == BreakerStatus.OPEN:
                if not state.opened_at or time.time() - state.opened_at < self.recovery_timeout :
                    raise CircuitOpenError()

                # Try move to HALF_OPEN
                new_state: BreakerState = evolve(
                    state=state,
                    status=BreakerStatus.HALF_OPEN,
                    half_open_in_flight=1
                )

                success = await self.backend.compare_and_set(self.key, state, new_state)

                if success:
                    await self._trigger_hook(state, new_state)
                    self.metrics.total_calls += 1
                    return 
                else: 
                    continue 
            
            if state.status == BreakerStatus.HALF_OPEN:
                if state.half_open_max_calls <= state.half_open_in_flight:
                    raise CircuitOpenError()
                
                new_state: BreakerState = evolve(
                    state=state,
                    status=BreakerStatus.HALF_OPEN,
                    half_open_in_flight=state.half_open_in_flight + 1,
                )

                success = await self.backend.compare_and_set(self.key, state, new_state)

                if success:
                    await self._trigger_hook(state, new_state)
                    self.metrics.total_calls += 1
                    return
                else:
                    continue

            if state.status == BreakerStatus.CLOSED:
                self.metrics.total_calls += 1
                return
        
    async def record_success(self):
        while True:
            state = await self._get_state()

            if state.status == BreakerStatus.OPEN:
                return 

            new_state = add_result(state, True)

            new_half_open_in_flight = state.half_open_in_flight - 1 if state.half_open_in_flight > 0 else 0

            if state.status == BreakerStatus.HALF_OPEN and state.success_count + 1 >= state.half_open_required_successes:
                new_state: BreakerState = evolve(
                    state=new_state,
                    status=BreakerStatus.CLOSED,
                    failure_count=0,
                    success_count=0,
                    half_open_in_flight=new_half_open_in_flight,
                    opened_at=None
                ) 

            else:
                new_state: BreakerState = evolve(
                    state=new_state,
                    success_count=state.success_count + 1,
                    half_open_in_flight=new_half_open_in_flight
                )

            success = await self.backend.compare_and_set(self.key, state, new_state)

            if success:
                await self._trigger_hook(state, new_state)
                self.metrics.total_success += 1
                return

    async def record_failure(self):
        while True:
            state = await self._get_state()

            if state.status == BreakerStatus.OPEN:
                return
            
            new_state = add_result(state, False)

            ratio = failure_rating(new_state)

            new_half_open_in_flight = state.half_open_in_flight - 1 if state.half_open_in_flight > 0 else 0


            if ratio >= self.failure_threshold_ratio:
                new_state: BreakerState = evolve(
                    state=new_state,
                    status=BreakerStatus.OPEN,
                    failure_count=0,
                    success_count=0,
                    half_open_in_flight=new_half_open_in_flight,
                    opened_at=time.time()
                )
            else:
                new_state: BreakerState = evolve(
                    state=new_state,
                    status=BreakerStatus.CLOSED,
                    failure_count=new_state.failure_count + 1,
                    success_count=0,
                    half_open_in_flight=new_half_open_in_flight,
                    opened_at=None
                )
            
            success = await self.backend.compare_and_set(self.key, state, new_state)

            if success:
                await self._trigger_hook(state, new_state)
                self.metrics.total_failure += 1
                return
    
    
    # Introspection API 
    async def current_state(self) -> BreakerState:
        return await self._get_state()
    
    async def failure_ratio(self) -> float:
        state = await self._get_state()
        return failure_rating(state)
    
    async def is_open(self) -> bool:
        state = await self._get_state()
        return state.status == BreakerStatus.OPEN
    
    def get_metrics(self) -> BreakerMetrics:
        return self.metrics
    