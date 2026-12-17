"""Immutable inventory snapshots independent of WMI and Qt."""

from dataclasses import astuple, dataclass
from datetime import datetime
from enum import StrEnum
from typing import Generic, TypeVar

MAX_ITEMS = 32


class Status(StrEnum):
    OK = "ok"
    PARTIAL = "partial"
    FAILED = "failed"
    UNSUPPORTED = "unsupported"
    MISSING = "dependency_missing"
    UNAVAILABLE = "unavailable"
    ABSENT = "absent"


@dataclass(frozen=True)
class Processor:
    name: str | None
    manufacturer: str | None
    cores: int | None
    logical: int | None
    socket: str | None
    max_mhz: int | None
    l2_kb: int | None
    l3_kb: int | None


@dataclass(frozen=True)
class Board:
    manufacturer: str | None
    product: str | None
    version: str | None


@dataclass(frozen=True)
class Bios:
    manufacturer: str | None
    version: str | None
    release_date: str | None


@dataclass(frozen=True)
class MemoryModule:
    capacity_bytes: int | None
    manufacturer: str | None
    part_number: str | None
    smbios_type: int | None
    configured_mhz: int | None
    slot: str | None


@dataclass(frozen=True)
class Graphics:
    name: str | None
    manufacturer: str | None
    driver_version: str | None


@dataclass(frozen=True)
class Battery:
    percent: float | None
    plugged: bool | None
    seconds: int | None


T = TypeVar("T")


@dataclass(frozen=True)
class Section(Generic[T]):
    status: Status
    items: tuple[T, ...] = ()


@dataclass(frozen=True)
class InventoryReport:
    collected_at: datetime
    processors: Section[Processor]
    boards: Section[Board]
    bios: Section[Bios]
    memory: Section[MemoryModule]
    graphics: Section[Graphics]
    battery: Section[Battery]

    @property
    def partial(self) -> bool:
        return any(
            getattr(self, key).status not in (Status.OK, Status.ABSENT)
            for key in GROUPS
        )


GROUPS = {
    "processors": Processor,
    "boards": Board,
    "bios": Bios,
    "memory": MemoryModule,
    "graphics": Graphics,
    "battery": Battery,
}


def measured(items: tuple[T, ...], *, incomplete: bool = False) -> Section[T]:
    if not items:
        return Section(Status.FAILED if incomplete else Status.UNAVAILABLE)
    for item in items:
        values = astuple(item)
        if isinstance(item, Battery) and item.plugged:
            values = values[:2]
        if None in values:
            incomplete = True
    return Section(Status.PARTIAL if incomplete else Status.OK, items)
