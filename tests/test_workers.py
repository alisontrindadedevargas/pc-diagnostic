"""Dispatch tests never run a real collector."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from pc_diagnostic import _workers
from pc_diagnostic.gui import worker as diagnostic
from pc_diagnostic.inventory import worker as inventory
from pc_diagnostic.monitoring import worker as monitoring
from pc_diagnostic.sensors import worker as sensors


@pytest.mark.parametrize("worker", list(_workers.Worker))
def test_launch_modes(monkeypatch, tmp_path, worker):
    app = tmp_path / "Máquina de teste" / "PCDiagnostic.exe"
    runtime = SimpleNamespace(executable=str(app))
    monkeypatch.setattr(_workers, "sys", runtime)
    program, args = worker.command("option")
    assert program == str(app)
    assert args == ["-I", "-m", worker.value, "option"]
    runtime.frozen = True
    program, args = worker.command("option")
    assert program == str(app.with_name("PCDiagnosticWorker.exe"))
    assert args == [worker.name.lower(), "option"]


@pytest.fixture
def runtime(monkeypatch):
    stub = SimpleNamespace(platform="win32", argv=["PCDiagnosticWorker.exe"])
    monkeypatch.setattr(_workers, "sys", stub)
    return stub


@pytest.mark.parametrize(
    ("args", "module"),
    [
        (["diagnostic", "--include-storage"], diagnostic),
        (["diagnostic", "--skip-storage"], diagnostic),
        (["inventory"], inventory),
        (["monitoring"], monitoring),
        (["sensors", "--loopback-confirmed", "--port", "65535"], sensors),
    ],
)
def test_dispatch(monkeypatch, runtime, args, module):
    runtime.argv.extend(args)
    old = runtime.argv
    seen = []

    def run():
        seen.append(runtime.argv.copy())
        return 0

    monkeypatch.setattr(module, "main", run)
    assert _workers.main() == 0
    assert seen == [[old[0], *args[1:]]]
    assert runtime.argv is old


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["-c", "print(1)"],
        ["-m", "os"],
        ["gui"],
        ["smartctl.exe"],
        ["diagnostic"],
        ["diagnostic", "--skip-storage", "extra"],
        ["monitoring", "--port"],
        ["inventory", "extra"],
        ["sensors"],
        ["sensors", "--port", "8085"],
        ["sensors", "--loopback-confirmed", "--port", "0"],
        ["sensors", "--loopback-confirmed", "--port", "65536"],
        ["sensors", "--loopback-confirmed", "--port", "８０８５"],
        ["sensors", "--loopback-confirmed", "--port", "8085", "extra"],
    ],
)
def test_unknown_arguments_never_collect(runtime, monkeypatch, args):
    blocked = Mock(side_effect=AssertionError)
    for module in (diagnostic, inventory, monitoring, sensors):
        monkeypatch.setattr(module, "main", blocked)
    runtime.argv.extend(args)
    assert _workers.main() == 2
    blocked.assert_not_called()


def test_worker_exception_is_private(runtime, monkeypatch, capsys):
    runtime.argv.append("monitoring")
    monkeypatch.setattr(monitoring, "main", Mock(side_effect=RuntimeError("private")))
    assert _workers.main() == 1
    assert capsys.readouterr() == ("", "")
