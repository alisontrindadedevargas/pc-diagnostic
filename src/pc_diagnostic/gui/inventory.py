"""On-demand inventory tab. Collection belongs to the shared controller."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QGridLayout,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pc_diagnostic.inventory.models import InventoryReport, Status
from pc_diagnostic.inventory.presentation import TITLES, memory_note, sections

from .controller import CANCELLED, FAILED, START_FAILED, Controller
from .theme import icon
from .widgets import Card, label

_ICONS = {
    "processors": "cpu",
    "boards": "board",
    "bios": "bios",
    "memory": "memory",
    "graphics": "system",
    "battery": "battery",
}
_DESCRIPTIONS = {
    "processors": "Modelo, núcleos, soquete, frequência máxima e caches.",
    "memory": "Capacidade, tipo, velocidade e slot de cada módulo.",
    "boards": "Fabricante, modelo e revisão da placa.",
    "bios": "Fabricante, versão e data de lançamento.",
    "graphics": "Nome, fabricante e versão do driver de cada adaptador.",
    "battery": "Carga, alimentação e autonomia estimada.",
}
_MESSAGES = {
    CANCELLED: "Consulta cancelada.",
    FAILED: "Falha na consulta de hardware.",
    START_FAILED: "Não foi possível iniciar o inventário.",
}


class InventoryPage(QScrollArea):
    def __init__(self, controller: Controller):
        super().__init__()
        self.controller = controller
        self._time = ""
        self._compact = False
        self.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("page")
        self.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 24)
        layout.setSpacing(14)
        self.toolbar = QGridLayout()
        self.title = label("Inventário de hardware", "title")
        self.action = QPushButton("Consultar hardware")
        self.action.setIcon(QIcon(icon("run")))
        self.action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action.clicked.connect(self._toggle)
        layout.addLayout(self.toolbar)
        self.status = label("Inventário ainda não executado.", "muted", wrap=True)
        self.timestamp = label("", "note", wrap=True)
        self.timestamp.hide()
        self.busy = QProgressBar()
        self.busy.setAccessibleName("Consulta de hardware em andamento")
        self.busy.setRange(0, 0)
        self.busy.setTextVisible(False)
        self.busy.setFixedHeight(8)
        self.busy.hide()
        layout.addWidget(self.status)
        layout.addWidget(self.timestamp)
        layout.addWidget(self.busy)
        self.grid = QGridLayout()
        self.grid.setSpacing(14)
        layout.addLayout(self.grid)
        layout.addStretch()
        self.cards = [Card(title, _ICONS[key]) for key, title in TITLES.items()]
        for key, card in zip(TITLES, self.cards, strict=True):
            card.body.addWidget(label(_DESCRIPTIONS[key], wrap=True))
        self._arrange()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.viewport().width() < 860
        if compact != self._compact:
            self._compact = compact
            self._arrange()

    def _arrange(self):
        columns = 1 if self._compact else 2
        self.toolbar.removeWidget(self.action)
        self.toolbar.removeWidget(self.title)
        self.toolbar.addWidget(self.title, 0, 0)
        self.toolbar.addWidget(self.action, *divmod(1, columns))
        self.toolbar.setColumnStretch(0, 1)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, columns - 1)
        for card in self.cards:
            self.grid.removeWidget(card)
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, *divmod(i, columns))

    def _toggle(self):
        if not self.controller.active:
            self.controller.start_inventory()
        elif self.controller.inventory:
            self.controller.cancel()

    def _status(self, text: str, warning=False):
        self.status.setText(text)
        self.status.setObjectName("warning" if warning else "good")
        self.status.style().polish(self.status)

    def started(self):
        self.verticalScrollBar().setValue(0)
        self.action.setText("Cancelar")
        self.action.setIcon(QIcon(icon("stop")))
        self.busy.show()
        self._status("Consultando hardware…")
        if self._time:
            self.timestamp.setText(f"Resultado anterior • {self._time}")

    def stopping(self, reason: str):
        self.action.setEnabled(False)
        self._status(f"{_MESSAGES.get(reason, reason)} Aguardando encerramento…", True)

    def completed(self, report: InventoryReport | None, reason: str):
        self.action.setEnabled(True)
        self.action.setText("Consultar hardware")
        self.action.setIcon(QIcon(icon("run")))
        self.busy.hide()
        self.action.setFocus()
        if report is None:
            self._status(_MESSAGES.get(reason, reason), reason != CANCELLED)
            return
        self._time = report.collected_at.strftime("%d/%m/%Y às %H:%M:%S UTC")
        self.timestamp.setText(f"Consulta em {self._time}")
        self.timestamp.show()
        message = "Inventário parcial." if report.partial else "Inventário completo."
        if any(getattr(report, key).status == Status.MISSING for key in TITLES):
            message += ' Instale com python -m pip install -e ".[inventory]"'
        self._status(message, report.partial)
        for card in self.cards:
            self.grid.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.cards.clear()
        for key, heading, notice, rows in sections(report):
            card = Card(heading, _ICONS[key])
            if notice:
                card.body.addWidget(label(notice, wrap=True))
            for name, value in rows.items():
                card.row(name, value)
            if note := memory_note(rows):
                card.body.addWidget(label(note, "note", wrap=True))
            self.cards.append(card)
        self._arrange()
