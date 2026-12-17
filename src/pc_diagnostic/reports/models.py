"""Immutable projection shared by preview and output."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Topic(StrEnum):
    GENERAL = "Diagnóstico geral"
    INVENTORY = "Inventário de hardware"
    MONITORING = "Monitoramento"
    STORAGE = "Armazenamento"
    SENSORS = "Sensores"


@dataclass(frozen=True, slots=True)
class Table:
    title: str
    rows: tuple[tuple[str, ...], ...]
    headers: tuple[str, ...] = ("Indicador", "Resultado")


@dataclass(frozen=True, slots=True)
class Section:
    topic: Topic
    timestamp: datetime | None
    status: str
    tables: tuple[Table, ...]
    note: str
    critical: bool = False
    previous: bool = False
    last_attempt: str = ""


@dataclass(frozen=True, slots=True)
class Snapshot:
    generated_at: datetime
    sections: tuple[Section, ...]
