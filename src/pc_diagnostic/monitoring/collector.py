"""Collect independent metrics with a fresh blocking CPU interval each cycle."""

import time
from collections.abc import Iterator
from datetime import UTC, datetime
from itertools import count

import psutil

from .models import Metrics, Sample, valid_metric

INTERVAL = 1.0


def _query(function, **kwargs):
    if function is None:
        return None
    try:
        return function(**kwargs)
    except (OSError, psutil.Error, NotImplementedError, ValueError, OverflowError):
        return None


def _metric(name, value):
    return value if valid_metric(name, value) else None


def samples(provider=psutil, clock=time) -> Iterator[Sample]:
    start = clock.monotonic()
    for sequence in count(1):
        deadline = clock.monotonic() + INTERVAL
        cpu = _query(provider.cpu_percent, interval=INTERVAL)
        # A failed call may return immediately. Never catch up after a slow read.
        remaining = deadline - clock.monotonic()
        if remaining > 0:
            clock.sleep(remaining)
        freq = _query(getattr(provider, "cpu_freq", None))
        memory = _query(provider.virtual_memory)
        total = _metric("total_bytes", getattr(memory, "total", None))
        available = _metric("available_bytes", getattr(memory, "available", None))
        if total is not None and available is not None and available > total:
            available = None
        metrics = Metrics(
            _metric("cpu_percent", cpu),
            _metric("frequency_mhz", getattr(freq, "current", None)),
            total,
            available,
            _metric("memory_percent", getattr(memory, "percent", None)),
        )
        yield Sample(sequence, datetime.now(UTC), clock.monotonic() - start, metrics)
