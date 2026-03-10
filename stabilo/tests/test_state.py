import time
import pytest
from stabilo.state import BreakerState, evolve, add_result, failure_rating
from stabilo._types import WindowType


def test_failure_rating_empty_history():
    state = BreakerState.initial()
    assert failure_rating(state) == 0.0


def test_evolve_increments_version():
    state = BreakerState.initial()
    new = evolve(state, failure_count=5)
    assert new.version == state.version + 1
    assert new.failure_count == 5
    assert new.success_count == state.success_count


def test_evolve_preserves_unmodified_fields():
    state = BreakerState.initial()
    new = evolve(state, failure_count=1)
    assert new.status == state.status
    assert new.half_open_max_calls == state.half_open_max_calls


def test_add_result_count_window_single_failure():
    state = BreakerState.initial()
    state = add_result(state, False)
    assert failure_rating(state) == 1.0


def test_add_result_count_window_mixed():
    state = BreakerState.initial()
    state = add_result(state, True)
    state = add_result(state, False)
    assert failure_rating(state) == pytest.approx(0.5)


def test_count_window_evicts_oldest_entry():
    state = BreakerState.initial()  # window_size=20
    for _ in range(20):
        state = add_result(state, True)
    state = add_result(state, False)  # вытесняет первый True
    # 19 True + 1 False из 20 записей
    assert failure_rating(state) == pytest.approx(1 / 20)


def test_count_window_max_size_respected():
    state = BreakerState.initial()  # window_size=20
    for _ in range(30):
        state = add_result(state, False)
    assert len(state.history) == 20


def test_add_result_time_window_filters_old(monkeypatch):
    state = BreakerState.initial()
    state = evolve(state, window_type=WindowType.TIME, window_seconds=1)

    monkeypatch.setattr(time, "time", lambda: 100.0)
    state = add_result(state, False)  # старый, выпадет

    monkeypatch.setattr(time, "time", lambda: 102.0)
    state = add_result(state, True)   # новый, останется

    assert failure_rating(state) == 0.0


def test_add_result_time_window_keeps_recent(monkeypatch):
    state = BreakerState.initial()
    state = evolve(state, window_type=WindowType.TIME, window_seconds=10)

    monkeypatch.setattr(time, "time", lambda: 100.0)
    state = add_result(state, False)

    monkeypatch.setattr(time, "time", lambda: 105.0)  # +5с, в окне
    state = add_result(state, True)

    assert failure_rating(state) == pytest.approx(0.5)
