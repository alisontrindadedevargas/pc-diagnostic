"""Strict versioned NDJSON. One bounded receiver per sensor subprocess."""

import json
from dataclasses import asdict
from datetime import datetime

from .models import MAX_READINGS, Category, Kind, Reading, Sample, Source, State

PROTOCOL = "pc-diagnostic.sensors"
VERSION = 1
MAX_LINE = 24 * 1024
MAX_BUFFER = 64 * 1024
EVENT_LIMIT = 4


def encode(sample: Sample) -> bytes:
    data = asdict(sample)
    data.update(
        protocol=PROTOCOL, version=VERSION, collected_at=sample.collected_at.isoformat()
    )
    line = json.dumps(data, allow_nan=False, separators=(",", ":")).encode() + b"\n"
    if len(line) > MAX_LINE:
        raise ValueError("Oversized frame")
    return line


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _reading(item) -> Reading:
    if not isinstance(item, dict) or item.keys() != Reading.__dataclass_fields__.keys():
        raise ValueError
    item["category"] = Category(item["category"])
    item["kind"] = Kind(item["kind"])
    return Reading(**item)


def decode(line: bytes) -> Sample:
    if len(line) > MAX_LINE or not line.endswith(b"\n") or b"\n" in line[:-1]:
        raise ValueError("Invalid frame")
    try:
        data = json.loads(line.decode("utf-8"), object_pairs_hook=_unique)
        if (
            not isinstance(data, dict)
            or data.keys()
            != Sample.__dataclass_fields__.keys() | {"protocol", "version"}
            or data.pop("protocol") != PROTOCOL
            or type(data["version"]) is not int
            or data.pop("version") != VERSION
            or not isinstance(data["readings"], list)
            or len(data["readings"]) > MAX_READINGS
        ):
            raise ValueError
        timestamp = datetime.fromisoformat(data["collected_at"])
        if timestamp.isoformat() != data["collected_at"]:
            raise ValueError
        return Sample(
            data["sequence"],
            timestamp,
            data["elapsed"],
            Source(data["source"]),
            State(data["state"]),
            tuple(map(_reading, data["readings"])),
        )
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise ValueError("Invalid sensor message") from None


class Receiver:
    def __init__(self, source: Source):
        self.source = source
        self._buffer = bytearray()
        self._previous = None
        self._seen = set()
        self.terminal = None

    @property
    def capacity(self):
        return MAX_BUFFER - len(self._buffer)

    @property
    def pending(self):
        return b"\n" in self._buffer or len(self._buffer) >= MAX_LINE

    def _accept(self, sample: Sample):
        previous = self._previous
        sample.check_after(previous)
        if sample.source != self.source or sample.sequence != (
            previous.sequence + 1 if previous else 1
        ):
            raise ValueError("Invalid stream")
        active = {x.identifier: x for x in previous.readings} if previous else {}
        for item in sample.readings:
            old = active.get(item.identifier)
            if item.identifier in self._seen and (
                not old
                or (item.category, item.name, item.kind)
                != (old.category, old.name, old.kind)
            ):
                raise ValueError("Reused identity")
            self._seen.add(item.identifier)
        self._previous = sample
        if sample.state.terminal:
            self.terminal = sample.state

    def feed(self, chunk: bytes):
        if len(chunk) > self.capacity or (self.terminal and chunk):
            raise ValueError("Unexpected data")
        self._buffer.extend(chunk)
        for _ in range(EVENT_LIMIT):
            end = self._buffer.find(b"\n") + 1
            if not end:
                if len(self._buffer) >= MAX_LINE:
                    raise ValueError("Unterminated frame")
                return
            sample = decode(bytes(self._buffer[:end]))
            del self._buffer[:end]
            self._accept(sample)
            if self.terminal and self._buffer:
                raise ValueError("Trailing data")
            yield sample
