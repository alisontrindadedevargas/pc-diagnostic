import sys
from dataclasses import replace
from time import monotonic
from unittest.mock import patch

import pytest
from PySide6.QtCore import QProcess
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel

from pc_diagnostic.gui import controller
from pc_diagnostic.gui.window import MainWindow
from pc_diagnostic.inventory.models import Section, Status
from pc_diagnostic.inventory.protocol import encode


def wait_until(condition):
    deadline = monotonic() + 10
    while not condition():
        assert monotonic() < deadline
        QTest.qWait(10)


def child(monkeypatch, source):
    monkeypatch.setattr(
        controller, "inventory_command", lambda: (sys.executable, ["-I", "-c", source])
    )


@pytest.fixture
def window(app, monkeypatch):
    child(monkeypatch, "import time; time.sleep(25)")
    widget = MainWindow()
    widget.resize(1000, 700)
    widget.show()
    widget.tabs.setCurrentIndex(1)
    app.processEvents()
    yield widget
    widget.close()
    wait_until(lambda: not widget.controller.active and not widget.isVisible())
    widget.deleteLater()


def test_inventory_command():
    runner = controller.Controller()
    with patch.object(QProcess, "start") as start:
        runner.start_inventory()
    start.assert_called_once_with(
        sys.executable, ["-I", "-m", "pc_diagnostic.inventory.worker"]
    )
    runner.deleteLater()


def test_inventory_navigation(window):
    assert not window.controller.active
    assert "ainda não" in window.inventory.status.text()
    window.tabs.setCurrentIndex(0)
    window.tabs.setCurrentIndex(1)
    assert not window.controller.active
    window.resize(410, 550)
    wait_until(lambda: window.inventory.cards[1].y() > window.inventory.cards[0].y())
    assert window.inventory.horizontalScrollBar().maximum() == 0


def render(window, monkeypatch, report):
    child(
        monkeypatch,
        f"""
import sys
from pc_diagnostic.inventory import worker,protocol
assert "PySide6" not in sys.modules
worker.run_inventory=lambda:protocol.decode({encode(report)!r})
sys.exit(worker.main())
""",
    )
    window.inventory.action.click()
    wait_until(lambda: not window.controller.active)
    assert window.inventory.timestamp.isVisible(), window.inventory.status.text()


def test_inventory_and_previous_result(window, monkeypatch, inventory_report):
    render(window, monkeypatch, inventory_report)
    panel = window.inventory
    assert panel.status.text() == "Inventário completo."
    assert "DDR5" in [w.text() for w in panel.findChildren(QLabel)]
    child(monkeypatch, "print('private')")
    panel.action.click()
    wait_until(lambda: not window.controller.active)
    assert panel.status.text() == controller.INVALID
    assert "Resultado anterior" in panel.timestamp.text()
    assert "Placa Aurora" in [w.text() for w in panel.findChildren(QLabel)]


def test_memory_note_in_each_card(window, monkeypatch, inventory_report):
    module = inventory_report.memory.items[0]
    modules = (module, replace(module, configured_mhz=4800, slot="DIMM_B1"))
    report = replace(inventory_report, memory=Section(Status.OK, modules))
    render(window, monkeypatch, report)
    cards = [
        card
        for card in window.inventory.cards
        if card.accessibleName().startswith("Módulos de memória")
    ]
    assert len(cards) == 2
    for card, speed in zip(cards, ("5200", "4800"), strict=True):
        assert card.values["Velocidade informada pelo WMI"].text() == speed
        note = card.body.itemAt(card.body.count() - 1).widget()
        wait_until(note.isVisible)
        assert note.wordWrap()
        assert "ConfiguredClockSpeed" in note.text()
        assert "não confirma o clock físico" in note.text()
    window.resize(410, 550)
    wait_until(lambda: cards[0].x() == cards[1].x())
    assert window.inventory.horizontalScrollBar().maximum() == 0


def test_partial_and_multiple_devices(window, monkeypatch, inventory_report):
    report = replace(
        inventory_report,
        boards=Section(Status.MISSING),
        graphics=Section(Status.OK, inventory_report.graphics.items * 2),
    )
    render(window, monkeypatch, report)
    assert "Inventário parcial" in window.inventory.status.text()
    assert "inventory" in window.inventory.status.text()
    assert len(window.inventory.cards) == 7


def test_cross_mode_guard_and_cancellation(window, monkeypatch):
    panel = window.inventory
    panel.action.click()
    first = window.controller._process
    assert window.controller.inventory and panel.busy.isVisible()
    assert not window.tabs.isTabEnabled(0)
    window.controller.start(False)
    assert window.controller._process is first
    panel.action.click()
    wait_until(lambda: not window.controller.active)
    assert panel.status.text() == "Consulta cancelada."
    assert window.tabs.isTabEnabled(0)
    window.tabs.setCurrentIndex(0)
    monkeypatch.setattr(
        controller, "worker_command", lambda _: controller.inventory_command()
    )
    window.action.click()
    second = window.controller._process
    window.controller.start_inventory()
    assert second is window.controller._process
    assert not window.controller.inventory
    window.controller.cancel()
    wait_until(lambda: not window.controller.active)


def test_timeout(window):
    window.controller.timeout_ms = 75
    window.inventory.action.click()
    wait_until(lambda: not window.controller.active)
    assert window.inventory.status.text() == controller.TIMEOUT
    assert window.tabs.isTabEnabled(0)


def test_close(window):
    window.inventory.action.click()
    assert not window.close()
    wait_until(lambda: not window.isVisible())
    assert not window.controller.active
