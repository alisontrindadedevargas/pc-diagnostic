"""Explicit local sensor sessions, with a compact view for narrow windows."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pc_diagnostic.sensors.models import Kind, Sample, Source, State
from pc_diagnostic.sensors.session import Row, Session

from .controller import CANCELLED, Controller
from .theme import icon
from .widgets import Card, label

_MESSAGES = {
    State.EMPTY: "Nenhum sensor compatível disponível.",
    State.UNAVAILABLE: "Provedor indisponível ou sensores sem identificação segura.",
    State.AUTH: "O servidor exige autorização. A autenticação não é suportada.",
    State.INVALID: "Resposta inválida ou incompatível do provedor.",
    State.TIMEOUT: "Tempo limite do provedor atingido.",
    State.LIMIT: "O provedor excedeu os limites da sessão.",
}

_TYPES = {
    Kind.TEMPERATURE: "Temperatura",
    Kind.FAN: "Ventoinha",
    Kind.VOLTAGE: "Tensão",
    Kind.POWER: "Potência",
}


def _value(value, unit):
    if value is None:
        return "—"
    digits = 3 if unit == "V" else 2
    text = f"{value:.{digits}f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{text} {unit}"


def _cells(row: Row, compact: bool, historical: bool) -> tuple[str, ...]:
    item = row.reading
    sensor = f"#{item.identifier:02d}  {item.name}"
    category = f"{item.category} · {_TYPES[item.kind]}"
    current = _value(row.stats.current, item.unit) if row.present else "Ausente"
    low = _value(row.stats.minimum, item.unit)
    high = _value(row.stats.maximum, item.unit)
    limits = []
    if item.high is not None:
        limits.append("Alto " + _value(item.high, item.unit))
    if item.critical is not None:
        limits.append("Crítico " + _value(item.critical, item.unit))
    if compact:
        lines = [
            sensor,
            category,
            f"{'Último' if historical else 'Atual'}   {current}",
            f"Mín.   {low}      Máx.   {high}",
        ]
        return ("\n".join(lines + limits),)
    return (sensor + "\n" + category, current, low, high, "\n".join(limits) or "—")


class SensorsPage(QScrollArea):
    def __init__(self, controller: Controller):
        super().__init__()
        self.controller = controller
        self.session = Session()
        self._fresh = False
        self._historical = False
        self._compact = False
        self.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(label("Sensores de hardware", "title", wrap=True))
        self.windows = controller.source == Source.WINDOWS
        provider = Card(controller.source or "Plataforma indisponível", "shield")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(8085)
        self.port.setAccessibleName("Porta local")
        self.confirm = QCheckBox("Confirmo o uso exclusivo de loopback")
        if self.windows:
            line = QHBoxLayout()
            line.addWidget(label("127.0.0.1   /   Porta"))
            line.addWidget(self.port)
            line.addStretch()
            provider.body.addLayout(line)
            provider.body.addWidget(
                label(
                    "Use uma instalação confiável com servidor restrito "
                    "a este computador. "
                    "A conexão local não verifica essa restrição. "
                    "Se não puder confirmá-la, não use a integração.",
                    "note",
                    wrap=True,
                )
            )
            provider.body.addWidget(self.confirm)
            self.confirm.toggled.connect(self._enable)
            self.port.valueChanged.connect(lambda: self.confirm.setChecked(False))
        else:
            provider.body.addWidget(
                label(
                    "Temperaturas e ventoinhas disponíveis no Linux. "
                    "Os limites são informados pelo provedor.",
                    "note",
                    wrap=True,
                )
            )
        layout.addWidget(provider)
        self.action = QPushButton("Iniciar leitura")
        self.action.setIcon(QIcon(icon("run")))
        self.action.clicked.connect(self._toggle)
        layout.addWidget(self.action)
        self.status = label(
            "Aguardando início manual. Intervalo alvo de 2 s.", "muted", wrap=True
        )
        layout.addWidget(self.status)
        self.timestamp = label("", "note", wrap=True)
        self.timestamp.hide()
        layout.addWidget(self.timestamp)
        self.table = QTableWidget()
        self.table.setAccessibleName("Leituras e extremos da sessão")
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(220)
        layout.addWidget(self.table, 1)
        layout.addWidget(
            label(
                "Mínimos e máximos da sessão • — indica dado indisponível.",
                "note",
                wrap=True,
            )
        )
        self.setWidget(page)
        self._render()
        self._enable()
        controller.sensor_sampled.connect(self.sampled)
        controller.sensor_waiting.connect(
            lambda: self._status("Aguardando a primeira leitura…")
        )

    def _enable(self):
        self.action.setEnabled(
            self.controller.source is not None
            and (not self.windows or self.confirm.isChecked())
        )

    def _toggle(self):
        if self.controller.active:
            if self.controller.sensors:
                self.controller.cancel()
        else:
            self.controller.start_sensors(
                self.port.value(), confirmed=self.confirm.isChecked()
            )

    def _status(self, text: str, role="muted"):
        self.status.setText(text)
        self.status.setObjectName(role)
        self.status.style().polish(self.status)

    @property
    def awaiting_sample(self):
        return self._fresh

    def started(self):
        self._fresh = True
        self.port.setEnabled(False)
        self.confirm.setEnabled(False)
        self.action.setText("Interromper leitura")
        self.action.setIcon(QIcon(icon("stop")))
        self._status("Iniciando sensores…")

    def sampled(self, sample: Sample):
        if self._fresh:
            self.session = Session()
            self._fresh = False
            self._historical = False
        self.session.add(sample)
        if sample.state == State.PARTIAL:
            self._status(
                "Leituras parciais • dados indisponíveis ou ambíguos.", "warning"
            )
        else:
            self._status("Leitura ativa • intervalo alvo de 2 s", "good")
        self._render()

    def stopping(self):
        self.action.setEnabled(False)
        self._status("Encerrando leitura…")

    def completed(self, state: State | None, reason: str):
        self.action.setText("Iniciar leitura")
        self.action.setIcon(QIcon(icon("run")))
        self.port.setEnabled(True)
        self.confirm.setEnabled(True)
        self.confirm.setChecked(False)
        self._enable()
        if reason == CANCELLED:
            self._status("Leitura encerrada.")
        else:
            self._status(reason or _MESSAGES[state], "warning")
        self._historical = True
        self._render()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = event.size().width() < 820
        if self._compact != compact:
            self._compact = compact
            self._render()

    def _render(self):
        last = self.session.latest
        if last:
            prefix = "Histórico" if self._historical else "Sessão"
            self.timestamp.setText(
                f"{prefix} • {last.collected_at:%d/%m/%Y %H:%M:%S} UTC"
                f" • {int(last.elapsed)} s • {len(last.readings)} sensores"
            )
            self.timestamp.show()
        headings = [
            "Sensor",
            "Último" if self._historical else "Atual",
            "Mínimo",
            "Máximo",
            "Limites do provedor",
        ]
        table = self.table
        table.setColumnCount(1 if self._compact else len(headings))
        table.setHorizontalHeaderLabels(headings[: table.columnCount()])
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        if not self._compact:
            for column, width in ((0, 242), (4, 176)):
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
                header.resizeSection(column, width)
        table.setRowCount(len(self.session.rows))
        for index, row in enumerate(self.session.rows.values()):
            for col, text in enumerate(_cells(row, self._compact, self._historical)):
                cell = table.item(index, col)
                if cell is None:
                    cell = QTableWidgetItem()
                    table.setItem(index, col, cell)
                cell.setText(text)
                if col:
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                cell.setForeground(
                    QColor("#61e1cd")
                    if col == 1
                    and row.present
                    and row.stats.current is not None
                    and not self._historical
                    else QColor("#f2f7fc")
                )
            table.setRowHeight(index, 126 if self._compact else 54)
