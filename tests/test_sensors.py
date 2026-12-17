"""Session, scheduling and worker boundary tests."""

import subprocess
import sys
from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from pc_diagnostic.sensors import librehardwaremonitor, linux, worker
from pc_diagnostic.sensors.collector import Registry, samples
from pc_diagnostic.sensors.models import (
    MAX_IDENTITIES,
    MAX_READINGS,
    Category,
    Kind,
    Source,
    State,
)
from pc_diagnostic.sensors.protocol import decode
from pc_diagnostic.sensors.providers import Batch, Channel, ProviderError
from pc_diagnostic.sensors.session import Session

CPU = Channel(("private",), "CPU Core", Category.CPU, Kind.TEMPERATURE, 44, 72, 90)
GPU = Channel(("gpu",), "GPU Core", Category.GPU, Kind.TEMPERATURE, 60)


def test_session_gaps_and_replacement():
    batches = iter(
        [
            Batch((CPU, GPU)),
            Batch((replace(CPU, value=0),)),
            Batch((replace(CPU, value=None), GPU)),
            Batch((replace(CPU, label="Package"),)),
            Batch(()),
        ]
    )
    clock = SimpleNamespace(monotonic=lambda: 0, sleep=lambda _: None)
    stream = samples(Source.LINUX, lambda: next(batches), clock)
    session = Session()
    session.add(next(stream))
    session.add(next(stream))
    assert session.rows[1].stats.current == 0
    assert not session.rows[2].present and session.rows[2].stats.current is None
    assert session.rows[2].stats.maximum == 60
    session.add(next(stream))
    assert session.rows[1].stats.minimum == 0 and session.rows[1].stats.maximum == 44
    assert session.rows[1].stats.current is None
    assert session.rows[3].present and not session.rows[2].present
    session.add(next(stream))
    assert session.rows[4].stats.minimum == 44
    latest = session.latest
    end = next(stream)
    assert end.state == State.UNAVAILABLE
    session.add(end)
    assert session.latest is latest
    assert list(stream) == []
    assert not Session().rows


def test_empty_on_first_query():
    assert Registry().project(Batch(())) == (State.EMPTY, ())


def test_frozen_and_anonymous():
    frame = next(samples(Source.LINUX, lambda: Batch((CPU,))))
    assert "private" not in repr(frame) + repr(CPU)
    with pytest.raises(FrozenInstanceError):
        frame.sequence = 7
    with pytest.raises(FrozenInstanceError):
        frame.readings[0].value = 12


def test_limits():
    registry = Registry()
    with pytest.raises(ProviderError) as exc:
        registry.project(
            Batch(tuple(replace(CPU, key=(str(i),)) for i in range(MAX_READINGS + 1)))
        )
    assert exc.value.state == State.LIMIT
    registry = Registry()
    for i in range(MAX_IDENTITIES):
        registry.project(Batch((replace(CPU, key=(str(i),)),)))
    with pytest.raises(ProviderError):
        registry.project(Batch((CPU,)))


def test_cadence_and_terminal_no_recovery():
    clock = SimpleNamespace(now=0)
    sleeps = []

    def sleep(delay):
        sleeps.append(delay)
        clock.now += delay

    clock.sleep = sleep
    clock.monotonic = lambda: clock.now
    query = Mock(
        side_effect=[Batch((CPU,)), Batch((CPU,)), ProviderError(State.TIMEOUT)]
    )
    stream = samples(Source.LINUX, query, clock)
    assert next(stream).elapsed == 0
    clock.now += 0.5
    assert next(stream).elapsed == 2
    clock.now += 5
    last = next(stream)
    assert last.state == State.TIMEOUT and last.elapsed == 9
    assert list(stream) == [] and sleeps == [1.5, 2.0]


def test_import_isolated_no_provider():
    script = """
import sys,socket
def block(event,args):
    if event in ('socket.connect','socket.bind','subprocess.Popen'):
        raise AssertionError
sys.addaudithook(block)
import pc_diagnostic.sensors.worker
assert not any(name.startswith('PySide') for name in sys.modules)
assert 'psutil' not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", script],
        capture_output=True,
        timeout=10,
        check=True,
    )
    assert not result.stdout and not result.stderr


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--port", "8085"],
        ["--loopback-confirmed"],
        ["--loopback-confirmed", "--port", "http://localhost"],
        ["--port", "1", "--other"],
    ],
)
def test_windows_worker_requires_confirmation(monkeypatch, args):
    forbidden = Mock(side_effect=AssertionError)
    monkeypatch.setattr(librehardwaremonitor, "collect", forbidden)
    monkeypatch.setattr(
        worker, "sys", SimpleNamespace(argv=["worker", *args], platform="win32")
    )
    assert worker.main() == 2
    forbidden.assert_not_called()


@pytest.mark.parametrize("windows", [True, False])
def test_worker_flushes_only_protocol(monkeypatch, windows):
    method = Mock(side_effect=ProviderError(State.UNAVAILABLE))
    monkeypatch.setattr(librehardwaremonitor if windows else linux, "collect", method)
    args = ["--loopback-confirmed", "--port", "8085"] if windows else []
    stdout = Mock()
    monkeypatch.setattr(
        worker,
        "sys",
        SimpleNamespace(
            argv=["worker", *args],
            platform="win32" if windows else "linux",
            stdout=stdout,
        ),
    )
    assert worker.main() == 0
    method.assert_called_once_with(*([8085] if windows else []))
    stdout.buffer.write.assert_called_once()
    stdout.buffer.flush.assert_called_once()
    frame = decode(stdout.buffer.write.call_args.args[0])
    assert frame.state == State.UNAVAILABLE
    assert frame.source == (Source.WINDOWS if windows else Source.LINUX)
