"""Immutable samples and domain limits shared by collection and decoding."""

from dataclasses import dataclass, fields
from datetime import datetime, timedelta

MAX_INTEGER = 2**63 - 1


def valid(value, maximum, *, integer=False, minimum=0) -> bool:
    # Reject booleans, non-finite floats and oversized integers without coercion.
    return (type(value) is int or (not integer and type(value) is float)) and (
        minimum <= value <= maximum
    )


def valid_metric(name: str, value) -> bool:
    if name.endswith("_bytes"):
        return valid(
            value, MAX_INTEGER, integer=True, minimum=int(name == "total_bytes")
        )
    return valid(value, 1_000_000 if name == "frequency_mhz" else 100)


@dataclass(frozen=True, slots=True)
class Metrics:
    cpu_percent: float | None
    frequency_mhz: float | None
    total_bytes: int | None
    available_bytes: int | None
    memory_percent: float | None

    def __post_init__(self):
        for name in METRICS:
            value = getattr(self, name)
            if value is not None and not valid_metric(name, value):
                raise ValueError("Invalid measurement")
        if (
            self.total_bytes is not None
            and self.available_bytes is not None
            and self.available_bytes > self.total_bytes
        ):
            raise ValueError("Inconsistent capacity")


METRICS = tuple(item.name for item in fields(Metrics))


@dataclass(frozen=True, slots=True)
class Sample:
    sequence: int
    collected_at: datetime
    elapsed: float
    metrics: Metrics

    def __post_init__(self):
        if not (
            valid(self.sequence, MAX_INTEGER, integer=True, minimum=1)
            and valid(self.elapsed, 2**32 - 1)
            and isinstance(self.collected_at, datetime)
            and self.collected_at.utcoffset() == timedelta(0)
            and isinstance(self.metrics, Metrics)
        ):
            raise ValueError("Invalid sample")

    def check_after(self, previous: "Sample | None") -> None:
        if previous is not None and (
            self.sequence <= previous.sequence or self.elapsed < previous.elapsed
        ):
            raise ValueError("Out-of-order sample")
