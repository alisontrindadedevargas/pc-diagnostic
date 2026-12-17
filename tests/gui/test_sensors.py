"""Qt lifecycle with synthetic children. No local HTTP or real device reads."""

import sys
from datetime import UTC, datetime
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PySide6.QtCore import QProcess
from PySide6.QtTest import QTest

from pc_diagnostic.gui import controller
from pc_diagnostic.gui.window import MainWindow
from pc_diagnostic.sensors.models import Category, Kind, Reading, Sample, Source, State
from pc_diagnostic.sensors.protocol import encode

SLEEP = "import time; time.sleep(60)"


def frame(index=1, value=0, state=State.ACTIVE, source=Source.WINDOWS):
    items = (
        ()
        if state.terminal
        else (
            Reading(
                1,
                Category.CPU,
                "CPU Core",
                Kind.TEMPERATURE,
                value,
                75 if source == Source.LINUX else None,
            ),
        )
    )
    return encode(
        Sample(index, datetime(2026, 1, 1, tzinfo=UTC), index * 2, source, state, items)
    )


def wait_for(condition):
    deadline = monotonic() + 12
    while not condition():
        assert monotonic() < deadline
        QTest.qWait(10)


def fake_child(monkeypatch, data=b"", tail=SLEEP):
    script = (
        f"import sys; sys.stdout.buffer.write({data!r}); sys.stdout.flush(); {tail}"
    )
    monkeypatch.setattr(
        controller, "sensors_command", lambda *_: (sys.executable, ["-I", "-c", script])
    )


@pytest.fixture
def window(monkeypatch, app, request):
    fake_child(monkeypatch)
    monkeypatch.setattr(
        controller,
        "sys",
        SimpleNamespace(
            executable=sys.executable, platform=getattr(request, "param", "win32")
        ),
    )
    widget = MainWindow()
    widget.resize(1060, 820)
    widget.show()
    widget.tabs.setCurrentIndex(4)
    app.processEvents()
    yield widget
    widget.close()
    wait_for(lambda: not widget.controller.active and not widget.isVisible())
    widget.deleteLater()
    app.processEvents()


@pytest.mark.parametrize("source", [Source.WINDOWS, Source.LINUX])
def test_production_command(app, source):
    runner = controller.Controller()
    runner.source = source
    args = ["-I", "-m", "pc_diagnostic.sensors.worker"]
    with patch.object(QProcess, "start") as start:
        if source == Source.WINDOWS:
            with pytest.raises(ValueError):
                runner.start_sensors()
            with pytest.raises(ValueError):
                runner.start_sensors(0, confirmed=True)
            start.assert_not_called()
            args.extend(["--loopback-confirmed", "--port", "8086"])
        runner.start_sensors(8086, confirmed=True)
        start.assert_called_once_with(sys.executable, args)
    runner.deleteLater()


def test_explicit_consent_per_port(window):
    page = window.sensors
    assert window.tabs.count() == 6 and window.tabs.tabText(4) == "Sensores"
    assert not window.controller.active and not page.action.isEnabled()
    assert (
        page.port.value() == 8085
        and page.port.minimum() == 1
        and page.port.maximum() == 65535
    )
    page.confirm.click()
    assert page.action.isEnabled()
    page.port.setValue(9000)
    assert not page.action.isEnabled()
    page.action.click()
    assert not window.controller.active


def test_isolated_installed_worker_with_synthetic_transport(window, monkeypatch):
    # Import and execute the installed worker in a fresh interpreter. Substitute
    # the transport before its entry point and forbid all actual sockets.
    code = """
import sys
from types import SimpleNamespace
from pc_diagnostic.sensors import librehardwaremonitor as lhm, worker
def guard(event,args):
    if event.startswith("socket.") or event=="subprocess.Popen":
        raise AssertionError
sys.addaudithook(guard)
def request(port):
    assert port==8085
    return (b'{"Children":[{"HardwareId":"/intelcpu/0","Children":['
            b'{"Text":"CPU Core","Type":"Temperature",'
            b'"SensorId":"/intelcpu/0/temperature/0","RawValue":44,'
            b'"Children":[]}]}]}')
lhm._request=request
worker.sys=SimpleNamespace(argv=sys.argv,platform="win32",stdout=sys.stdout)
sys.exit(worker.main())
"""
    monkeypatch.setattr(
        controller,
        "sensors_command",
        lambda *_: (
            sys.executable,
            ["-I", "-c", code, "--loopback-confirmed", "--port", "8085"],
        ),
    )
    start(window)
    wait_for(
        lambda: window.sensors.table.rowCount() == 1 or not window.controller.active
    )
    assert window.controller.active
    assert window.sensors.table.item(0, 1).text() == "44 °C"
    window.sensors.action.click()
    wait_for(lambda: not window.controller.active)


def start(window):
    page = window.sensors
    if page.windows:
        page.confirm.click()
    page.action.click()


def test_session_exclusive_cancel_restart(window, monkeypatch, app):
    page = window.sensors
    runner = window.controller
    fake_child(monkeypatch, frame() + frame(2, 47) + frame(3, None, State.PARTIAL))
    start(window)
    wait_for(lambda: "parciais" in page.status.text())
    assert [window.tabs.isTabEnabled(i) for i in range(5)] == [False] * 4 + [True]
    assert not page.port.isEnabled() and not page.confirm.isEnabled()
    running = runner._process
    runner.start(False)
    runner.start_inventory()
    runner.start_monitoring()
    runner.start_storage()
    runner.start_sensors()
    assert runner._process is running and runner.sensors
    assert [page.table.item(0, i).text() for i in range(1, 4)] == ["—", "0 °C", "47 °C"]
    assert "UTC" in page.timestamp.text()
    for width in (390, 1060):
        window.resize(width, 700)
        app.processEvents()
        assert page.table.columnCount() == (1 if width == 390 else 5)
        assert not page.horizontalScrollBar().maximum()
        assert not page.table.horizontalScrollBar().maximum()
    page.action.click()
    assert not page.action.isEnabled()
    wait_for(lambda: not runner.active)
    assert not page.confirm.isChecked()
    assert "Histórico" in page.timestamp.text()
    assert page.table.horizontalHeaderItem(1).text() == "Último"
    assert all(window.tabs.isTabEnabled(i) for i in range(5))
    fake_child(monkeypatch, frame(1, 75))
    start(window)
    wait_for(lambda: page.session.rows[1].stats.minimum == 75)
    assert page.session.rows[1].stats.maximum == 75


@pytest.mark.parametrize(
    ("state", "message"),
    [
        (State.AUTH, "autorização"),
        (State.TIMEOUT, "Tempo limite"),
        (State.EMPTY, "Nenhum"),
        (State.UNAVAILABLE, "indisponível"),
        (State.INVALID, "inválida"),
        (State.LIMIT, "limites"),
    ],
)
def test_terminal_frame_and_history(window, monkeypatch, state, message):
    fake_child(monkeypatch, frame() + frame(2, state=state), "sys.exit(0)")
    start(window)
    wait_for(lambda: not window.controller.active)
    page = window.sensors
    assert message in page.status.text() and "Histórico" in page.timestamp.text()
    assert page.table.item(0, 1).text() == "0 °C"
    fake_child(monkeypatch, frame(state=state), "sys.exit(0)")
    start(window)
    wait_for(lambda: not window.controller.active)
    assert page.table.item(0, 1).text() == "0 °C"


@pytest.mark.parametrize("window", ["linux"], indirect=True)
def test_linux_and_close(window, monkeypatch):
    fake_child(monkeypatch, frame(source=Source.LINUX))
    assert window.sensors.action.isEnabled()
    start(window)
    wait_for(lambda: window.sensors.table.rowCount() == 1)
    assert "75 °C" in window.sensors.table.item(0, 4).text()
    window.close()
    wait_for(lambda: not window.controller.active and not window.isVisible())


@pytest.mark.parametrize("data", [b"", frame()])
def test_watchdogs(window, monkeypatch, data):
    monkeypatch.setattr(controller, "SENSOR_INACTIVITY_MS", 80)
    monkeypatch.setattr(controller, "STARTUP_MS", 10000 if data else 80)
    fake_child(monkeypatch, data)
    start(window)
    wait_for(lambda: not window.controller.active)
    assert window.sensors.status.text() == controller.SILENT
    assert bool(window.sensors.session.latest) == bool(data)


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"PRIVATE\n", controller.INVALID),
        (frame(), controller.UNEXPECTED),
        (frame(state=State.EMPTY) + b"!", controller.INVALID),
    ],
)
def test_bad_child(window, monkeypatch, data, expected):
    fake_child(monkeypatch, data, "sys.exit(0)")
    start(window)
    wait_for(lambda: not window.controller.active)
    assert window.sensors.status.text() == expected
