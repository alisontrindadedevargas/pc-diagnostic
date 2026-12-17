"""Synthetic time, providers and session state. No hardware reads."""

from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, call

import psutil
import pytest

from pc_diagnostic.monitoring.collector import samples
from pc_diagnostic.monitoring.models import Metrics, Sample
from pc_diagnostic.monitoring.session import MAX_SAMPLES, Session, Statistics

STAMP = datetime(2026, 1, 1, tzinfo=UTC)
VALUES = Metrics(30, 3200, 100, 40, 60)


def point(n, cpu=30, *, elapsed=None):
    return Sample(
        n, STAMP, n if elapsed is None else elapsed, replace(VALUES, cpu_percent=cpu)
    )


class Clock:
    def __init__(self):
        self.now = 100.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, duration):
        self.sleeps.append(duration)
        self.now += duration


@pytest.fixture
def provider():
    return SimpleNamespace(
        cpu_percent=Mock(return_value=0.0),
        cpu_freq=Mock(return_value=SimpleNamespace(current=3200.0)),
        virtual_memory=Mock(
            return_value=SimpleNamespace(total=100, available=0, percent=100)
        ),
    )


def test_positive_window_including_first_and_no_catch_up(provider):
    clock = Clock()

    def measure(*, interval):
        clock.now += interval
        return 0 if interval else 99

    provider.cpu_percent.side_effect = measure
    stream = samples(provider, clock)
    provider.cpu_percent.assert_not_called()
    first = next(stream)
    assert first.metrics == Metrics(0, 3200, 100, 0, 100)
    assert first.collected_at.tzinfo is UTC
    assert (first.sequence, first.elapsed) == (1, 1)
    clock.now += 4
    second = next(stream)
    assert (second.sequence, second.elapsed) == (2, 6)
    assert provider.cpu_percent.call_args_list == [call(interval=1), call(interval=1)]
    assert not clock.sleeps


def test_failures_observe_cadence_and_recover(provider):
    clock = Clock()
    provider.cpu_percent.side_effect = [OSError(), psutil.AccessDenied(), 5]
    provider.cpu_freq.side_effect = NotImplementedError()
    stream = samples(provider, clock)
    readings = [next(stream) for _ in range(3)]
    assert clock.sleeps == [1, 1, 1]
    assert [s.elapsed for s in readings] == [1, 2, 3]
    assert [s.metrics.cpu_percent for s in readings] == [None, None, 5]
    assert all(s.metrics.frequency_mhz is None for s in readings)
    assert all(s.metrics.memory_percent == 100 for s in readings)


def test_slow_error_then_fast_error(provider):
    clock = Clock()

    def slow(*, interval):
        clock.now += 3
        raise PermissionError

    provider.cpu_percent.side_effect = slow
    stream = samples(provider, clock)
    assert next(stream).elapsed == 3
    provider.cpu_percent.side_effect = OSError()
    assert next(stream).elapsed == 4
    assert clock.sleeps == [1]


def test_missing_frequency_and_ram(provider):
    del provider.cpu_freq
    provider.virtual_memory.side_effect = PermissionError("private")
    assert next(samples(provider, Clock())).metrics == Metrics(
        0, None, None, None, None
    )


def test_invalid_provider_fields_are_independent(provider):
    provider.cpu_percent.return_value = float("nan")
    provider.cpu_freq.return_value = SimpleNamespace(current=float("inf"))
    provider.virtual_memory.return_value = SimpleNamespace(
        total=100, available=101, percent=0
    )
    assert next(samples(provider, Clock())).metrics == Metrics(None, None, 100, None, 0)


def test_programming_error_is_not_a_missing_reading(provider):
    provider.cpu_percent.side_effect = TypeError
    with pytest.raises(TypeError):
        next(samples(provider, Clock()))


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("cpu_percent", False),
        ("cpu_percent", -1),
        ("cpu_percent", 101),
        ("memory_percent", float("nan")),
        ("memory_percent", "0"),
        ("memory_percent", 101),
        ("total_bytes", 0),
        ("total_bytes", 1.5),
        ("available_bytes", 101),
        ("available_bytes", -1),
        ("frequency_mhz", float("inf")),
        ("frequency_mhz", -1),
        ("frequency_mhz", 10**500),
    ],
)
def test_metric_domain(key, value):
    with pytest.raises(ValueError):
        replace(VALUES, **{key: value})


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("sequence", True),
        ("sequence", 0),
        ("sequence", 1.1),
        ("elapsed", -1),
        ("elapsed", float("inf")),
        ("elapsed", float("nan")),
        ("metrics", None),
        ("collected_at", datetime(2026, 1, 1)),
        ("collected_at", STAMP.astimezone(timezone(timedelta(hours=2)))),
    ],
)
def test_sample_domain(key, value):
    with pytest.raises(ValueError):
        replace(point(1), **{key: value})


def test_immutable():
    sample = point(1)
    with pytest.raises(FrozenInstanceError):
        sample.sequence = 2
    with pytest.raises(FrozenInstanceError):
        sample.metrics.total_bytes = 10


def test_session_extremes_outlive_history_and_reset():
    session = Session()
    session.add(point(1, 0))
    session.add(point(2, 98))
    session.add(point(3, None, elapsed=123))
    assert len(session.history) == 1
    assert session.statistics["cpu_percent"] == Statistics(None, 0, 98)
    session.add(Sample(4, STAMP, 124, Metrics(5, None, 200, 0, 100)))
    assert session.statistics["cpu_percent"] == Statistics(5, 0, 98)
    assert session.statistics["frequency_mhz"] == Statistics(None, 3200, 3200)
    assert session.statistics["total_bytes"] == Statistics(200, 100, 200)
    assert session.statistics["available_bytes"] == Statistics(0, 0, 40)
    assert session.statistics["memory_percent"] == Statistics(100, 60, 100)
    fresh = Session()
    fresh.add(point(1, None))
    assert fresh.statistics["cpu_percent"] == Statistics()
    assert len(fresh.history) == 1


def test_history_both_limits():
    session = Session()
    session.add(point(1))
    session.add(point(2, elapsed=121))
    assert len(session.history) == 2
    session.add(point(3, elapsed=121.01))
    assert session.history[0].sequence == 2
    for n in range(4, 350):
        session.add(point(n, elapsed=122))
    assert len(session.history) == MAX_SAMPLES
    assert session.history[0].sequence == 350 - MAX_SAMPLES


def test_gaps_by_metric_sequence_and_elapsed():
    session = Session()
    for item in [
        point(1, 0),
        point(2, None),
        point(3),
        point(4, elapsed=6.5),
        point(6, elapsed=7),
        point(7, elapsed=8.3),
    ]:
        session.add(item)
    assert session.segments("cpu_percent") == [
        [(1, 0)],
        [(3, 30)],
        [(6.5, 30)],
        [(7, 30), (8.3, 30)],
    ]
    assert session.segments("memory_percent")[0] == [(1, 60), (2, 60), (3, 60)]


def test_order_uses_monotonic_time_only():
    session = Session()
    session.add(point(2))
    for invalid in (point(2), point(1), point(3, elapsed=1)):
        with pytest.raises(ValueError):
            session.add(invalid)
    assert len(session.history) == 1
    session.add(replace(point(3), collected_at=STAMP - timedelta(hours=1)))
    assert session.latest.sequence == 3
