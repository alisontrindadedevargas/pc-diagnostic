"""Only explicitly projected values belong in the immutable results."""

from dataclasses import dataclass
from enum import StrEnum


class Operation(StrEnum):
    COMPLETE = "Consulta concluída"
    PARTIAL = "Dados parciais"
    DENIED = "Permissão insuficiente"
    UNAVAILABLE = "Dispositivo indisponível"
    UNSUPPORTED = "Não suportado"
    TIMEOUT = "Tempo limite atingido"
    CANCELLED = "Cancelado"
    ABSENT = "Provedor ausente"
    INVALID = "Resposta inválida"


class Health(StrEnum):
    PASSED = "SMART aprovado"
    WARNING = "Atenção"
    CRITICAL = "Crítico"
    UNKNOWN = "Indeterminado"


@dataclass(frozen=True, slots=True)
class Device:
    name: str
    kind: str
    protocol: str

    @property
    def supported(self) -> bool:
        return (self.kind, self.protocol) in {
            ("ata", "ATA"),
            ("sat", "ATA"),
            ("nvme", "NVMe"),
        }


@dataclass(frozen=True, slots=True)
class Discovery:
    operation: Operation
    devices: tuple[Device, ...] = ()


@dataclass(frozen=True, slots=True)
class Attribute:
    identifier: int
    name: str | None
    value: int | None
    worst: int | None
    threshold: int | None
    raw: int | None
    failure: str | None


@dataclass(frozen=True, slots=True)
class Nvme:
    warning: int | None
    spare: int | None
    threshold: int | None
    used: int | None
    media_errors: int | None
    unsafe_shutdowns: int | None


@dataclass(frozen=True, slots=True)
class Reading:
    device: Device
    model: str | None
    firmware: str | None
    capacity: int | None
    passed: bool | None
    temperature: int | None
    hours: int | None
    cycles: int | None
    attributes: tuple[Attribute, ...] = ()
    nvme: Nvme | None = None


@dataclass(frozen=True, slots=True)
class Result:
    operation: Operation
    health: Health = Health.UNKNOWN
    reading: Reading | None = None
    notices: tuple[str, ...] = ()
