"""Explicit section selection, immutable PDF preview and safe local export."""

from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial

from PySide6.QtCore import QBuffer, QIODevice, Qt, QThread, Signal
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QGridLayout,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pc_diagnostic.reports import presentation
from pc_diagnostic.reports.destination import destination, fingerprint, save
from pc_diagnostic.reports.models import Topic
from pc_diagnostic.reports.pdf import generate
from pc_diagnostic.reports.snapshot import Results
from pc_diagnostic.storage_health.models import Health, Operation, Result

from .controller import CANCELLED, TIMEOUT, Controller, Mode
from .widgets import Card, label, symbol


class _Job(QThread):
    def __init__(self, parent, operation: Callable):
        super().__init__(parent)
        self.operation = operation
        self.failed = True
        self.result = None

    def run(self):
        try:
            self.result = self.operation()
            self.failed = False
        except Exception:
            # Paths, provider content and OS messages must stay out of the UI.
            return


class ReportsPage(QScrollArea):
    busy_changed = Signal(bool)

    def __init__(self, controller: Controller):
        super().__init__()
        self.controller = controller
        self.results = Results()
        self._job = None
        self._pdf = b""
        self._compact = False
        self.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(label("Relatório técnico", "title", wrap=True))
        layout.addWidget(
            label(
                "Selecione os resultados já obtidos. "
                "Gerar a prévia não inicia novas coletas.",
                "note",
                wrap=True,
            )
        )
        self.grid = QGridLayout()
        self.grid.setSpacing(14)
        layout.addLayout(self.grid, 1)
        self.panel = Card("Seções", "list")
        self.options = {}
        self.details = {}
        for topic in Topic:
            box = QCheckBox(topic.value)
            box.toggled.connect(self.invalidate)
            self.options[topic] = box
            self.panel.body.addWidget(box)
            info = label("Não coletado", "note", wrap=True)
            info.setContentsMargins(32, 0, 0, 0)
            self.details[topic] = info
            self.panel.body.addWidget(info)
        self.panel.body.addStretch()
        self.preview = QPushButton("Gerar prévia")
        self.preview.setObjectName("secondary")
        self.preview.clicked.connect(self._preview)
        self.panel.body.addWidget(self.preview)
        self.export = QPushButton("Exportar PDF")
        self.export.clicked.connect(self._export)
        self.panel.body.addWidget(self.export)
        self.zoom = QPushButton("Ampliar")
        self.zoom.setObjectName("secondary")
        self.zoom.setCheckable(True)
        self.zoom.toggled.connect(self._zoom)
        self.preview_card = Card("Pré-visualização", "report", trailing=self.zoom)
        self.empty = QWidget()
        empty = QVBoxLayout(self.empty)
        empty.addStretch()
        empty.addWidget(symbol("report", 50), 0, Qt.AlignmentFlag.AlignHCenter)
        hint = label("A prévia do PDF aparecerá aqui.", "muted", wrap=True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty.addWidget(hint)
        empty.addStretch()
        self.preview_card.body.addWidget(self.empty, 1)
        self.buffer = QBuffer(self)
        self.document = QPdfDocument(self)
        self.view = QPdfView()
        self.view.setDocument(self.document)
        self.view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        self.view.setPageMode(QPdfView.PageMode.MultiPage)
        self.view.setMinimumHeight(310)
        self.preview_card.body.addWidget(self.view, 1)
        self.status = label("", "note", wrap=True)
        self.preview_card.body.addWidget(self.status)
        layout.addWidget(
            label(
                "Uso local • Revise os dados antes de compartilhar. "
                "Escolha uma pasta local, sem sincronização.",
                "note",
                wrap=True,
            )
        )
        self.setWidget(page)
        self._arrange()
        self.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = event.size().width() < 764
        if self._compact != compact:
            self._compact = compact
            self._arrange()

    def _arrange(self):
        self.grid.removeWidget(self.panel)
        self.grid.removeWidget(self.preview_card)
        self.grid.addWidget(self.panel, 0, 0)
        self.grid.addWidget(
            self.preview_card, int(self._compact), int(not self._compact)
        )
        self.grid.setColumnStretch(0, int(self._compact))
        self.grid.setColumnStretch(1, int(not self._compact))
        self.panel.setMinimumWidth(0 if self._compact else 306)

    def _zoom(self, enlarged):
        self.zoom.setText("Ajustar" if enlarged else "Ampliar")
        self.view.setZoomMode(
            QPdfView.ZoomMode.Custom if enlarged else QPdfView.ZoomMode.FitToWidth
        )
        if enlarged:
            self.view.setZoomFactor(1.45)

    def refresh(self):
        for topic, box in self.options.items():
            section = self.results.get(topic)
            if section is None:
                info = "Não coletado"
            elif section.previous:
                info = "Histórico anterior"
            elif topic in (Topic.MONITORING, Topic.SENSORS):
                info = "Histórico" + (
                    " parcial" if "parciais" in section.status else ""
                )
            else:
                info = section.status
            critical = section and section.critical
            detail = self.details[topic]
            detail.setText("Crítico • " + info if critical else info)
            detail.setObjectName("warning" if critical else "note")
            detail.style().polish(detail)
            box.setEnabled(section is not None)
        self.invalidate()

    def record(self, report, reason, monitor, sensors):
        """Called once after a process exits. Never consult widgets for data."""
        runner = self.controller
        if runner.mode == Mode.DIAGNOSTIC:
            if report is None:
                self.results.retain(Topic.GENERAL)
            else:
                self.results.record(presentation.general(report))
        elif runner.inventory:
            if report is None:
                self.results.retain(Topic.INVENTORY)
            else:
                self.results.record(presentation.inventory(report))
        elif runner.monitoring or runner.sensors:
            page = monitor if runner.monitoring else sensors
            if page.awaiting_sample or page.session.latest is None:
                self.results.retain(
                    Topic.MONITORING if runner.monitoring else Topic.SENSORS
                )
            else:
                build = (
                    presentation.monitoring
                    if runner.monitoring
                    else presentation.sensors
                )
                self.results.record(build(page.session, cancelled=reason == CANCELLED))
        elif runner.storage_health and runner.target is not None:
            if not isinstance(report, Result):
                report = Result(
                    {CANCELLED: Operation.CANCELLED, TIMEOUT: Operation.TIMEOUT}.get(
                        reason, Operation.INVALID
                    )
                )
            if (
                not report.reading
                and report.health != Health.CRITICAL
                and self.results.get(Topic.STORAGE)
            ):
                self.results.retain(Topic.STORAGE, report.operation.value)
            else:
                self.results.record(presentation.storage(report, datetime.now(UTC)))
        self.refresh()

    def _selection(self):
        return tuple(
            key
            for key, box in self.options.items()
            if box.isChecked() and self.results.get(key)
        )

    def _controls(self):
        idle = not self.controller.exporting and not self.controller.active
        self.panel.setEnabled(idle)
        self.preview.setEnabled(idle and bool(self._selection()))
        self.export.setEnabled(idle and bool(self._pdf))

    def invalidate(self):
        self._pdf = b""
        self.zoom.setChecked(False)
        self.zoom.hide()
        self.view.hide()
        self.document.close()
        self.buffer.close()
        self.buffer.setData(b"")
        self.empty.show()
        count = len(self._selection())
        self.status.setText(f"Seções selecionadas: {count} de 5")
        self._controls()

    def _busy(self, value):
        self.controller.exporting = value
        self._controls()
        self.busy_changed.emit(value)

    def _preview(self):
        if self.controller.active or self.controller.exporting or not self._selection():
            return
        snapshot = self.results.select(self._selection())
        self.invalidate()
        self._busy(True)
        self.status.setText("Gerando prévia…")
        self._start(partial(generate, snapshot))

    def _start(self, operation):
        self._job = _Job(self, operation)
        self._job.finished.connect(self._finished)
        self._job.start()

    def _finished(self):
        job = self._job
        self._job = None
        job.deleteLater()
        if job.failed:
            self.status.setText("Falha ao gerar ou gravar o PDF. Verifique o destino.")
        elif job.result is None:
            self.status.setText("PDF salvo com sucesso.")
        else:
            self.buffer.setData(job.result)
            if self.buffer.open(QIODevice.OpenModeFlag.ReadOnly):
                self.document.load(self.buffer)
            if (
                self.document.status() == QPdfDocument.Status.Ready
                and self.document.pageCount() > 0
            ):
                self._pdf = job.result
                self.empty.hide()
                self.zoom.show()
                self.view.show()
                self.view.verticalScrollBar().setValue(0)
                self.status.setText(
                    f"Prévia pronta • {self.document.pageCount()} pág. • A4"
                )
            else:
                self.status.setText("Não foi possível validar o PDF.")
        self._busy(False)
        if self._compact:
            self.ensureWidgetVisible(self.preview_card)

    def _export(self):
        if not self._pdf or self.controller.active or self.controller.exporting:
            return
        self._busy(True)
        try:
            name, _ = QFileDialog.getSaveFileName(
                self,
                "Salvar relatório local",
                "PC-Diagnostic.pdf",
                "PDF (*.pdf)",
                options=QFileDialog.Option.DontConfirmOverwrite,
            )
            self.status.setText("Exportação cancelada.")
            if not name:
                return
            path = destination(name)
            approved = fingerprint(path)
            if approved is not None:
                answer = QMessageBox.question(
                    self,
                    "Confirmar substituição",
                    "Já existe um PDF nesse destino. Deseja substituí-lo?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
            self.status.setText("Salvando PDF…")
            self._start(partial(save, path, self._pdf, approved))
        except (OSError, ValueError, RuntimeError):
            self.status.setText("Destino inválido ou inacessível.")
        finally:
            if self._job is None:
                self._busy(False)
