"""Build-only frozen probe sharing the application's PYZ. Never distributed."""

import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from pc_diagnostic import _workers
from pc_diagnostic.gui import worker as diagnostic
from pc_diagnostic.inventory import worker as inventory
from pc_diagnostic.inventory.models import InventoryReport, Section, Status
from pc_diagnostic.models import CpuInfo, DiagnosticReport, MemoryInfo, SystemInfo
from pc_diagnostic.monitoring import worker as monitoring
from pc_diagnostic.monitoring.models import Metrics, Sample
from pc_diagnostic.sensors import librehardwaremonitor

STAMP = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def fake_child():
    def synthetic(*, skip_storage):
        assert skip_storage
        return DiagnosticReport(
            STAMP,
            SystemInfo("Windows", "10.0.12345", "AMD64", 9000),
            CpuInfo("CPU de teste", 4, 8, 2500.0, 12.5),
            MemoryInfo(16 << 30, 10 << 30, 37.5),
            None,
            (),
            True,
        )

    def stream():
        for i in range(1, 100):
            yield Sample(i, STAMP, float(i), Metrics(25, 2500, 16 << 30, 8 << 30, 50))
            time.sleep(0.15)

    def transport(port):
        assert port == 8085
        return (
            b'{"Children":[{"HardwareId":"/intelcpu/0","Children":['
            b'{"Text":"CPU Core","Type":"Temperature",'
            b'"SensorId":"/intelcpu/0/temperature/0","RawValue":44,'
            b'"Children":[]}]}]}'
        )

    def guard(event, args):
        if event.startswith("socket.") or event == "subprocess.Popen":
            raise AssertionError(event)

    sys.addaudithook(guard)
    diagnostic.run_diagnostic = synthetic
    inventory.run_inventory = lambda: InventoryReport(
        STAMP, *[Section(Status.UNAVAILABLE)] * 6
    )
    monitoring.samples = stream
    librehardwaremonitor._request = transport
    return _workers.main()


def verify():
    import ctypes

    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    from pc_diagnostic.gui import controller
    from pc_diagnostic.gui.theme import configure
    from pc_diagnostic.gui.window import MainWindow
    from pc_diagnostic.inventory.windows import _bindings
    from pc_diagnostic.reports.models import Topic
    from pc_diagnostic.storage_health.models import Operation

    app = QApplication([])
    if not QFontDatabase.families():
        for font in ("segoeui.ttf", "segoeuib.ttf"):
            QFontDatabase.addApplicationFont(
                str(Path(os.environ["WINDIR"]) / "Fonts" / font)
            )
    assert QFontDatabase.families()
    configure(app)
    w = MainWindow()
    runner = w.controller
    events = []
    runner.completed.connect(lambda report, reason: events.append((report, reason)))

    def wait(predicate):
        end = time.monotonic() + 20
        while not predicate():
            assert time.monotonic() < end, "Timed out"
            app.processEvents()
            time.sleep(0.01)
        app.processEvents()

    def show(i):
        w.tabs.setCurrentIndex(i)
        app.processEvents()
        assert w.tabs.currentIndex() == i

    def capture(name):
        assert w.grab().save(name + ".png")

    # In this test executable alone, substitute local providers in a new process.
    original = _workers.Worker.command

    def simulated(worker, *options):
        path, args = original(worker, *options)
        assert Path(path) == Path(sys.executable).with_name("PCDiagnosticWorker.exe")
        return sys.executable, args

    _workers.Worker.command = simulated
    w.resize(1080, 800)
    w.show()
    try:
        for i in range(6):
            show(i)
            assert not runner.active and not events
        assert not w.health.query.isEnabled() and not w.sensors.action.isEnabled()
        assert not w.reports.preview.isEnabled()
        assert not [m for m in sys.modules if m == "pytest"]
        print("Six tabs, providers absent, no automatic worker")
        # Exercise the real Windows DLL handoff using only this frozen probe.
        external = controller.Controller()
        results = []
        external.completed.connect(lambda data, reason: results.append((data, reason)))
        external._launch(
            (sys.executable, ["--synthetic-storage"]), controller.Mode.STORAGE
        )
        wait(lambda: not external.active)
        assert len(results) == 1 and not results[0][1]
        assert results[0][0].operation == Operation.COMPLETE
        directory = ctypes.create_unicode_buffer(32768)
        get_directory = ctypes.WinDLL("kernel32").GetDllDirectoryW
        get_directory.argtypes = [ctypes.c_uint32, ctypes.c_wchar_p]
        get_directory.restype = ctypes.c_uint32
        assert 0 < get_directory(len(directory), directory) < len(directory)
        assert Path(directory.value) == Path(sys._MEIPASS)
        print("Synthetic external process, single completion and DLL restoration OK")
        _bindings()
        print("WMI bindings imported")
        show(0)
        w.include_storage.setChecked(False)
        w.action.click()
        wait(lambda: not runner.active)
        assert w.system.values["Versão"].text() == "10.0.12345"
        capture("diagnostico-sintetico")
        show(1)
        w.inventory.action.click()
        wait(lambda: not runner.active)
        assert isinstance(events[-1][0], InventoryReport)
        show(2)
        w.monitoring.action.click()
        wait(lambda: w.monitoring.session.count >= 2)
        w.monitoring.action.click()
        wait(lambda: not runner.active)
        assert events[-1][1] == controller.CANCELLED
        show(4)
        w.sensors.confirm.click()
        w.sensors.action.click()
        wait(lambda: w.sensors.table.rowCount() == 1)
        assert w.sensors.table.item(0, 1).text() == "44 °C"
        w.sensors.action.click()
        wait(lambda: not runner.active)
        assert events[-1][1] == controller.CANCELLED
        print("Four simulated worker protocols, cancellation and history OK")
        show(5)
        page = w.reports
        for topic in (Topic.GENERAL, Topic.MONITORING, Topic.SENSORS):
            page.options[topic].click()
        page.preview.click()
        wait(lambda: not runner.exporting)
        assert page.view.isVisible() and page.export.isEnabled()
        doc = page.document
        pages = " ".join(doc.getAllText(i).text() for i in range(doc.pageCount()))
        assert "10.0.12345" in pages
        assert "CPU de teste" in pages
        assert "44,0 °C" in " ".join(pages.split())
        assert doc.render(0, doc.pagePointSize(0).toSize()).save("pdf-sintetico.png")
        until = time.monotonic() + 0.6
        wait(lambda: time.monotonic() > until)
        capture("previa-sintetica")
        print("Synthetic PDF rendered", doc.pageCount())
        show(0)
        runner.timeout_ms = 1
        w.action.click()
        wait(lambda: not runner.active)
        assert events[-1][1] == controller.TIMEOUT
        show(2)
        w.monitoring.action.click()
        wait(lambda: runner._process is not None and runner._process.processId() > 0)
        w.close()
        wait(lambda: not runner.active and not w.isVisible())
        assert events[-1][1] == controller.CANCELLED
        print("Timeout and close during collection OK")
    finally:
        w.close()
        wait(lambda: not runner.active)


if __name__ == "__main__":
    if sys.argv[1:] == ["--synthetic-storage"]:
        print('{"json_format_version":[1,0],"smartctl":{"exit_status":0},"devices":[]}')
        raise SystemExit(0)
    if len(sys.argv) > 1:
        raise SystemExit(fake_child())
    verify()
