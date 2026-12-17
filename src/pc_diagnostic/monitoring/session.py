"""Session-wide statistics and a separate bounded plotting window."""

from collections import deque
from dataclasses import dataclass

from .models import METRICS, Sample

WINDOW_SECONDS = 120
MAX_SAMPLES = 121
GAP_SECONDS = 2.0


@dataclass(slots=True)
class Statistics:
    current: float | int | None = None
    minimum: float | int | None = None
    maximum: float | int | None = None

    def update(self, value):
        self.current = value
        if value is not None:
            if self.minimum is None or value < self.minimum:
                self.minimum = value
            if self.maximum is None or value > self.maximum:
                self.maximum = value


class Session:
    def __init__(self):
        self.count = 0
        self.gaps = False
        self.partial = False
        self.history: deque[Sample] = deque(maxlen=MAX_SAMPLES)
        self.statistics = {name: Statistics() for name in METRICS}

    @property
    def latest(self) -> Sample | None:
        return self.history[-1] if self.history else None

    def add(self, sample: Sample):
        sample.check_after(self.latest)
        if self.latest and (
            sample.sequence != self.latest.sequence + 1
            or sample.elapsed - self.latest.elapsed > GAP_SECONDS
        ):
            self.gaps = True
        self.count += 1
        self.partial |= any(getattr(sample.metrics, key) is None for key in METRICS)
        self.history.append(sample)
        while self.history[0].elapsed < sample.elapsed - WINDOW_SECONDS:
            self.history.popleft()
        for name, stats in self.statistics.items():
            stats.update(getattr(sample.metrics, name))

    def segments(self, name: str) -> list[list[tuple[float, float]]]:
        lines = []
        previous = None
        for sample in self.history:
            value = getattr(sample.metrics, name)
            if value is None:
                previous = None
                continue
            if (
                previous is None
                or sample.sequence != previous.sequence + 1
                or sample.elapsed - previous.elapsed > GAP_SECONDS
            ):
                lines.append([])
            lines[-1].append((sample.elapsed, value))
            previous = sample
        return lines
