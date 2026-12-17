"""Desktop view of a single, explicitly started monitoring session."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QGridLayout,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pc_diagnostic.monitoring.models import Sample
from pc_diagnostic.monitoring.session import Session

from .chart import UsageCard
from .controller import CANCELLED, FAILED, START_FAILED, Controller
from .presentation import EMPTY, MISSING, capacity, uptime
from .theme import icon
from .widgets import Card, label

_NAMES = {
    "cpu_percent": "Uso da CPU",
    "frequency_mhz": "Frequência reportada",
    "memory_percent": "Uso da RAM",
    "total_bytes": "RAM total",
    "available_bytes": "RAM disponível",
}
_MESSAGES = {
    CANCELLED: "Monitoramento encerrado.",
    FAILED: "Falha operacional no monitoramento.",
    START_FAILED: "Não foi possível iniciar o monitoramento.",
}


def reading(name, value):
    if value is None:
        return MISSING
    if name.endswith("_bytes"):
        return capacity(value)
    suffix = " MHz" if name == "frequency_mhz" else "%"
    return f"{value:.1f}{suffix}".replace(".", ",")


class MonitoringPage(QScrollArea):
    def __init__(self, controller: Controller):
        super().__init__()
        self.controller = controller
        controller.waiting.connect(self._waiting)
        controller.sampled.connect(self.receive)
        self.session = Session()
        self._fresh = False
        self._compact = False
        self.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("page")
        self.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(10)
        self.toolbar = QGridLayout()
        self.title = label("Monitoramento", "title")
        self.action = QPushButton("Iniciar monitoramento")
        self.action.setIcon(QIcon(icon("run")))
        self.action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action.clicked.connect(self._toggle)
        layout.addLayout(self.toolbar)
        self.status = label("Pronto para iniciar.", "good", wrap=True)
        self.timestamp = label("Intervalo alvo de 1 segundo.", "note", wrap=True)
        layout.addWidget(self.status)
        layout.addWidget(self.timestamp)
        self.charts = QGridLayout()
        self.charts.setSpacing(12)
        self.cpu = UsageCard("Processador", "cpu", "cpu_percent", "#61e1cd")
        self.memory = UsageCard("Memória RAM", "memory", "memory_percent", "#82baff")
        layout.addLayout(self.charts)
        layout.addWidget(
            label(
                "Até 120 s antes da última amostra. "
                "As lacunas indicam dados ausentes ou atrasos.",
                "note",
                wrap=True,
            )
        )
        card = Card("Estatísticas da sessão", "list")
        self.table = QGridLayout()
        self.table.setVerticalSpacing(8)
        card.body.addLayout(self.table)
        self.headers = [label(text, "note") for text in ("Atual", "Mínimo", "Máximo")]
        self.names = {key: label(title) for key, title in _NAMES.items()}
        self.values = {
            key: [label(EMPTY, "value", wrap=True) for _ in self.headers]
            for key in _NAMES
        }
        card.body.addWidget(
            label(
                "No Windows, a frequência reportada pode ser nominal.",
                "note",
                wrap=True,
            )
        )
        layout.addWidget(card)
        layout.addStretch()
        self._arrange()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.viewport().width() < 800
        if self._compact != compact:
            self._compact = compact
            self._arrange()

    def _arrange(self):
        compact = self._compact
        for grid in (self.toolbar, self.charts, self.table):
            while grid.count():
                grid.takeAt(0)
        self.toolbar.addWidget(self.title, 0, 0)
        self.toolbar.setColumnStretch(0, 1)
        self.toolbar.addWidget(self.action, int(compact), int(not compact))
        self.charts.addWidget(self.cpu, 0, 0)
        self.charts.addWidget(self.memory, int(compact), int(not compact))
        self.charts.setColumnStretch(0, 1)
        self.charts.setColumnStretch(1, int(not compact))
        for i in range(4):
            self.table.setColumnStretch(i, int(i < 3 or not compact))
        right = Qt.AlignmentFlag.AlignRight
        for col, header in enumerate(self.headers, int(not compact)):
            self.table.addWidget(header, 0, col, right)
        for i, key in enumerate(_NAMES, 1):
            row = i * 2 if compact else i
            self.table.addWidget(
                self.names[key], row - int(compact), 0, 1, 3 if compact else 1
            )
            for col, widget in enumerate(self.values[key], int(not compact)):
                self.table.addWidget(widget, row, col, right)

    def _toggle(self):
        if not self.controller.active:
            self.controller.start_monitoring()
        elif self.controller.monitoring:
            self.controller.cancel()

    def _status(self, text, warning=False):
        self.status.setText(text)
        self.status.setObjectName("warning" if warning else "good")
        self.status.style().polish(self.status)

    @property
    def awaiting_sample(self):
        return self._fresh

    def started(self):
        self.verticalScrollBar().setValue(0)
        self._fresh = True
        self.action.setText("Interromper monitoramento")
        self.action.setIcon(QIcon(icon("stop")))
        self._status("Iniciando monitoramento…")

    def _waiting(self):
        self._status("Aguardando a primeira amostra…")

    def _describe(self, historical):
        sample = self.session.latest
        if sample is None:
            return
        self.headers[0].setText("Último" if historical else "Atual")
        prefix = "Histórico • " if historical else ""
        clock = sample.collected_at.strftime("%H:%M:%S UTC")
        self.timestamp.setText(
            f"{prefix}Duração {uptime(int(sample.elapsed))}  •  Última medição {clock}"
        )

    def receive(self, sample: Sample):
        if self._fresh:
            self.session = Session()
            self._fresh = False
        self.session.add(sample)
        self._describe(False)
        missing = 0
        for key, widgets in self.values.items():
            stats = self.session.statistics[key]
            missing += stats.current is None
            for widget, value in zip(
                widgets, (stats.current, stats.minimum, stats.maximum), strict=True
            ):
                widget.setText(reading(key, value))
        for card in (self.cpu, self.memory):
            card.display(self.session, self.values[card.chart.metric_name][0].text())
        if missing == len(_NAMES):
            self._status("Monitoramento ativo • Métricas indisponíveis.", True)
        elif missing:
            self._status("Monitoramento ativo • Dados parciais.", True)
        else:
            self._status("Monitoramento ativo.")

    def stopping(self, reason):
        self.action.setEnabled(False)
        self._describe(True)
        self._status("Interrompendo monitoramento…")

    def completed(self, reason):
        self.action.setEnabled(True)
        self.action.setText("Iniciar monitoramento")
        self.action.setIcon(QIcon(icon("run")))
        self.action.setFocus()
        self._describe(True)
        self._status(_MESSAGES.get(reason, reason), reason != CANCELLED)
