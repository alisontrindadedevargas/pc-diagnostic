"""Provider-only identities. These records never enter the public protocol."""

from dataclasses import dataclass, field

from .models import Category, Kind, State, numeric


class ProviderError(Exception):
    def __init__(self, state: State):
        self.state = state
        super().__init__(state.value)


@dataclass(frozen=True, slots=True)
class Channel:
    key: tuple[str, ...] = field(repr=False)
    label: str = field(repr=False)
    category: Category
    kind: Kind
    value: float | None
    high: float | None = None
    critical: float | None = None


@dataclass(frozen=True, slots=True)
class Batch:
    channels: tuple[Channel, ...]
    partial: bool = False


def measurement(kind: Kind, value: object) -> float | None:
    if numeric(kind, value):
        return float(value)
    return None


def check_port(port: int) -> int:
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Invalid port")
    return port
