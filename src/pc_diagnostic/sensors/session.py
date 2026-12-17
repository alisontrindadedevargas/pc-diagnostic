"""Bounded per-session extrema. Gaps never become zero measurements."""

from dataclasses import dataclass, field

from pc_diagnostic.monitoring.session import Statistics

from .models import Reading, Sample, State


@dataclass(slots=True)
class Row:
    reading: Reading
    stats: Statistics = field(default_factory=Statistics)
    present: bool = True


class Session:
    def __init__(self):
        self.partial = False
        self.latest: Sample | None = None
        self.rows: dict[int, Row] = {}

    def add(self, sample: Sample) -> None:
        sample.check_after(self.latest)
        if sample.state.terminal:
            return
        self.partial |= sample.state == State.PARTIAL
        for row in self.rows.values():
            row.present = False
            row.stats.update(None)
        for reading in sample.readings:
            row = self.rows.setdefault(reading.identifier, Row(reading))
            row.reading = reading
            row.stats.update(reading.value)
            row.present = True
        self.partial |= any(not row.present for row in self.rows.values())
        self.latest = sample
