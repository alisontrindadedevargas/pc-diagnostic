"""Bounded UTF-8 NDJSON transport, scoped to one isolated child."""

import json
from dataclasses import asdict
from datetime import datetime

from .models import METRICS, Metrics, Sample

PROTOCOL = "pc-diagnostic.monitoring"
VERSION = 1
MAX_LINE = 2048  # Includes LF.
MAX_BUFFER = 8192
EVENT_LIMIT = 8


def encode(sample: Sample) -> bytes:
    payload = {
        "protocol": PROTOCOL,
        "version": VERSION,
        "sequence": sample.sequence,
        "sample": {
            "collected_at": sample.collected_at.isoformat(),
            "elapsed": sample.elapsed,
            "metrics": asdict(sample.metrics),
        },
    }
    line = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode() + b"\n"
    if len(line) > MAX_LINE:
        raise ValueError("Oversized sample")
    return line


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate key")
    return obj


def _require(obj, keys):
    if not isinstance(obj, dict) or obj.keys() != set(keys):
        raise ValueError("Invalid fields")


def decode(line: bytes) -> Sample:
    if len(line) > MAX_LINE or not line.endswith(b"\n") or b"\n" in line[:-1]:
        raise ValueError("Invalid frame")
    try:
        obj = json.loads(line.decode("utf-8"), object_pairs_hook=_unique)
        _require(obj, ("protocol", "version", "sequence", "sample"))
        if (
            obj["protocol"] != PROTOCOL
            or type(obj["version"]) is not int
            or obj["version"] != VERSION
        ):
            raise ValueError("Invalid protocol")
        data = obj["sample"]
        _require(data, ("collected_at", "elapsed", "metrics"))
        _require(data["metrics"], METRICS)
        timestamp = datetime.fromisoformat(data["collected_at"])
        if timestamp.isoformat() != data["collected_at"]:
            raise ValueError("Invalid timestamp")
        return Sample(
            obj["sequence"], timestamp, data["elapsed"], Metrics(**data["metrics"])
        )
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise ValueError("Invalid monitoring message") from None


class Receiver:
    def __init__(self):
        self._buffer = bytearray()
        self._previous = None

    @property
    def capacity(self):
        return MAX_BUFFER - len(self._buffer)

    @property
    def pending(self):
        return b"\n" in self._buffer or len(self._buffer) >= MAX_LINE

    def feed(self, chunk: bytes):
        """Yield at most one event's budget. Feed empty bytes to resume."""
        if len(chunk) > self.capacity:
            raise ValueError("Buffer full")
        self._buffer.extend(chunk)
        for _ in range(EVENT_LIMIT):
            end = self._buffer.find(b"\n") + 1
            if not end:
                if len(self._buffer) >= MAX_LINE:
                    raise ValueError("Unterminated frame")
                break
            sample = decode(bytes(self._buffer[:end]))
            sample.check_after(self._previous)
            del self._buffer[:end]
            self._previous = sample
            yield sample
