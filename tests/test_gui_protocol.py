"""The child, transport, CLI and service remain usable without PySide6."""

import json
import subprocess
import sys
from dataclasses import replace

import pytest

from pc_diagnostic.gui import protocol
from pc_diagnostic.models import DiagnosticIssue, IssueKind


def test_optional_dependency_and_cli():
    code = """
import sys
sys.modules['PySide6'] = None
from pc_diagnostic.services.diagnostic import run_diagnostic
from pc_diagnostic.gui import worker, app
from pc_diagnostic.cli.main import main

assert app.main() == 1
assert 'psutil' not in sys.modules
try:
    main(['--help'])
except SystemExit as exc:
    assert exc.code == 0
else:
    raise AssertionError
assert 'pc_diagnostic.collectors' not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-I", "-X", "utf8", "-c", code],
        capture_output=True,
        check=True,
    )
    assert b"--skip-storage" in result.stdout
    assert b".[gui]" in result.stderr
    assert b"Traceback" not in result.stderr


def test_worker_does_not_leak_errors():
    code = """
import sys
from pc_diagnostic.gui import worker
assert 'PySide6' not in sys.modules
def fail(**kwargs):
    raise OSError('/private/path')
worker.run_diagnostic = fail
sys.exit(worker.main())
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, "--skip-storage"], capture_output=True
    )
    assert result.returncode == 1
    assert result.stderr == result.stdout == b""


def test_duplicate_version_rejected(sample_report):
    data = protocol.encode(sample_report)
    with pytest.raises(ValueError):
        protocol.decode(b'{"version":1,' + data[1:])


def test_round_trip(sample_report):
    actual = protocol.decode(protocol.encode(sample_report))
    assert actual == sample_report
    assert actual.storage[0].display_label == "C:"
    report = replace(
        sample_report,
        storage=None,
        storage_skipped=True,
        cpu=None,
        issues=(DiagnosticIssue("cpu", IssueKind.ACCESS_DENIED),),
    )
    assert protocol.decode(protocol.encode(report)) == report


def test_unexpected_model_text_is_not_transmitted(sample_report):
    cpu = replace(sample_report.cpu, model="/private/path")
    data = protocol.encode(replace(sample_report, cpu=cpu))
    assert b"private" not in data
    assert protocol.decode(data).cpu == replace(cpu, model=None)


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"\xff",
        b"{}",
        b'{"version":1, "version":1}',
        b"[" * 3000,
        b" " * (protocol.MAX_BYTES + 1),
    ],
)
def test_invalid_bytes(payload):
    with pytest.raises(ValueError):
        protocol.decode(payload)


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        ("version", True),
        ("version", 2),
        ("report.collected_at", "2026-01-01"),
        ("report.collected_at", "2026-01-01T00:00:00+03:00"),
        ("report.user", "private"),
        ("report.storage_skipped", True),
        ("report.storage_skipped", 0),
        ("report.cpu", {}),
        ("report.cpu.model", "C:\\private"),
        ("report.cpu.physical_cores", True),
        ("report.cpu.usage_percent", float("nan")),
        ("report.cpu.frequency_mhz", float("inf")),
        ("report.system.uptime_seconds", -1),
        ("report.memory.usage_percent", 101),
        ("report.memory.available_bytes", 100 * 1024**3),
        ("report.storage.0.display_label", "C:\\private"),
        ("report.storage.0.volume_id", "other"),
        ("report.storage.0.used_bytes", "12"),
        ("report.storage.0.usage_percent", -0.1),
        ("report.storage", [None] * (protocol.MAX_VOLUMES + 1)),
        ("report.issues", [{"field": "cpu", "kind": "other"}]),
        ("report.issues", [{"field": "/private", "kind": "unavailable"}]),
        ("report.issues", [None] * (protocol.MAX_ISSUES + 1)),
    ],
)
def test_bad_schema(sample_report, path, bad):
    message = json.loads(protocol.encode(sample_report))
    target = message
    *keys, field = path.split(".")
    for key in keys:
        target = target[int(key) if key.isdigit() else key]
    target[field] = bad
    with pytest.raises(ValueError):
        protocol.decode(json.dumps(message).encode())
