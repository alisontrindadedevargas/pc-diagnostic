"""Qt integration tests run disposable, synthetic Python children."""

import os
import shutil
import subprocess
import sys
import sysconfig
import venv
from dataclasses import replace
from pathlib import Path
from time import monotonic
from unittest.mock import patch

import pytest
from PySide6.QtCore import QProcess, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel

from pc_diagnostic.gui import controller, protocol
from pc_diagnostic.gui.controller import worker_command
from pc_diagnostic.gui.presentation import MISSING
from pc_diagnostic.gui.window import MainWindow
from pc_diagnostic.models import DiagnosticIssue, IssueKind, StorageVolume


def until(condition):
    deadline = monotonic() + 8
    while not condition():
        assert monotonic() < deadline, "Qt event did not arrive"
        QTest.qWait(10)


def child(monkeypatch, source):
    def command(include_storage):
        _, flags = worker_command(include_storage)
        return sys.executable, ["-I", "-c", source, flags[-1]]

    monkeypatch.setattr(controller, "worker_command", command)


@pytest.fixture
def window(app, monkeypatch):
    child(monkeypatch, "import time; time.sleep(30)")
    widget = MainWindow()
    widget.resize(1060, 800)
    widget.show()
    app.processEvents()
    yield widget
    widget.close()
    until(lambda: not widget.controller.active and not widget.isVisible())
    widget.deleteLater()
    app.processEvents()


def run(window, monkeypatch, report):
    # Use the production worker entry point with just the service replaced.
    source = f"""
import sys
from pc_diagnostic.gui import worker, protocol
def collect(*, skip_storage):
    assert "PySide6" not in sys.modules
    result = protocol.decode({protocol.encode(report)!r})
    assert skip_storage == result.storage_skipped
    return result
worker.run_diagnostic = collect
sys.exit(worker.main())
"""
    child(monkeypatch, source)
    window.include_storage.setChecked(not report.storage_skipped)
    window.action.click()
    until(lambda: not window.controller.active)
    assert window.timestamp.isVisible(), window.status.text()


def texts(widget):
    return [item.text() for item in widget.findChildren(QLabel)]


@pytest.mark.parametrize("include", [False, True])
def test_production_worker_command(include):
    # The window fixture replaces worker_command, so exercise the controller directly.
    runner = controller.Controller()
    with patch.object(QProcess, "start") as start:
        runner.start(include)
    option = "--include-storage" if include else "--skip-storage"
    start.assert_called_once_with(
        sys.executable, ["-I", "-m", "pc_diagnostic.gui.worker", option]
    )
    runner.deleteLater()


@pytest.fixture(scope="module")
def worker_python(tmp_path_factory):
    # Run the exact -m invocation without accessing hardware or changing the .venv.
    root = tmp_path_factory.mktemp("worker")
    venv.EnvBuilder(with_pip=False).create(root)
    paths = sysconfig.get_paths(
        scheme="venv", vars={"base": str(root), "platbase": str(root)}
    )
    package = Path(paths["purelib"]) / "pc_diagnostic"
    shutil.copytree(
        Path(controller.__file__).parents[1],
        package,
        ignore=shutil.ignore_patterns("__pycache__", "collectors", "cli"),
    )
    (package / "services" / "diagnostic.py").write_text(
        """
from datetime import UTC, datetime
from pc_diagnostic.models import DiagnosticReport

def run_diagnostic(*, skip_storage):
    return DiagnosticReport(
        datetime(2026, 1, 2, tzinfo=UTC), None, None, None,
        None if skip_storage else (), (), skip_storage
    )
""",
        encoding="utf-8",
    )
    return Path(paths["scripts"]) / Path(sys.executable).name


@pytest.mark.parametrize("source", ["cwd", "PYTHONPATH"])
@pytest.mark.parametrize("include", [False, True])
def test_worker_import_isolation(worker_python, tmp_path, source, include):
    shadow = tmp_path / "shadow"
    package = shadow / "pc_diagnostic"
    (package / "gui").mkdir(parents=True)
    (package / "__init__.py").touch()
    (package / "gui" / "__init__.py").touch()
    (package / "gui" / "worker.py").write_text("print('shadow')", encoding="utf-8")
    cwd = shadow if source == "cwd" else tmp_path
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
    if source == "PYTHONPATH":
        env["PYTHONPATH"] = str(shadow)

    def launch(args):
        return subprocess.run(
            [worker_python, *args],
            cwd=cwd,
            env=env,
            capture_output=True,
            check=True,
            timeout=15,
        ).stdout

    _, args = worker_command(include)
    # Negative control: prove that this synthetic package really shadows the worker.
    assert launch(args[1:]).strip() == b"shadow"
    payload = launch(args)
    report = protocol.decode(payload)
    assert report.collected_at.isoformat() == "2026-01-02T00:00:00+00:00"
    assert report.storage_skipped is not include
    assert report.storage == (() if include else None)
    assert protocol.encode(report) == payload


@pytest.mark.parametrize("mode", ["module", "script"])
def test_desktop_entry_point(mode):
    code = """
import runpy
import sys
from importlib.metadata import distribution
from PySide6.QtCore import QTimer
from pc_diagnostic.gui import theme
from pc_diagnostic.gui.window import MainWindow

configure = theme.configure
def auto_close(app):
    configure(app)
    def check_window():
        visible = any(isinstance(w, MainWindow) and w.isVisible()
                      for w in app.topLevelWidgets())
        app.exit(0 if visible and 'psutil' not in sys.modules else 1)
    QTimer.singleShot(0, check_window)
theme.configure = auto_close
if sys.argv[1] == 'module':
    runpy.run_module('pc_diagnostic.gui', run_name='__main__')
else:
    script = distribution('pc-diagnostic').entry_points['pc-diagnostic-gui']
    sys.exit(script.load()())
"""
    subprocess.run([sys.executable, "-I", "-c", code, mode], check=True, timeout=15)


def test_initial_layout_and_resize(window):
    assert not window.controller.active
    assert not window.include_storage.isChecked()
    assert not window.timestamp.isVisible()
    assert not window.busy.isVisible()
    assert "—" in texts(window.system)
    assert window.system.x() < window.cpu.x()
    window.resize(410, 540)
    until(lambda: window.cpu.y() > window.system.y())
    assert window.cpu.x() == window.system.x()
    assert window.scroll.horizontalScrollBar().maximum() == 0
    window.resize(1060, 800)
    until(lambda: window.system.x() < window.cpu.x())


def test_full_result(window, monkeypatch, sample_report):
    run(window, monkeypatch, sample_report)
    assert window.status.text() == "Diagnóstico concluído."
    assert "02/01/2026 às 03:04:05 UTC" in window.timestamp.text()
    assert "1 dia e 02:03:04" in texts(window.system)
    assert "CPU de teste" in texts(window.cpu)
    assert "3200,0 MHz" in texts(window.cpu)
    assert "12,5%" in texts(window.cpu)
    assert "16,00 GiB" in texts(window.memory)
    assert window.memory_usage.bar.value() == 375
    assert window.memory_usage.percent.text() == "37,5%"
    assert {"Volume 1 (C:)", "NTFS", "64,00 GiB", "192,00 GiB", "25%"} <= set(
        texts(window.storage[0])
    )
    assert not window.busy.isVisible()


def test_missing_and_zero(window, monkeypatch, sample_report):
    issue = DiagnosticIssue("memory", IssueKind.ACCESS_DENIED)
    report = replace(
        sample_report,
        cpu=replace(sample_report.cpu, usage_percent=0, frequency_mhz=None),
        memory=None,
        storage=None,
        storage_skipped=True,
        issues=(issue, issue),
    )
    run(window, monkeypatch, report)
    assert window.status.text() == "Resultado parcial."
    assert MISSING in texts(window.memory)
    assert not window.memory_usage.bar.isVisible()
    assert window.cpu_usage.bar.isVisible()
    assert window.cpu_usage.bar.value() == 0
    assert "0%" in texts(window.cpu)
    assert MISSING in texts(window.cpu)
    assert "acesso negado (2 vezes)" in window.details.text()
    assert "omitido" in " ".join(texts(window.storage[0]))


def test_multiple_volumes_then_omission(window, monkeypatch, sample_report):
    extra = StorageVolume("volume_2", "ext4")
    run(
        window,
        monkeypatch,
        replace(sample_report, storage=(*sample_report.storage, extra)),
    )
    assert "Volume 2" in texts(window.storage[1])
    assert MISSING in texts(window.storage[1])
    assert window.status.text() == "Resultado parcial."
    run(window, monkeypatch, replace(sample_report, storage=None, storage_skipped=True))
    assert window.status.text() == "Diagnóstico concluído."
    assert len(window.storage) == 1
    assert "omitido" in " ".join(texts(window.storage[0]))


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        ("print('private')", controller.INVALID),
        ("print('{')", controller.INVALID),
        ("raise RuntimeError('private')", controller.FAILED),
        ("print('x' * 300000)", controller.TOO_LARGE),
    ],
)
def test_child_failure(window, monkeypatch, source, reason):
    child(monkeypatch, source)
    window.action.click()
    until(lambda: not window.controller.active)
    assert window.status.text() == reason
    assert not window.timestamp.isVisible()
    assert window.action.isEnabled()


def test_storage_request_mismatch(window, monkeypatch, sample_report):
    payload = protocol.encode(sample_report)
    child(monkeypatch, f"import sys;sys.stdout.buffer.write({payload!r})")
    window.action.click()
    until(lambda: not window.controller.active)
    assert window.status.text() == controller.INVALID


def test_failed_start_keeps_previous_result(window, monkeypatch, sample_report):
    run(window, monkeypatch, sample_report)
    monkeypatch.setattr(
        controller, "worker_command", lambda _: ("missing-pc-diagnostic-python", [])
    )
    window.action.click()
    until(lambda: not window.controller.active)
    assert window.status.text() == controller.START_FAILED
    assert "Resultado anterior" in window.timestamp.text()
    assert "CPU de teste" in texts(window.cpu)


def test_timeout(window):
    window.controller.timeout_ms = 75
    window.action.click()
    until(lambda: not window.controller.active)
    assert window.status.text() == controller.TIMEOUT
    assert window.action.isEnabled()


def test_cancel_single_flight_and_old_callback(window):
    runner = window.controller
    window.action.click()
    first = runner._process
    assert runner.active and window.busy.isVisible()
    assert not window.include_storage.isEnabled()
    runner.start(True)
    assert runner._process is first
    QTest.keyClick(window, Qt.Key.Key_Escape)
    runner.start(True)
    assert runner._process is first
    until(lambda: not runner.active)
    assert window.status.text() == controller.CANCELLED
    window.action.click()
    runner._finish(first, 1, QProcess.ExitStatus.NormalExit)
    runner._stop(first, controller.TIMEOUT)
    assert runner.active and window.action.isEnabled()
    window.action.click()
    until(lambda: not runner.active)
    assert window.status.text() == controller.CANCELLED


def test_unexpected_exit(window):
    window.action.click()
    process = window.controller._process
    until(lambda: process.state() == QProcess.ProcessState.Running)
    process.kill()
    until(lambda: not window.controller.active)
    assert "inesperadamente" in window.status.text()


def test_close_during_diagnosis(window):
    window.action.click()
    assert not window.close()
    assert window.isVisible()
    until(lambda: not window.isVisible())
    assert not window.controller.active
