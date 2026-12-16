"""Immutable results of a single local diagnostic run."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


@dataclass(frozen=True)
class SystemInfo:
    name: str | None
    version: str | None
    architecture: str | None
    uptime_seconds: int | None


@dataclass(frozen=True)
class CpuInfo:
    model: str | None
    physical_cores: int | None
    logical_processors: int | None
    frequency_mhz: float | None
    usage_percent: float | None


@dataclass(frozen=True)
class MemoryInfo:
    total_bytes: int
    available_bytes: int
    usage_percent: float


@dataclass(frozen=True)
class StorageVolume:
    volume_id: str
    filesystem: str
    total_bytes: int | None = None
    used_bytes: int | None = None
    available_bytes: int | None = None
    usage_percent: float | None = None


class IssueKind(StrEnum):
    ACCESS_DENIED = "access_denied"
    UNAVAILABLE = "unavailable"
    OPERATIONAL_ERROR = "operational_error"


@dataclass(frozen=True)
class DiagnosticIssue:
    field: str
    kind: IssueKind

    @property
    def message(self) -> str:
        return {
            IssueKind.ACCESS_DENIED: "Access denied.",
            IssueKind.UNAVAILABLE: "Information unavailable.",
            IssueKind.OPERATIONAL_ERROR: "Could not complete the query.",
        }[self.kind]


@dataclass(frozen=True)
class DiagnosticReport:
    collected_at: datetime
    system: SystemInfo | None
    cpu: CpuInfo | None
    memory: MemoryInfo | None
    storage: tuple[StorageVolume, ...] | None
    issues: tuple[DiagnosticIssue, ...]
