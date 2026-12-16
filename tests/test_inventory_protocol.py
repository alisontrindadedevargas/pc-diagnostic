import json
import subprocess
import sys

import pytest

from pc_diagnostic.gui import protocol as diagnostic
from pc_diagnostic.inventory import protocol, worker


def test_different_envelopes(inventory_report, sample_report):
    payload = protocol.encode(inventory_report)
    assert protocol.decode(payload) == inventory_report
    with pytest.raises(ValueError):
        diagnostic.decode(payload)
    with pytest.raises(ValueError):
        protocol.decode(diagnostic.encode(sample_report))


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"{",
        b"\xff",
        b'{"kind":"inventory","kind":"inventory"}',
        b"[" * 3000,
        b" " * (protocol.MAX_BYTES + 1),
    ],
)
def test_bad_payload(raw):
    with pytest.raises(ValueError):
        protocol.decode(raw)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("version", True),
        ("version", 2),
        ("kind", "diagnostic"),
        ("report.collected_at", "2020-01-01"),
        ("report.serial", "private"),
        ("report.memory.status", "absent"),
        ("report.battery.status", "dependency_missing"),
        ("report.battery.items.0.plugged", 1),
        ("report.battery.items.0.percent", 101),
        ("report.battery.items.0.seconds", -2),
        ("report.processors.items.0.cores", True),
        ("report.graphics.items.0.name", "C:\\private"),
        ("report.memory.items.0.capacity_bytes", "128"),
        ("report.memory.items.0.slot", "private"),
        ("report.bios.items.0.release_date", "1900-02-29"),
        ("report.memory.items", [{}] * 33),
        ("report.boards.items", []),
        ("report.boards.status", "unsupported"),
        ("report.battery.items.0.percent", float("inf")),
    ],
)
def test_schema(inventory_report, path, value):
    message = json.loads(protocol.encode(inventory_report))
    data = message
    *keys, field = path.split(".")
    for key in keys:
        data = data[int(key) if key.isdigit() else key]
    data[field] = value
    with pytest.raises(ValueError):
        protocol.decode(json.dumps(message).encode())


def test_worker_does_not_echo_private_errors(monkeypatch, capsys):
    def fail():
        raise OSError("private")

    monkeypatch.setattr(worker, "run_inventory", fail)
    monkeypatch.setattr(sys, "argv", ["worker"])
    assert worker.main() == 1
    captured = capsys.readouterr()
    assert not captured.out and not captured.err


def test_imports_are_lazy():
    code = """
import sys
from pc_diagnostic.inventory import worker
from pc_diagnostic.cli import main
assert not any(k in sys.modules for k in (
    'pythoncom','win32com','PySide6','psutil','pc_diagnostic.collectors'
))
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True, timeout=15)
