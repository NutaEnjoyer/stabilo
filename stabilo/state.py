import time
from dataclasses import dataclass
from collections import deque
from typing import Optional
from ._types import BreakerStatus, WindowType


@dataclass(frozen=True)
class BreakerState:
    status: BreakerStatus
    failure_count: int
    success_count: int
    half_open_max_calls: int
    half_open_in_flight: int
    half_open_required_successes: int
    opened_at: Optional[float]
    version: int

    history: deque 
    window_type: WindowType
    window_size: int
    window_seconds: int

    @staticmethod
    def initial() -> "BreakerState":
        # if window_type == WindowType.COUNT: 
        #     history = deque(maxlen=window_size)
        # if window_type == WindowType.TIME:
        #     history = deque()
            
        return BreakerState(
            status=BreakerStatus.CLOSED,
            failure_count=0,
            success_count=0,
            half_open_max_calls=5,
            half_open_in_flight=0,
            half_open_required_successes=3,
            opened_at=None,
            version=0,
            history=deque(maxlen=20),
            window_type=WindowType.COUNT,
            window_size=20,
            window_seconds=10
        )


def evolve(state: BreakerState, **changes) -> BreakerState:
    return BreakerState(
        status=changes.get("status", state.status),
        failure_count=changes.get("failure_count", state.failure_count),
        success_count=changes.get("success_count", state.success_count),
        half_open_max_calls=changes.get("half_open_max_calls", state.half_open_max_calls),
        half_open_in_flight=changes.get("half_open_in_flight", state.half_open_in_flight),
        half_open_required_successes=changes.get(
            "half_open_required_successes", getattr(state, "half_open_required_successes", state.half_open_max_calls)
        ),
        opened_at=changes.get("opened_at", state.opened_at),
        history=changes.get("history", state.history),
        window_type=changes.get("window_type", state.window_type),
        window_size=changes.get("window_size", state.window_size),
        window_seconds=changes.get("window_seconds", state.window_seconds),
        version=state.version + 1
    )


def add_result(state: BreakerState, success: bool) -> BreakerState:
    if state.window_type == WindowType.COUNT:
        new_history = deque(state.history, maxlen=state.window_size)
        new_history.append(success)
    elif state.window_type == WindowType.TIME:
        now = time.time()
        new_history = deque(list(state.history))
        new_history.append((now, success))

        while new_history and now - new_history[0][0] > state.window_seconds:
            new_history.popleft()
    
    return evolve(state, history=new_history)


def failure_rating(state: BreakerState) -> float:
    if not state.history:
        return 0.0
    
    if state.window_type == WindowType.COUNT:
        failures = state.history.count(False)
    elif state.window_type == WindowType.TIME:
        failures = sum(1 for t, s in state.history if not s)
    
    return failures / len(state.history)