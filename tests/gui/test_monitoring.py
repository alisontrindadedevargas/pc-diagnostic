"""Asynchronous controller and rendering checks with disposable children."""

import sys
from datetime import UTC, datetime
from time import monotonic
from unittest.mock import patch

import pytest
from PySide6.QtCore import QProcess, Qt
from PySide6.QtTest import QTest

from pc_diagnostic.gui import controller
from pc_diagnostic.gui.window import MainWindow
from pc_diagnostic.monitoring.models import Metrics, Sample
from pc_diagnostic.monitoring.protocol import EVENT_LIMIT, MAX_BUFFER, encode

SLEEP = "import time; time.sleep(60)"


def line(index=1, cpu=0):
    return encode(
        Sample(
            index,
            datetime(2026, 1, 1, tzinfo=UTC),
            index,
            Metrics(cpu, None, 100, 0, 100),
        )
    )


def wait_for(condition):
    deadline = monotonic() + 12
    while not condition():
        assert monotonic() < deadline
        QTest.qWait(10)


def child(monkeypatch, data=b"", *, tail=SLEEP):
    code = f"import sys; sys.stdout.buffer.write({data!r}); sys.stdout.flush(); {tail}"
    monkeypatch.setattr(
        controller, "monitoring_command", lambda: (sys.executable, ["-I", "-c", code])
    )


@pytest.fixture
def window(app, monkeypatch):
    child(monkeypatch)
    widget = MainWindow()
    widget.resize(1060, 820)
    widget.show()
    widget.tabs.setCurrentIndex(2)
    app.processEvents()
    yield widget
    widget.close()
    wait_for(lambda: not widget.isVisible() and not widget.controller.active)
    widget.deleteLater()
    app.processEvents()


def test_production_command():
    runner = controller.Controller()
    with patch.object(QProcess, "start") as start:
        runner.start_monitoring()
    start.assert_called_once_with(
        sys.executable, ["-I", "-m", "pc_diagnostic.monitoring.worker"]
    )
    runner.deleteLater()


def test_no_auto_start_and_keyboard(window, app):
    page = window.monitoring
    assert window.tabs.tabText(2) == "Monitoramento"
    for tab in (0, 1, 2):
        window.tabs.setCurrentIndex(tab)
        assert not window.controller.active
    assert page.session.latest is None
    QTest.keyClick(page.action, Qt.Key.Key_Space)
    wait_for(lambda: "Aguardando" in page.status.text())
    assert page.action.text() == "Interromper monitoramento"
    window.activateWindow()
    app.processEvents()
    QTest.keyClick(page.action, Qt.Key.Key_Escape)
    wait_for(lambda: not window.controller.active)
    assert "encerrado" in page.status.text()


def test_multiple_events_and_resize(window, monkeypatch, app):
    data = b"".join(line(i) for i in range(1, EVENT_LIMIT + 4))
    child(monkeypatch, data)
    page = window.monitoring
    page.action.click()
    wait_for(lambda: len(page.session.history) == EVENT_LIMIT + 3)
    assert "parciais" in page.status.text()
    assert page.cpu.reading.text() == "0,0%"
    assert page.values["frequency_mhz"][0].text() == "Indisponível"
    assert page.values["available_bytes"][0].text() == "0,00 GiB"
    assert page.memory.reading.text() == "100,0%"
    assert "UTC" in page.timestamp.text()
    assert page.memory.y() == page.cpu.y()
    for width in (390, 460, 1060):
        window.resize(width, 600)
        app.processEvents()
        assert (page.memory.y() > page.cpu.y()) == (width < 800)
        assert page.horizontalScrollBar().maximum() == 0
        assert not page.grab().isNull()


@pytest.mark.parametrize("mode", ["diagnosis", "inventory", "monitor"])
def test_one_child_through_shutdown(window, monkeypatch, mode):
    runner = window.controller
    monkeypatch.setattr(
        controller, "worker_command", lambda _: controller.monitoring_command()
    )
    monkeypatch.setattr(controller, "inventory_command", controller.monitoring_command)
    starts = {
        "diagnosis": lambda: runner.start(False),
        "inventory": runner.start_inventory,
        "monitor": runner.start_monitoring,
    }
    starts[mode]()
    first = runner._process
    assert first is not None
    assert [window.tabs.isTabEnabled(i) for i in range(3)] == [
        k == mode for k in starts
    ]
    for stop in (False, True):
        if stop:
            runner.cancel()
        for launch in starts.values():
            launch()
            assert runner._process is first
    wait_for(lambda: not runner.active)
    assert all(window.tabs.isTabEnabled(i) for i in range(3))


@pytest.mark.parametrize("valid", [True, False])
def test_watchdogs_without_wall_clock_race(window, monkeypatch, valid):
    child(monkeypatch, (line() if valid else b"") + b"{")
    runner = window.controller
    page = window.monitoring
    runner.timeout_ms = 1  # Applies only to one-shot jobs.
    page.action.click()
    wait_for(lambda: runner._receiver.capacity == MAX_BUFFER - 1)
    assert runner._watchdog.isActive()
    assert runner._watchdog.interval() == (
        controller.INACTIVITY_MS if valid else controller.STARTUP_MS
    )
    assert bool(page.session.latest) == valid
    runner._watchdog.timeout.emit()
    assert not page.action.isEnabled()
    wait_for(lambda: not runner.active)
    assert page.status.text() == controller.SILENT
    assert ("Histórico" in page.timestamp.text()) == valid
    assert page.action.isEnabled()


@pytest.mark.parametrize(
    "payload",
    [b"private\n", b"x" * 9000, line()],
    ids=["malformed", "oversize", "repeated"],
)
def test_reject_invalid_or_excessive_output(window, monkeypatch, payload):
    child(monkeypatch, line() + payload)
    page = window.monitoring
    page.action.click()
    wait_for(lambda: not window.controller.active)
    assert page.status.text() in (controller.INVALID, controller.TOO_LARGE)
    assert "private" not in page.status.text()
    if len(payload) < MAX_BUFFER:
        assert page.session.latest.sequence == 1
        assert "Histórico" in page.timestamp.text()


def test_unexpected_exit_then_failed_start_and_reset(window, monkeypatch):
    page = window.monitoring
    child(monkeypatch, line(1, 33), tail="sys.exit(0)")
    page.action.click()
    wait_for(lambda: not window.controller.active)
    assert page.status.text() == controller.UNEXPECTED
    assert "Histórico" in page.timestamp.text()
    assert page.headers[0].text() == "Último"
    previous = page.session
    monkeypatch.setattr(
        controller, "monitoring_command", lambda: ("missing-monitor-python", [])
    )
    page.action.click()
    wait_for(lambda: not window.controller.active)
    assert "Não foi possível" in page.status.text()
    assert page.session is previous and page.cpu.reading.text() == "33,0%"
    child(monkeypatch, line(1, 5))
    page.action.click()
    wait_for(lambda: page.session is not previous)
    assert page.session.statistics["cpu_percent"].maximum == 5
    assert page.headers[0].text() == "Atual"
    page.action.click()
    wait_for(lambda: not window.controller.active)
    assert page.cpu.reading.text() == "5,0%"
    assert "Histórico" in page.timestamp.text()


def test_close_during_monitoring(window, monkeypatch):
    child(monkeypatch, line())
    window.monitoring.action.click()
    wait_for(lambda: window.monitoring.session.latest)
    assert not window.close()
    wait_for(lambda: not window.isVisible())
    assert not window.controller.active


def test_final_burst_and_operational_failure(window, monkeypatch):
    last = 3 * EVENT_LIMIT
    data = b"".join(line(i) for i in range(1, last + 1))
    assert len(data) <= MAX_BUFFER
    child(monkeypatch, data, tail="sys.exit(1)")
    page = window.monitoring
    page.action.click()
    wait_for(lambda: not window.controller.active)
    assert "Falha operacional" in page.status.text()
    assert "Histórico" in page.timestamp.text()
    assert page.session.latest.sequence == last


def test_other_panels_survive_monitoring(
    window, monkeypatch, sample_report, inventory_report
):
    window._completed(sample_report, "")
    window.inventory.completed(inventory_report, "")
    cpu = window.cpu.values["Modelo"]
    board = window.inventory.cards[1]
    original = (cpu.text(), window.timestamp.text(), window.inventory.timestamp.text())
    assert all(original)
    child(monkeypatch, line())
    window.monitoring.action.click()
    wait_for(lambda: window.monitoring.session.latest)
    window.controller.cancel()
    wait_for(lambda: not window.controller.active)
    assert board is window.inventory.cards[1]
    assert original == (
        cpu.text(),
        window.timestamp.text(),
        window.inventory.timestamp.text(),
    )


def test_cancel_before_child_started(window):
    runner = window.controller
    runner.started.connect(runner.cancel)
    runner.start_monitoring()
    wait_for(lambda: not runner.active)
    assert "encerrado" in window.monitoring.status.text()
    assert window.monitoring.session.latest is None
