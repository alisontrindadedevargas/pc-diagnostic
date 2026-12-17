"""Offscreen preview and real PDF rendering from synthetic projections."""

from dataclasses import replace
from time import monotonic
from unittest.mock import Mock, patch

import pytest
from PySide6.QtCore import QBuffer, QIODevice, QSize
from PySide6.QtPdf import QPdfDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from pc_diagnostic.gui import reports
from pc_diagnostic.gui.controller import CANCELLED, Mode
from pc_diagnostic.gui.window import MainWindow
from pc_diagnostic.monitoring.models import Metrics, Sample
from pc_diagnostic.reports import presentation
from pc_diagnostic.reports.models import Topic
from pc_diagnostic.reports.pdf import generate
from pc_diagnostic.reports.snapshot import Results
from pc_diagnostic.sensors.models import Category, Kind, Reading, Source, State
from pc_diagnostic.sensors.models import Sample as SensorSample
from pc_diagnostic.storage_health.models import Health, Operation, Result


def wait_for(condition):
    deadline = monotonic() + 15
    while not condition():
        assert monotonic() < deadline
        QTest.qWait(15)


@pytest.fixture
def window(app):
    widget = MainWindow()
    widget.resize(1060, 820)
    widget.show()
    widget.tabs.setCurrentIndex(5)
    app.processEvents()
    yield widget
    widget.close()
    wait_for(lambda: not widget.isVisible())
    widget.deleteLater()
    app.processEvents()


def preview(window, report):
    window._completed(report, "")
    page = window.reports
    page.options[Topic.GENERAL].click()
    page.preview.click()
    wait_for(lambda: not window.controller.exporting)
    assert page.export.isEnabled()
    return page


def test_windows_build_in_system_card_and_pdf(window, sample_report):
    info = replace(sample_report.system, version="10.0.12345")
    page = preview(window, replace(sample_report, system=info))
    assert window.system.values["Versão"].text() == info.version
    assert ("Versão", info.version) in page.results.get(Topic.GENERAL).tables[0].rows
    assert info.version in page.document.getAllText(0).text()


def test_empty_and_responsive(window, app):
    page = window.reports
    assert window.tabs.tabText(5) == "Relatórios"
    assert not window.controller.active
    assert not page.preview.isEnabled() and not page.export.isEnabled()
    assert all(not box.isEnabled() for box in page.options.values())
    assert all(item.text() == "Não coletado" for item in page.details.values())
    for width in (390, 810, 1060):
        window.resize(width, 690)
        app.processEvents()
        assert page.horizontalScrollBar().maximum() == 0
        assert (page.panel.y() < page.preview_card.y()) == (width == 390)


def test_pdf_multipage_and_privacy(app, sample_report, inventory_report):
    results = Results()
    volumes = tuple(
        replace(sample_report.storage[0], filesystem=f"FS{i}", volume_id="DONT_EXPORT")
        for i in range(31)
    )
    cpu = replace(sample_report.cpu, model="<img src='PRIVATE'>")
    results.record(
        presentation.general(replace(sample_report, storage=volumes, cpu=cpu))
    )
    results.record(presentation.inventory(inventory_report))
    results.record(presentation.storage(Result(Operation.PARTIAL, Health.CRITICAL)))
    data = generate(results.select([Topic.GENERAL, Topic.INVENTORY, Topic.STORAGE]))
    assert data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF")
    buffer = QBuffer()
    buffer.setData(data)
    assert buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    doc = QPdfDocument()
    doc.load(buffer)
    assert doc.status() == QPdfDocument.Status.Ready and doc.pageCount() > 5
    content = []
    for i in range(doc.pageCount()):
        size = doc.pagePointSize(i)
        assert abs(size.width() - 595) < 1 and abs(size.height() - 842) < 1
        assert not doc.render(i, QSize(300, 425)).isNull()
        page = doc.getAllText(i).text()
        assert f"Página {i + 1}" in page and "PC Diagnostic" in page
        content.append(page)
    text = " ".join(content)
    for s in (
        "Diagnóstico geral",
        "Volume 31",
        "FS30",
        "Módulos de memória",
        "CRÍTICO",
        "Crítico",
        "SMART",
        "GiB",
        "MHz",
        "RAM",
    ):
        assert s in text
    for secret in ("DONT_EXPORT", "PRIVATE", "DEMO-16"):
        assert secret not in text
    doc.close()


def test_preview_exact_bytes_and_invalidation(
    window, sample_report, tmp_path, monkeypatch
):
    page = preview(window, sample_report)
    path = tmp_path / "export.pdf"
    data = bytes(page.buffer.data())
    assert page.document.pageCount() >= 1 and page.view.isVisible()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(path), ""))
    monkeypatch.setattr(reports, "generate", Mock(side_effect=AssertionError))
    page.export.click()
    wait_for(lambda: not window.controller.exporting)
    assert path.read_bytes() == data and "sucesso" in page.status.text()
    page.options[Topic.GENERAL].click()
    assert not page.export.isEnabled() and page.document.pageCount() == 0


@pytest.mark.parametrize("answer", [None, False, True])
def test_cancel_overwrite(window, sample_report, tmp_path, monkeypatch, answer):
    page = preview(window, sample_report)
    path = tmp_path / "existing.pdf"
    path.write_bytes(b"old")
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *a, **k: (str(path) if answer is not None else "", ""),
    )
    confirm = Mock(
        return_value=QMessageBox.StandardButton.Yes
        if answer
        else QMessageBox.StandardButton.No
    )
    monkeypatch.setattr(QMessageBox, "question", confirm)
    page.export.click()
    wait_for(lambda: not window.controller.exporting)
    assert confirm.call_count == int(answer is not None)
    if answer:
        assert path.read_bytes() == bytes(page.buffer.data())
    else:
        assert path.read_bytes() == b"old" and "cancelada" in page.status.text()
    assert page.export.isEnabled()


def test_safe_failure(window, sample_report, tmp_path, monkeypatch):
    page = preview(window, sample_report)
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *a, **k: (str(tmp_path / "one.pdf"), "")
    )
    monkeypatch.setattr(reports, "save", Mock(side_effect=PermissionError("PRIVATE")))
    page.export.click()
    wait_for(lambda: not window.controller.exporting)
    assert "Falha" in page.status.text()
    assert "PRIVATE" not in page.status.text() and page.export.isEnabled()


def test_collection_blocks_stale_report(window, sample_report):
    page = preview(window, sample_report)
    runner = window.controller
    with patch("pc_diagnostic.gui.controller.QProcess.start"):
        runner.start(False)
    assert not window.tabs.isTabEnabled(5) and not page.export.isEnabled()
    assert not page.preview.isEnabled() and not page._pdf
    runner._complete(runner._process, None, CANCELLED)
    assert page.results.get(Topic.GENERAL).previous
    assert not page.export.isEnabled()


def test_busy_close_and_exclusion(window, sample_report):
    window._completed(sample_report, "")
    page = window.reports
    page.options[Topic.GENERAL].click()
    page.preview.click()
    assert window.controller.exporting
    assert all(not window.tabs.isTabEnabled(i) for i in range(5))
    with patch("pc_diagnostic.gui.controller.QProcess.start") as start:
        window.controller.start(False)
        window.controller.start_inventory()
        window.controller.start_monitoring()
        window.controller.start_storage()
        window.controller.start_sensors(confirmed=True)
        start.assert_not_called()
    window.close()
    wait_for(lambda: not window.isVisible())
    assert not window.controller.exporting


def test_smart_discovery_and_alert(window):
    runner = window.controller
    runner.mode = Mode.STORAGE
    runner.target = None
    window._completed(None, CANCELLED)
    assert not window.reports.options[Topic.STORAGE].isEnabled()
    runner.target = object()
    window._completed(Result(Operation.PARTIAL, Health.CRITICAL), "")
    section = window.reports.results.get(Topic.STORAGE)
    assert section.critical and section.timestamp
    window._completed(None, CANCELLED)
    assert window.reports.results.get(Topic.STORAGE).previous
    assert window.reports.results.get(Topic.STORAGE).last_attempt == "Cancelado"


def test_completed_sessions_and_zoom(window, app, inventory_report):
    runner = window.controller
    now = inventory_report.collected_at
    runner.mode = Mode.INVENTORY
    window._completed(inventory_report, "")
    runner.mode = Mode.MONITORING
    window.monitoring.started()
    runner.sampled.emit(Sample(1, now, 1, Metrics(0, None, 2**30, 0, 100)))
    window._completed(None, CANCELLED)
    runner.mode = Mode.SENSORS
    window.sensors.started()
    signals = (
        Reading(1, Category.CPU, "Core", Kind.TEMPERATURE, 42, 70, 95),
        Reading(2, Category.OTHER, "Fan", Kind.FAN, 0),
    )
    runner.sensor_sampled.emit(
        SensorSample(1, now, 0, Source.LINUX, State.ACTIVE, signals)
    )
    window._completed(None, CANCELLED)
    page = window.reports
    for topic in (Topic.INVENTORY, Topic.MONITORING, Topic.SENSORS):
        assert page.options[topic].isEnabled()
        page.options[topic].click()
    window.resize(390, 700)
    app.processEvents()
    page.preview.click()
    wait_for(lambda: not runner.exporting)
    assert page.export.isEnabled() and page.horizontalScrollBar().maximum() == 0
    document = page.document
    content = " ".join(
        document.getAllText(i).text() for i in range(document.pageCount())
    )
    for value in (
        "Processadores",
        "Amostras recebidas",
        "Mínimo",
        "Máximo",
        "42 °C",
        "Crítico 95 °C",
        "0 RPM",
        "Histórico",
        "parciais",
    ):
        assert value in content
    assert "Diagnóstico geral" not in content
    page.zoom.click()
    assert page.zoom.isChecked() and page.view.zoomFactor() > 1
    page.zoom.click()


def test_failed_generation_clears_export(window, sample_report, monkeypatch):
    page = preview(window, sample_report)
    monkeypatch.setattr(reports, "generate", Mock(side_effect=OSError("PRIVATE")))
    page.preview.click()
    wait_for(lambda: not window.controller.exporting)
    assert "PRIVATE" not in page.status.text()
    assert not page.export.isEnabled() and not page._pdf
    assert page.preview.isEnabled()
