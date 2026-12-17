"""Immutable, bounded projection. Only controlled names cross the worker boundary."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

MAX_READINGS = 64
MAX_IDENTITIES = 256


class Source(StrEnum):
    LINUX = "psutil"
    WINDOWS = "LibreHardwareMonitor"


class Kind(StrEnum):
    TEMPERATURE = "Temperature"
    FAN = "Fan"
    VOLTAGE = "Voltage"
    POWER = "Power"

    @property
    def unit(self) -> str:
        return {
            Kind.TEMPERATURE: "°C",
            Kind.FAN: "RPM",
            Kind.VOLTAGE: "V",
            Kind.POWER: "W",
        }[self]


class Category(StrEnum):
    CPU = "CPU"
    GPU = "GPU"
    BOARD = "Placa-mãe"
    MEMORY = "Memória"
    STORAGE = "Armazenamento"
    COOLING = "Refrigeração"
    OTHER = "Outros"


class State(StrEnum):
    ACTIVE = "active"
    PARTIAL = "partial"
    EMPTY = "empty"
    UNAVAILABLE = "unavailable"
    AUTH = "authentication"
    INVALID = "invalid"
    TIMEOUT = "timeout"
    LIMIT = "limit"

    @property
    def terminal(self) -> bool:
        return self not in (State.ACTIVE, State.PARTIAL)


_NAMES = re.compile(
    r"(?:CPU|GPU|Core|Package|CPU Package|CPU Core|GPU Core|GPU Hot Spot|"
    r"GPU Memory|GPU Memory Junction|CPU Cores|CPU Total|CPU Fan|GPU Fan|"
    r"System|Chassis|Motherboard|Chipset|VRM|PCH|Fan|Pump|CPU VCore|Vcore|"
    r"Package id|Tctl|Tdie|Tccd|Composite|Sensor|temp|fan|edge|junction|mem|"
    r"Voltage|Temperature|Power)(?: ?#?[0-9]{1,3})?"
)


def display_name(text: str) -> str:
    return text if _NAMES.fullmatch(text) else "Sensor"


def numeric(kind: Kind, value: object) -> bool:
    # Transport domains, never alert thresholds. Negative rails are possible.
    low, high = {
        Kind.TEMPERATURE: (-273.15, 1000),
        Kind.FAN: (0, 1_000_000),
        Kind.VOLTAGE: (-10_000, 10_000),
        Kind.POWER: (0, 10_000_000),
    }[kind]
    return type(value) in (int, float) and low <= value <= high


@dataclass(frozen=True, slots=True)
class Reading:
    identifier: int
    category: Category
    name: str
    kind: Kind
    value: float | None
    high: float | None = None
    critical: float | None = None

    def __post_init__(self):
        if not (
            type(self.identifier) is int
            and 1 <= self.identifier <= MAX_IDENTITIES
            and isinstance(self.category, Category)
            and isinstance(self.kind, Kind)
            and isinstance(self.name, str)
            and self.name == display_name(self.name)
        ):
            raise ValueError("Invalid identity")
        if any(
            x is not None and not numeric(self.kind, x)
            for x in (self.value, self.high, self.critical)
        ):
            raise ValueError("Invalid measurement")
        if self.kind != Kind.TEMPERATURE and (self.high, self.critical) != (None, None):
            raise ValueError("Invalid limits")

    @property
    def unit(self) -> str:
        return self.kind.unit


@dataclass(frozen=True, slots=True)
class Sample:
    sequence: int
    collected_at: datetime
    elapsed: float
    source: Source
    state: State
    readings: tuple[Reading, ...]

    def __post_init__(self):
        if not (
            type(self.sequence) is int
            and 0 < self.sequence < 2**63
            and isinstance(self.collected_at, datetime)
            and self.collected_at.utcoffset() == timedelta(0)
            and type(self.elapsed) in (float, int)
            and 0 <= self.elapsed < 2**32
            and isinstance(self.source, Source)
            and isinstance(self.state, State)
            and type(self.readings) is tuple
            and len(self.readings) <= MAX_READINGS
            and all(isinstance(x, Reading) for x in self.readings)
            and len({x.identifier for x in self.readings}) == len(self.readings)
            and bool(self.readings) != self.state.terminal
        ):
            raise ValueError("Invalid sample")
        for item in self.readings:
            if self.state == State.ACTIVE and item.value is None:
                raise ValueError("Incomplete reading")
            if self.source == Source.LINUX and item.kind not in (
                Kind.FAN,
                Kind.TEMPERATURE,
            ):
                raise ValueError("Unknown measurement")
            if self.source == Source.WINDOWS and (item.high, item.critical) != (
                None,
                None,
            ):
                raise ValueError("Unsupported limits")

    def check_after(self, previous: "Sample | None") -> None:
        if previous and (
            self.sequence <= previous.sequence
            or self.elapsed < previous.elapsed
            or previous.source != self.source
            or previous.state.terminal
        ):
            raise ValueError("Invalid sample order")
