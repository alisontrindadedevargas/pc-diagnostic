"""Assign opaque, non-recycled identities only across consecutive observations."""

import time
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import UTC, datetime

from .models import (
    MAX_IDENTITIES,
    MAX_READINGS,
    Reading,
    Sample,
    Source,
    State,
    display_name,
)
from .providers import Batch, ProviderError


class Registry:
    def __init__(self):
        self._previous = {}
        self._issued = 0

    def project(self, batch: Batch) -> tuple[State, tuple[Reading, ...]]:
        counts = Counter(channel.key for channel in batch.channels)
        current = {}
        readings = []
        partial = batch.partial
        for channel in batch.channels:
            if counts[channel.key] != 1:
                partial = True
                continue
            key = (channel.key, channel.label, channel.category, channel.kind)
            identifier = self._previous.get(key)
            if identifier is None:
                self._issued += 1
                identifier = self._issued
            if identifier > MAX_IDENTITIES or len(readings) >= MAX_READINGS:
                raise ProviderError(State.LIMIT)
            current[key] = identifier
            partial |= channel.value is None
            readings.append(
                Reading(
                    identifier,
                    channel.category,
                    display_name(channel.label),
                    channel.kind,
                    channel.value,
                    channel.high,
                    channel.critical,
                )
            )
        if self._previous.keys() - current.keys():
            partial = True
        self._previous = current
        if not readings:
            return (State.UNAVAILABLE if partial else State.EMPTY), ()
        if all(
            r.value is None and r.high is None and r.critical is None for r in readings
        ):
            return State.UNAVAILABLE, ()
        return State.PARTIAL if partial else State.ACTIVE, tuple(readings)


def samples(source: Source, query: Callable[[], Batch], clock=time) -> Iterator[Sample]:
    registry = Registry()
    start = clock.monotonic()
    sequence = 0
    while True:
        before = clock.monotonic()
        try:
            state, readings = registry.project(query())
        except ProviderError as exc:
            state, readings = exc.state, ()
        sequence += 1
        yield Sample(
            sequence,
            datetime.now(UTC),
            clock.monotonic() - start,
            source,
            state,
            readings,
        )
        if state.terminal:
            return
        remaining = 2.0 - (clock.monotonic() - before)
        clock.sleep(remaining if remaining > 0 else 2.0)
