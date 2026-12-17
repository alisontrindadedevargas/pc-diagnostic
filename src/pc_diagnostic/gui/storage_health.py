"""Explicit local SMART operations and presentation of projected fields only."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHeaderView,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pc_diagnostic.storage_health.assessment import SECTORS
from pc_diagnostic.storage_health.models import (
    Device,
    Discovery,
    Health,
    Operation,
    Result,
)

from .controller import CANCELLED, START_FAILED, TIMEOUT, Controller
from .presentation import MISSING, capacity, number
from .theme import icon
from .widgets import Card, label

_GUIDE = "Selecione o smartctl de uma instalação confiável do Smartmontools."
_ERRORS = {
    CANCELLED: Operation.CANCELLED,
    TIMEOUT: Operation.TIMEOUT,
    START_FAILED: Operation.ABSENT,
}
_NOTES = {
    Operation.DENIED: "Verifique as permissões de leitura do dispositivo.",
    Operation.UNAVAILABLE: "Disco em repouso, desconectado ou inacessível.",
    Operation.UNSUPPORTED: "Confira o tipo do disco e o suporte do provedor.",
    Operation.ABSENT: _GUIDE,
    Operation.INVALID: "A resposta não pôde ser validada.",
    Operation.PARTIAL: "Alguns dados estão ausentes ou não puderam ser interpretados.",
}


def _kind(device: Device):
    return {"ata": "ATA / SATA", "sat": "ATA via SAT", "nvme": "NVMe", "scsi": "SCSI"}[
        device.kind
    ]


class AttributeTable(QTableWidget):
    """Fit the card or scroll inside the table on narrow screens."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        widths = (58, 210, 82, 82, 82, 104, 112)
        extra = max(0, self.viewport().width() - sum(widths))
        for col, width in enumerate(widths):
            self.setColumnWidth(col, width + extra // 7 + int(col < extra % 7))


def _table(attributes):
    card = Card("Atributos ATA", "list")
    table = AttributeTable(len(attributes), 7)
    table.setAccessibleName("Atributos SMART ATA")
    table.setHorizontalHeaderLabels(
        ["ID", "Atributo", "Valor", "Pior", "Limite", "Bruto", "Falha"]
    )
    table.verticalHeader().hide()
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    table.horizontalHeader().setMinimumSectionSize(54)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    for row, a in enumerate(attributes):
        failure = {"now": "Atual", "past": "Anterior", "": "Nenhuma"}.get(
            a.failure, MISSING
        )
        cells = [
            str(a.identifier),
            a.name or "Específico do fabricante",
            number(a.value),
            number(a.worst),
            number(a.threshold),
            number(a.raw),
            failure,
        ]
        highlight = a.identifier in SECTORS and a.name == SECTORS[a.identifier]
        for column, text in enumerate(cells):
            item = QTableWidgetItem(text)
            item.setToolTip(text)
            if column != 1:
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if a.failure or (highlight and a.raw):
                item.setForeground(QColor("#ffcf83"))
            elif highlight:
                item.setForeground(QColor("#61e1cd"))
            table.setItem(row, column, item)
    table.setFixedHeight(
        56 + min(8, len(attributes)) * table.verticalHeader().defaultSectionSize()
    )
    card.body.addWidget(table)
    return card


class StoragePage(QScrollArea):
    def __init__(self, controller: Controller):
        super().__init__()
        self.controller = controller
        self._compact = False
        self._available = False
        self._previous = ""
        self._cards = []
        self.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("page")
        self.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(12)
        layout.addWidget(label("Armazenamento", "title"))
        self.toolbar = QGridLayout()
        self.toolbar.setSpacing(10)
        layout.addLayout(self.toolbar)
        self.provider = label("Smartctl não selecionado.", "note", wrap=True)
        self.choose = QPushButton("Localizar smartctl")
        self.choose.setObjectName("secondary")
        self.choose.clicked.connect(self._choose)
        self.scan = QPushButton("Localizar discos")
        self.scan.setObjectName("secondary")
        self.scan.clicked.connect(lambda: self._start(None))
        self.devices = QComboBox()
        self.devices.setAccessibleName("Disco físico")
        self.devices.setPlaceholderText("Selecione um disco")
        self.devices.currentIndexChanged.connect(self._selection)
        self.query = QPushButton("Consultar saúde")
        self.query.setIcon(QIcon(icon("run")))
        self.query.clicked.connect(lambda: self._start(self.devices.currentIndex()))
        self.cancel = QPushButton("Cancelar")
        self.cancel.setIcon(QIcon(icon("stop")))
        self.cancel.clicked.connect(controller.cancel)
        self.cancel.hide()
        self.status = label(_GUIDE, "muted", wrap=True)
        self.history = label("", "warning", wrap=True)
        self.history.hide()
        layout.addWidget(self.status)
        layout.addWidget(self.history)
        layout.addWidget(
            label(
                "SMART não garante a integridade futura dos dados. "
                "Uma consulta pode despertar ou afetar um disco com defeito.",
                "note",
                wrap=True,
            )
        )
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        layout.addLayout(self.grid)
        layout.addStretch()
        self._arrange()
        self._controls()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.viewport().width() < 820
        if compact != self._compact:
            self._compact = compact
            self._arrange()

    def _arrange(self):
        for grid in (self.toolbar, self.grid):
            while grid.count():
                grid.takeAt(0)
        for col in range(3):
            self.toolbar.setColumnStretch(col, int(col == (0 if self._compact else 1)))
        if self._compact:
            for row, widget in enumerate(
                (self.provider, self.choose, self.scan, self.devices)
            ):
                self.toolbar.addWidget(widget, row, 0)
            position = (4, 0)
        else:
            self.toolbar.addWidget(self.provider, 0, 0, 1, 2)
            self.toolbar.addWidget(self.choose, 0, 2)
            self.toolbar.addWidget(self.scan, 1, 0)
            self.toolbar.addWidget(self.devices, 1, 1)
            position = (1, 2)
        for button in (self.query, self.cancel):
            self.toolbar.addWidget(button, *position)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, int(not self._compact))
        for i, card in enumerate(self._cards):
            if self._compact:
                self.grid.addWidget(card, i, 0)
            elif i == 2:
                self.grid.addWidget(card, 1, 0, 1, 2)
            else:
                self.grid.addWidget(card, 0, i)

    def _controls(self):
        idle = not self.controller.active
        self.choose.setEnabled(idle)
        self.scan.setEnabled(idle and self._available)
        self.devices.setEnabled(idle and self.devices.count() > 0)
        i = self.devices.currentIndex()
        rows = self.controller.discovery.devices
        self.query.setEnabled(idle and 0 <= i < len(rows) and rows[i].supported)

    def _message(self, text, role="muted"):
        self.status.setText(text)
        self.status.setObjectName(role)
        self.status.style().polish(self.status)

    def _historical(self):
        if self._previous:
            self.history.setText(f"Histórico • Última leitura de {self._previous}")
            self.history.show()

    def _selection(self, index):
        self._controls()
        self._historical()
        if index >= 0:
            if self.query.isEnabled():
                self._message("Disco selecionado. Inicie a consulta quando desejar.")
            else:
                self._message("Tipo de dispositivo não suportado.", "warning")

    def _choose(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Selecionar smartctl", "", "Smartctl (smartctl.exe smartctl)"
        )
        if path:
            self.select_provider(path)

    def select_provider(self, path):
        if self.controller.active:
            return
        self._available = self.controller.select_provider(path)
        self.devices.clear()
        self._historical()
        if self._available:
            self.provider.setText("Smartctl selecionado • Uso local nesta sessão")
            self._message("Localize os discos para iniciar.")
        else:
            self.provider.setText("Provedor ausente ou inválido.")
            self._message(_GUIDE, "warning")
        self._controls()

    def _start(self, index):
        error = self.controller.start_storage(index)
        if error == Operation.ABSENT:
            self.select_provider("")
        elif error:
            self._message(error.value, "warning")

    def started(self):
        self.verticalScrollBar().setValue(0)
        self._historical()
        if self.controller.target is None:
            self.devices.clear()
            self._message("Localizando discos…")
        else:
            self._message("Consultando indicadores SMART…")
        self._controls()
        self.query.hide()
        self.cancel.show()
        self.cancel.setEnabled(True)
        self.cancel.setFocus()

    def stopping(self):
        self.cancel.setEnabled(False)
        self._message("Aguardando encerramento…", "warning")

    def completed(self, report: Discovery | Result | None, reason: str):
        self.cancel.hide()
        self.query.show()
        if reason == START_FAILED:
            self.select_provider("")
        if isinstance(report, Discovery):
            for i, device in enumerate(report.devices, 1):
                self.devices.addItem(f"Disco {i}  •  {_kind(device)}  •  {device.name}")
            self.devices.setCurrentIndex(-1)
        self._controls()
        state = report.operation if report else _ERRORS.get(reason, Operation.INVALID)
        if isinstance(report, Discovery) and state in (
            Operation.COMPLETE,
            Operation.PARTIAL,
        ):
            count = self.devices.count()
            note = "Selecione um disco." if count else "Nenhum disco elegível."
            if state == Operation.PARTIAL:
                note += " Descoberta parcial. Há falhas ou registros omitidos."
            self._message(note, "warning" if state == Operation.PARTIAL else "muted")
        else:
            self._message(
                f"{state.value}. {_NOTES.get(state, '')}".strip(),
                "good" if state == Operation.COMPLETE else "warning",
            )
        if isinstance(report, Result) and report.reading:
            self._display(report)
        elif isinstance(report, Result) and report.health == Health.CRITICAL:
            self._message(
                f"{state.value} • Crítico • Falha SMART com dados incompletos.",
                "critical",
            )
        if self.query.isEnabled():
            self.query.setFocus()
        elif self.devices.isEnabled():
            self.devices.setFocus()
        else:
            self.choose.setFocus()

    def _display(self, report):
        data = report.reading
        self._previous = self.devices.currentText()
        self.history.hide()
        for old in self._cards:
            old.hide()
            old.deleteLater()
        identity = Card("Disco físico", "storage")
        for title, value in (
            ("Modelo", data.model),
            ("Tipo", _kind(data.device)),
            ("Capacidade", capacity(data.capacity)),
            ("Firmware", data.firmware),
            ("Temperatura", number(data.temperature, " °C")),
            ("Horas de uso", number(data.hours, " h")),
            ("Ciclos de energia", number(data.cycles)),
        ):
            identity.row(title, value or MISSING)
        health = Card("Condição SMART", "shield")
        role = {Health.PASSED: "good", Health.CRITICAL: "critical"}.get(
            report.health, "warning"
        )
        health.body.addWidget(label(report.health.value, role))
        health.row(
            "Estado reportado",
            {True: "Aprovado", False: "Falha"}.get(data.passed, MISSING),
        )
        self._cards = [identity, health]
        if data.nvme:
            log = data.nvme
            for name, value in (
                (
                    "Avisos críticos",
                    f"0x{log.warning:02X}" if log.warning is not None else MISSING,
                ),
                ("Reserva disponível", number(log.spare, "%")),
                ("Limite da reserva", number(log.threshold, "%")),
                ("Vida útil consumida", number(log.used, "%")),
                ("Erros de mídia e integridade", number(log.media_errors)),
                ("Desligamentos inseguros", number(log.unsafe_shutdowns)),
            ):
                health.row(name, value)
            identity.body.addWidget(
                label(
                    "O desgaste estimado pelo controlador pode "
                    "ultrapassar 100% sem indicar falha imediata.",
                    "note",
                    wrap=True,
                )
            )
        else:
            health.body.addWidget(
                label(
                    "Os valores brutos dependem do fabricante. "
                    "Confira a documentação do modelo antes de interpretá-los.",
                    "note",
                    wrap=True,
                )
            )
            if data.attributes:
                self._cards.append(_table(data.attributes))
            else:
                health.body.addWidget(label("Atributos indisponíveis.", "warning"))
        for notice in report.notices:
            health.body.addWidget(label(notice, "warning", wrap=True))
        self._arrange()
