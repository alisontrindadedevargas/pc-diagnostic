"""QProcess lifecycle tests use isolated Python substitutes, never physical disks."""

import json
import sys
from time import monotonic
from unittest.mock import patch

import pytest
from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QTableWidget

from pc_diagnostic.gui import controller
from pc_diagnostic.gui.window import MainWindow
from pc_diagnostic.storage_health import commands
from pc_diagnostic.storage_health.models import Operation
from pc_diagnostic.storage_health.parser import MAX_BYTES


def wait(condition):
    end = monotonic() + 12
    while not condition():
        assert monotonic() < end
        QTest.qWait(10)


def child(source):
    return sys.executable, ["-I", "-c", source]


def reply(doc):
    code = doc["smartctl"]["exit_status"]
    return child(f"import sys; print({json.dumps(doc)!r}); sys.exit({code})")


@pytest.fixture
def window(app, monkeypatch, smart_data):
    def selected(path):
        if path != "demo":
            raise ValueError
        return "demo"

    monkeypatch.setattr(commands, "executable", selected)
    monkeypatch.setattr(commands, "scan_command", lambda _: reply(smart_data("scan")))
    monkeypatch.setattr(
        commands,
        "query_command",
        lambda _, catalog, index: reply(smart_data(catalog.devices[index].kind)),
    )
    w = MainWindow()
    w.resize(1060, 820)
    w.show()
    w.tabs.setCurrentIndex(3)
    app.processEvents()
    yield w
    w.close()
    wait(lambda: not w.controller.active and not w.isVisible())
    w.deleteLater()
    app.processEvents()


def discover(w):
    page = w.health
    page.select_provider("demo")
    assert not w.controller.active
    page.scan.click()
    wait(lambda: not w.controller.active)
    assert page.devices.count() == 2 and page.devices.currentIndex() == -1
    assert not page.query.isEnabled()
    page.devices.setCurrentIndex(0)
    assert not w.controller.active
    return page


def text(page):
    return [item.text() for item in page.findChildren(QLabel) if item.isVisible()]


def test_explicit_selection_and_current_scan(window):
    for tab in (0, 1, 2, 3):
        window.tabs.setCurrentIndex(tab)
        assert not window.controller.active
    page = window.health
    page.select_provider("bad")
    assert not page.scan.isEnabled() and "confiável" in page.status.text()
    discover(window)
    page.select_provider("demo")
    assert not page.query.isEnabled() and page.devices.count() == 0
    assert window.controller.start_storage(0) == Operation.UNSUPPORTED
    assert not window.controller.active


def test_direct_process_command(app, monkeypatch, smart_data):
    runner = controller.Controller()
    monkeypatch.setattr(commands, "executable", lambda _: sys.executable)
    runner.select_provider("demo")
    runner.discovery = controller.parser.discovery(
        json.dumps(smart_data("scan")).encode(), 0
    )
    with patch.object(QProcess, "start") as start:
        runner.start_storage(1)
    start.assert_called_once_with(
        sys.executable,
        ["-j", "-q", "noserial", "-i", "-H", "-A", "-d", "nvme", "/dev/nvme0"],
    )
    runner.deleteLater()


def test_both_layouts_and_history(window, app):
    p = discover(window)
    for index in (0, 1):
        p.devices.setCurrentIndex(index)
        if index:
            assert p.history.isVisible()
        p.query.click()
        wait(lambda: not window.controller.active)
        wait(lambda: "SMART aprovado" in text(p))
        assert not p.history.isVisible()
        if index:
            assert "7%" in text(p)
        else:
            assert p.findChild(QTableWidget).rowCount() == 6
        for width in (390, 1060):
            window.resize(width, 650)
            app.processEvents()
            assert p.horizontalScrollBar().maximum() == 0
            assert (p._cards[1].y() > p._cards[0].y()) == (width == 390)
            assert not window.grab().isNull()


def test_critical_partial_and_disconnection(window, monkeypatch, smart_data):
    p = discover(window)
    doc = smart_data("ata", 12)
    doc["smart_status"]["passed"] = False
    doc["serial_number"] = "PRIVATE"
    monkeypatch.setattr(commands, "query_command", lambda *_: reply(doc))
    p.query.click()
    wait(lambda: not window.controller.active)
    wait(lambda: "Crítico" in text(p))
    assert "Dados parciais" in p.status.text()
    assert "PRIVATE" not in str(text(p))
    doc = {"json_format_version": [1, 0], "smartctl": {"exit_status": 2}}
    p.query.click()
    wait(lambda: not window.controller.active)
    assert "indisponível" in p.status.text()
    assert "Crítico" in text(p) and p.history.isVisible()


@pytest.mark.parametrize("end", ["timeout", "cancel", "escape", "close"])
def test_shutdown_and_exclusion(window, monkeypatch, app, end):
    page = discover(window)
    runner = window.controller
    monkeypatch.setattr(
        commands, "query_command", lambda *_: child("import time;time.sleep(60)")
    )
    page.query.click()
    proc = runner._process
    wait(lambda: proc.state() == QProcess.ProcessState.Running)
    assert page.cancel.isVisible()
    assert [window.tabs.isTabEnabled(i) for i in range(4)] == [
        False,
        False,
        False,
        True,
    ]
    for launch in (
        lambda: runner.start(False),
        runner.start_monitoring,
        runner.start_inventory,
        runner.start_storage,
    ):
        launch()
        assert runner._process is proc
    timer = proc.findChild(QTimer)
    assert timer.interval() == 30_000
    if end == "timeout":
        timer.timeout.emit()
    elif end == "cancel":
        page.cancel.click()
    elif end == "escape":
        window.activateWindow()
        app.processEvents()
        QTest.keyClick(page.cancel, Qt.Key.Key_Escape)
    else:
        assert not window.close()
    runner.start_monitoring()
    assert runner._process is proc
    wait(lambda: not runner.active)
    if end == "close":
        wait(lambda: not window.isVisible())
    else:
        expected = "Tempo limite" if end == "timeout" else "Cancelado"
        assert expected in page.status.text()
        assert all(window.tabs.isTabEnabled(i) for i in range(4))


@pytest.mark.parametrize(
    "mode", ["worker_command", "inventory_command", "monitoring_command"]
)
def test_storage_excluded_during_other_operations(window, monkeypatch, mode):
    page = discover(window)
    runner = window.controller
    monkeypatch.setattr(
        controller, mode, lambda *_: child("import time;time.sleep(60)")
    )
    starts = {
        "worker_command": lambda: runner.start(False),
        "inventory_command": runner.start_inventory,
        "monitoring_command": runner.start_monitoring,
    }
    starts[mode]()
    first = runner._process
    assert not window.tabs.isTabEnabled(3)
    runner.start_storage()
    runner.start_storage(0)
    assert runner._process is first and not runner.storage_health
    runner.cancel()
    wait(lambda: not runner.active)
    assert page.devices.count() == 2


@pytest.mark.parametrize("mode", ["missing", "invalid", "overflow"])
def test_safe_failure(window, monkeypatch, mode, tmp_path):
    page = discover(window)
    command = {
        "missing": (str(tmp_path / "absent.exe"), []),
        "invalid": child(
            "import sys;print('private',file=sys.stderr);print('private')"
        ),
        "overflow": child(f"print('x'*{MAX_BYTES + 1})"),
    }[mode]
    monkeypatch.setattr(commands, "query_command", lambda *_: command)
    page.query.click()
    wait(lambda: not window.controller.active)
    assert "private" not in str(text(page))
    if mode == "missing":
        assert "Provedor ausente" in page.status.text()
        assert not page.scan.isEnabled()
    else:
        assert "Resposta inválida" in page.status.text()
