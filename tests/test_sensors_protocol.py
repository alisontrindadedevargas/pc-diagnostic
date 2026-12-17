"""Validate the wire format independently of the GUI."""

import json
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from pc_diagnostic.sensors.models import Category, Kind, Reading, Sample, Source, State
from pc_diagnostic.sensors.protocol import (
    EVENT_LIMIT,
    MAX_BUFFER,
    MAX_LINE,
    Receiver,
    decode,
    encode,
)

ITEM = Reading(1, Category.CPU, "Core 0", Kind.TEMPERATURE, 0, 80, 87)
FRAME = Sample(
    1, datetime(2026, 1, 1, tzinfo=UTC), 1, Source.LINUX, State.ACTIVE, (ITEM,)
)
LINE = encode(FRAME)


def test_roundtrip_and_fragmentation():
    assert decode(LINE) == FRAME
    receiver = Receiver(Source.LINUX)
    assert not list(receiver.feed(LINE[:-1]))
    assert list(receiver.feed(LINE[-1:])) == [FRAME]
    assert receiver.capacity == MAX_BUFFER


def test_event_budget():
    receiver = Receiver(Source.LINUX)
    frames = [replace(FRAME, sequence=i + 1, elapsed=i) for i in range(EVENT_LIMIT + 1)]
    assert list(receiver.feed(b"".join(map(encode, frames)))) == frames[:-1]
    assert receiver.pending and list(receiver.feed(b"")) == frames[-1:]


@pytest.mark.parametrize(
    "data",
    [
        LINE[:-1],
        LINE + LINE,
        b"\xff\n",
        b"null\n",
        b"{}\n",
        LINE.replace(b'"sequence":1', b'"sequence":1,"sequence":1'),
        b" " * MAX_LINE,
        b"{" * 1200 + b"\n",
        b" " * (MAX_BUFFER + 1),
    ],
)
def test_bad_wire(data):
    with pytest.raises(ValueError):
        decode(data)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("protocol", "pc-diagnostic.monitoring"),
        ("version", True),
        ("version", 2),
        ("sequence", 0),
        ("sequence", True),
        ("elapsed", -1),
        ("elapsed", float("inf")),
        ("collected_at", "2026-01-01T00:00:00"),
        ("source", "other"),
        ("state", "empty"),
        ("readings", []),
        ("readings", None),
        ("secret", "x"),
        ("identifier", "path"),
        ("identifier", True),
        ("identifier", 257),
        ("kind", "Power"),
        ("name", "<b>Host</b>"),
        ("name", None),
        ("category", "not-a-group"),
        ("value", True),
        ("value", float("nan")),
        ("value", None),
        ("value", -280),
        ("high", "99"),
        ("critical", False),
        ("unit", "K"),
    ],
)
def test_invalid_fields(key, value):
    doc = json.loads(LINE)
    target = doc["readings"][0] if key in doc["readings"][0] or key == "unit" else doc
    target[key] = value
    with pytest.raises(ValueError):
        decode(json.dumps(doc).encode() + b"\n")


@pytest.mark.parametrize(
    "chunk",
    [
        b"x" * MAX_LINE,
        b"x" * (MAX_BUFFER + 1),
        LINE + LINE,
        encode(replace(FRAME, sequence=2)),
        LINE + encode(replace(FRAME, sequence=2, elapsed=0)),
        LINE
        + encode(replace(FRAME, sequence=2, readings=(replace(ITEM, name="Core 1"),))),
    ],
)
def test_reject_invalid_streams(chunk):
    with pytest.raises(ValueError):
        list(Receiver(Source.LINUX).feed(chunk))


def test_no_reuse_after_disappearance_or_terminal():
    other = replace(FRAME, sequence=2, readings=(replace(ITEM, identifier=2),))
    with pytest.raises(ValueError):
        list(
            Receiver(Source.LINUX).feed(
                LINE + encode(other) + encode(replace(FRAME, sequence=3))
            )
        )
    terminal = replace(FRAME, state=State.UNAVAILABLE, readings=())
    receiver = Receiver(Source.LINUX)
    assert list(receiver.feed(encode(terminal))) == [terminal]
    assert receiver.terminal == State.UNAVAILABLE
    with pytest.raises(ValueError):
        list(receiver.feed(b"x"))
    with pytest.raises(ValueError):
        list(Receiver(Source.WINDOWS).feed(LINE))


def test_duplicate_and_unexpected_limits():
    with pytest.raises(ValueError):
        replace(FRAME, readings=(ITEM, ITEM))
    with pytest.raises(ValueError):
        replace(ITEM, kind=Kind.FAN)
    with pytest.raises(ValueError):
        replace(FRAME, source=Source.WINDOWS)
