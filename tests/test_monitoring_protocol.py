"""Wire-level checks, including isolated execution with a synthetic source."""

import json
import os
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from pc_diagnostic.monitoring.models import Metrics, Sample
from pc_diagnostic.monitoring.protocol import (
    EVENT_LIMIT,
    MAX_BUFFER,
    MAX_LINE,
    Receiver,
    decode,
    encode,
)

SAMPLE = Sample(1, datetime(2026, 1, 1, tzinfo=UTC), 1.0, Metrics(0, None, 123, 0, 100))
LINE = encode(SAMPLE)


def test_round_trip_and_fragmentation():
    assert LINE.endswith(b"\n")
    assert decode(LINE) == SAMPLE
    receiver = Receiver()
    for byte in LINE[:-1]:
        assert not list(receiver.feed(bytes([byte])))
    second = replace(SAMPLE, sequence=2)
    assert list(receiver.feed(b"\n" + encode(second) + b"{")) == [SAMPLE, second]
    assert receiver.capacity == MAX_BUFFER - 1


def test_budget_and_buffer():
    receiver = Receiver()
    burst = b"".join(
        encode(replace(SAMPLE, sequence=i)) for i in range(1, EVENT_LIMIT + 3)
    )
    assert len(list(receiver.feed(burst))) == EVENT_LIMIT
    assert receiver.pending
    assert [s.sequence for s in receiver.feed(b"")] == [
        EVENT_LIMIT + 1,
        EVENT_LIMIT + 2,
    ]
    assert not receiver.pending
    assert receiver.capacity == MAX_BUFFER
    with pytest.raises(ValueError):
        list(receiver.feed(b"x" * (MAX_BUFFER + 1)))
    assert receiver.capacity == MAX_BUFFER


def test_split_oversize_and_exact_boundary():
    receiver = Receiver()
    assert not list(receiver.feed(b" " * (MAX_LINE - 1)))
    with pytest.raises(ValueError):
        list(receiver.feed(b" "))
    assert decode(LINE.rjust(MAX_LINE)) == SAMPLE
    with pytest.raises(ValueError):
        decode(LINE.rjust(MAX_LINE + 1))


@pytest.mark.parametrize(
    "line",
    [
        b"\n",
        b"\xff\n",
        b"null\n",
        b"[]\n",
        b"{}\n",
        LINE[:-1],
        LINE + LINE,
        LINE.replace(b"{", b'{"version":1,', 1),
        b"[" * 1020 + b"]" * 1020 + b"\n",
    ],
)
def test_bad_frame(line):
    with pytest.raises(ValueError):
        decode(line)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("protocol", "other"),
        ("version", True),
        ("version", 1.0),
        ("version", 2),
        ("sequence", "1"),
        ("sequence", False),
        ("sequence", 0),
        ("sample", []),
        ("sample.elapsed", -1),
        ("sample.elapsed", True),
        ("sample.elapsed", float("inf")),
        ("sample.collected_at", "2026-01-01"),
        ("sample.collected_at", 23),
        ("sample.collected_at", "2026-01-01T00:00:00+02:00"),
        ("sample.metrics", None),
        ("sample.metrics.cpu_percent", float("nan")),
        ("sample.metrics.frequency_mhz", "nominal"),
        ("sample.metrics.memory_percent", 101),
        ("sample.metrics.available_bytes", 124),
        ("sample.metrics.total_bytes", True),
        ("extra", 0),
        ("sample.extra", 0),
        ("sample.metrics.extra", 0),
    ],
)
def test_invalid_payload(field, value):
    obj = json.loads(LINE)
    target = obj
    *names, key = field.split(".")
    for name in names:
        target = target[name]
    target[key] = value
    with pytest.raises(ValueError):
        decode(json.dumps(obj).encode() + b"\n")


@pytest.mark.parametrize(
    "field", ["protocol", "sequence", "sample", "metrics", "frequency_mhz"]
)
def test_required_even_when_nullable(field):
    obj = json.loads(LINE)
    for target in [obj, obj["sample"], obj["sample"]["metrics"]]:
        if field in target:
            del target[field]
            break
    with pytest.raises(ValueError):
        decode(json.dumps(obj).encode() + b"\n")


@pytest.mark.parametrize(("seq", "elapsed"), [(3, 2), (2, 2), (4, 0.5)])
def test_replay_regression(seq, elapsed):
    receiver = Receiver()
    assert list(receiver.feed(encode(replace(SAMPLE, sequence=3))))
    with pytest.raises(ValueError):
        list(receiver.feed(encode(replace(SAMPLE, sequence=seq, elapsed=elapsed))))


def test_worker_isolated_no_qt_and_safe_failure(tmp_path):
    package = tmp_path / "pc_diagnostic"
    package.mkdir()
    (package / "__init__.py").write_text(
        "raise RuntimeError('shadow')", encoding="utf-8"
    )
    script = f"""
import sys
from pc_diagnostic.monitoring import worker
from pc_diagnostic.monitoring.protocol import decode
def synthetic():
    yield decode({LINE!r})
    yield decode({encode(replace(SAMPLE, sequence=2))!r})
    raise OSError("private")
assert sys.flags.isolated and 'PySide6' not in sys.modules
worker.samples = synthetic
sys.exit(worker.main())
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", script],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(tmp_path)},
        capture_output=True,
        timeout=20,
    )
    assert result.returncode == 1 and not result.stderr
    assert list(Receiver().feed(result.stdout)) == [SAMPLE, replace(SAMPLE, sequence=2)]
