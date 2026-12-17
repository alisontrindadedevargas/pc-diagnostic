"""Responsive local dashboard and lifecycle of a user-requested diagnosis."""

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from pc_diagnostic.models import DiagnosticReport, StorageVolume

from .controller import CANCELLED, Controller, Mode
from .inventory import InventoryPage
from .monitoring import MonitoringPage
from .presentation import MISSING, capacity, number, occurrences, partial, uptime
from .reports import ReportsPage
from .sensors import SensorsPage
from .storage_health import StoragePage
from .theme import icon
from .widgets import Card, Usage, label, symbol


def storage_card(volume: StorageVolume | None, index: int, notice: str) -> Card:
    card = Card("Armazenamento", "storage")
    if volume is None:
        card.body.addWidget(label(notice, wrap=True))
        return card
    drive = f" ({volume.display_label})" if volume.display_label else ""
    card.row(f"Volume {index}{drive}", volume.filesystem)
    card.row("Capacidade total", capacity(volume.total_bytes))
    card.row("Utilizado", capacity(volume.used_bytes))
    card.row("Disponível", capacity(volume.available_bytes))
    usage = Usage("Uso do volume")
    usage.show_value(volume.usage_percent)
    card.body.addWidget(usage)
    return card


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PC Diagnostic")
        self.setMinimumSize(390, 420)
        available = self.screen().availableGeometry()
        self.resize(min(1060, available.width()), min(820, available.height() - 64))
        self.controller = Controller(self)
        self.controller.started.connect(self._started)
        self.controller.stopping.connect(self._stopping)
        self.controller.completed.connect(self._completed)
        self._closing = False
        self._timestamp = ""
        self._compact = False

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = QFrame()
        header.setObjectName("header")
        strip = QHBoxLayout(header)
        strip.setContentsMargins(22, 14, 22, 14)
        strip.setSpacing(10)
        strip.addWidget(symbol("brand", 34))
        strip.addWidget(label("PC Diagnostic", "brand"), 1)
        strip.addWidget(symbol("shield", 18))
        activity = label("Somente leitura", "note")
        strip.addWidget(activity)
        layout.addWidget(header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.scroll, "Diagnóstico")
        self.inventory = InventoryPage(self.controller)
        self.tabs.addTab(self.inventory, "Inventário de hardware")
        self.monitoring = MonitoringPage(self.controller)
        self.tabs.addTab(self.monitoring, "Monitoramento")
        self.health = StoragePage(self.controller)
        self.tabs.addTab(self.health, "Armazenamento")
        self.sensors = SensorsPage(self.controller)
        self.tabs.addTab(self.sensors, "Sensores")
        self.reports = ReportsPage(self.controller)
        self.tabs.addTab(self.reports, "Relatórios")
        self.tabs.currentChanged.connect(
            lambda index: activity.setText(
                "Exportação local"
                if self.tabs.widget(index) is self.reports
                else "Somente leitura"
            )
        )
        self.reports.busy_changed.connect(self._report_busy)
        layout.addWidget(self.tabs)
        page = QWidget()
        page.setObjectName("page")
        self.content = QVBoxLayout(page)
        self.content.setContentsMargins(24, 20, 24, 22)
        self.content.setSpacing(14)
        self.scroll.setWidget(page)
        self.toolbar = QGridLayout()
        self.toolbar.setSpacing(12)
        self.title = label("Diagnóstico local", "title")
        self.include_storage = QCheckBox("Incluir armazenamento")
        self.include_storage.setToolTip(
            "A consulta pode demorar em dispositivos com falhas."
        )
        self.action = QPushButton("Executar diagnóstico")
        self.action.setIcon(QIcon(icon("run")))
        self.action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action.clicked.connect(self._toggle)
        QShortcut(QKeySequence("Escape"), self, activated=self.controller.cancel)
        self.content.addLayout(self.toolbar)
        self.status = label("Pronto para iniciar.", "good", wrap=True)
        self.timestamp = label("", "note", wrap=True)
        self.timestamp.hide()
        self.content.addWidget(self.status)
        self.content.addWidget(self.timestamp)
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setTextVisible(False)
        self.busy.setAccessibleName("Diagnóstico em andamento")
        self.busy.setFixedHeight(8)
        self.busy.hide()
        self.content.addWidget(self.busy)

        self.grid = QGridLayout()
        self.grid.setSpacing(14)
        self.content.addLayout(self.grid)
        self.system = Card("Sistema", "system")
        self.system.fields(
            (
                "Sistema operacional",
                "Versão",
                "Arquitetura do Python",
                "Tempo de atividade",
            )
        )
        self.cpu = Card("Processador", "cpu")
        self.cpu.fields(
            ("Modelo", "Núcleos físicos", "Processadores lógicos", "Frequência")
        )
        self.cpu_usage = Usage("Uso da CPU")
        self.cpu.body.addWidget(self.cpu_usage)
        self.memory = Card("Memória RAM", "memory")
        self.memory.fields(("Capacidade total", "Disponível"))
        self.memory_usage = Usage("Uso da memória")
        self.memory.body.addWidget(self.memory_usage)
        self.storage = [storage_card(None, 1, "A consulta de volumes é opcional.")]
        issues = Card("Ocorrências", "list")
        self.details = label("Aguardando a primeira coleta.", wrap=True)
        issues.body.addWidget(self.details)
        self.content.addWidget(issues)
        self.content.addWidget(
            label(
                "A consulta de armazenamento pode demorar. "
                "O uso do disco não indica sua saúde física.",
                "note",
                wrap=True,
            )
        )
        self.content.addStretch()
        self._arrange()
        self.scroll.viewport().installEventFilter(self)
        self.action.setFocus()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        narrow = event.size().width() < 740
        bar = self.tabs.tabBar()
        if narrow != bool(bar.styleSheet()):
            self.tabs.setTabText(
                1, "Inventário" if narrow else "Inventário de hardware"
            )
            bar.setStyleSheet(
                "QTabBar::tab { font-size: 11px; padding: 12px 2px; }" if narrow else ""
            )

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize:
            compact = event.size().width() < 860
            if self._compact != compact:
                self._compact = compact
                self._arrange()
        return super().eventFilter(obj, event)

    def _arrange(self) -> None:
        columns = 1 if self._compact else 2
        cards = [self.system, self.cpu, self.memory, *self.storage]
        for card in cards:
            self.grid.removeWidget(card)
        for index, card in enumerate(cards):
            self.grid.addWidget(card, *divmod(index, columns))
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, columns - 1)
        for control in (self.title, self.include_storage, self.action):
            self.toolbar.removeWidget(control)
        self.toolbar.setColumnStretch(0, 1)
        self.toolbar.addWidget(self.title, 0, 0)
        if self._compact:
            self.toolbar.addWidget(self.include_storage, 1, 0)
            self.toolbar.addWidget(self.action, 2, 0)
        else:
            self.toolbar.addWidget(self.include_storage, 0, 1)
            self.toolbar.addWidget(self.action, 0, 2)

    def _toggle(self) -> None:
        if self.controller.active:
            if self.controller.mode == Mode.DIAGNOSTIC:
                self.controller.cancel()
        else:
            self.controller.start(self.include_storage.isChecked())

    def _status(self, text: str, *, warning: bool = False) -> None:
        self.status.setText(text)
        self.status.setObjectName("warning" if warning else "good")
        self.status.style().polish(self.status)

    def _report_busy(self, busy: bool) -> None:
        for index in range(self.tabs.count() - 1):
            self.tabs.setTabEnabled(index, not busy)
        if not busy and self._closing:
            QTimer.singleShot(0, self.close)

    def _started(self) -> None:
        self.reports.invalidate()
        for index in range(self.tabs.count()):
            self.tabs.setTabEnabled(index, index == self.controller.mode)
        if self.controller.sensors:
            self.sensors.started()
            return
        if self.controller.storage_health:
            self.health.started()
            return
        if self.controller.monitoring:
            self.monitoring.started()
            return
        if self.controller.inventory:
            self.inventory.started()
            return
        self.include_storage.setEnabled(False)
        self.action.setText("Cancelar")
        self.action.setIcon(QIcon(icon("stop")))
        self.busy.show()
        self._status("Coleta em andamento…")
        if self._timestamp:
            self.timestamp.setText(f"Resultado anterior • {self._timestamp}")

    def _stopping(self, reason: str) -> None:
        if self.controller.sensors:
            self.sensors.stopping()
            return
        if self.controller.storage_health:
            self.health.stopping()
            return
        if self.controller.monitoring:
            self.monitoring.stopping(reason)
            return
        if self.controller.inventory:
            self.inventory.stopping(reason)
            return
        self.action.setEnabled(False)
        self._status(f"{reason} Aguardando encerramento…", warning=True)

    def _completed(self, report, reason: str) -> None:
        if self._closing:
            QTimer.singleShot(0, self.close)
            return
        for index in range(self.tabs.count()):
            self.tabs.setTabEnabled(index, True)
        self.reports.record(report, reason, self.monitoring, self.sensors)
        if self.controller.sensors:
            self.sensors.completed(report, reason)
            return
        if self.controller.storage_health:
            self.health.completed(report, reason)
            return
        if self.controller.monitoring:
            self.monitoring.completed(reason)
            return
        if self.controller.inventory:
            self.inventory.completed(report, reason)
            return
        self.busy.hide()
        self.include_storage.setEnabled(True)
        self.action.setEnabled(True)
        self.action.setText("Executar diagnóstico")
        self.action.setIcon(QIcon(icon("run")))
        self.action.setFocus()
        if report is None:
            self._status(reason, warning=reason != CANCELLED)
            return
        self._timestamp = report.collected_at.strftime("%d/%m/%Y às %H:%M:%S UTC")
        self.timestamp.setText(f"Coleta em {self._timestamp}")
        self.timestamp.show()
        incomplete = partial(report)
        self._status(
            "Resultado parcial." if incomplete else "Diagnóstico concluído.",
            warning=incomplete,
        )
        self._display(report)

    def _display(self, report: DiagnosticReport) -> None:
        system = report.system
        self.system.update_fields(
            system.name if system else None,
            system.version if system else None,
            system.architecture if system else None,
            uptime(system.uptime_seconds if system else None),
        )
        cpu = report.cpu
        self.cpu.update_fields(
            cpu.model if cpu else None,
            number(cpu.physical_cores if cpu else None),
            number(cpu.logical_processors if cpu else None),
            number(cpu.frequency_mhz if cpu else None, " MHz"),
        )
        self.cpu_usage.show_value(cpu.usage_percent if cpu else None)
        memory = report.memory
        self.memory.update_fields(
            capacity(memory.total_bytes if memory else None),
            capacity(memory.available_bytes if memory else None),
        )
        self.memory_usage.show_value(memory.usage_percent if memory else None)
        self.details.setText(occurrences(report))

        for card in self.storage:
            self.grid.removeWidget(card)
            card.hide()
            card.deleteLater()
        notice = MISSING if report.storage is None else "Nenhum volume local elegível."
        if report.storage_skipped:
            notice = "Armazenamento omitido nesta coleta."
        self.storage = [
            storage_card(volume, index, notice)
            for index, volume in enumerate(report.storage or (None,), 1)
        ]
        self._arrange()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.controller.exporting:
            event.ignore()
            self._closing = True
        elif self.controller.active:
            event.ignore()
            self._closing = True
            self.controller.cancel()
        else:
            event.accept()
