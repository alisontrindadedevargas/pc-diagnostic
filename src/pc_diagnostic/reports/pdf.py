"""Render plain text onto A4 pages in memory. No HTML or external resources."""

from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QPointF, QRectF
from PySide6.QtGui import (
    QColor,
    QFont,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QTextLayout,
    QTextOption,
)

from .models import Section, Snapshot, Table, Topic

_INK = "#152938"
_MUTED = "#475e70"
_TEAL = "#006e64"
_RED = "#a12730"


def _date(value):
    return value.strftime("%d/%m/%Y %H:%M:%S UTC") if value else "Horário indisponível"


class _Pages:
    def __init__(self, writer: QPdfWriter, painter: QPainter, report: Snapshot):
        self.writer = writer
        self.p = painter
        self.width = writer.width()
        self.bottom = writer.height() - 85
        self.report = report
        self.page = 0
        self.y = 0

    def _box(self, x, y, width, height, color):
        self.p.fillRect(QRectF(x, y, width, height), QColor(color))

    def _layout(self, text, width, size, bold=False):
        font = QFont("Segoe UI")
        font.setPixelSize(size)
        font.setBold(bold)
        layout = QTextLayout(text, font, self.writer)
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        layout.beginLayout()
        height = 0
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(width)
            line.setPosition(QPointF(0, height))
            height += line.height() + 2
        layout.endLayout()
        return layout, height

    def _text(self, text, x, y, width, size, color=_INK, bold=False):
        layout, height = self._layout(text, width, size, bold)
        self.p.setPen(QColor(color))
        layout.draw(self.p, QPointF(x, y))
        return height

    def _page(self, section: Section):
        if self.page and not self.writer.newPage():
            raise OSError("Page creation failed")
        self.page += 1
        self._box(0, 0, self.width, self.writer.height(), "#ffffff")
        self._box(0, 0, 10, 72, _TEAL)
        self._text("PC Diagnostic", 28, 0, 500, 34, _INK, True)
        self._text("RELATÓRIO TÉCNICO", 29, 47, 470, 18, _TEAL, True)
        self._text("GERADO EM", self.width - 328, 6, 328, 16, _MUTED, True)
        self._text(_date(self.report.generated_at), self.width - 328, 33, 328, 21)
        self._box(0, 98, self.width, 2, "#c4d7df")
        self._box(0, self.bottom + 28, self.width, 2, "#c4d7df")
        self._text(
            "PC Diagnostic   /   Uso técnico local",
            0,
            self.bottom + 44,
            self.width - 200,
            17,
            _MUTED,
        )
        self._text(
            f"Página {self.page}",
            self.width - 144,
            self.bottom + 44,
            144,
            18,
            _TEAL,
            True,
        )
        self._text(section.topic.value, 0, 122, self.width - 340, 31, _TEAL, True)
        clock = {
            Topic.MONITORING: "ÚLTIMA AMOSTRA",
            Topic.SENSORS: "ÚLTIMA AMOSTRA",
            Topic.STORAGE: "FIM DA CONSULTA",
        }.get(section.topic, "INÍCIO DA COLETA")
        self._text(clock, self.width - 328, 110, 328, 15, _MUTED, True)
        self._text(_date(section.timestamp), self.width - 328, 132, 328, 20, _MUTED)
        state = section.status
        if section.critical:
            state = "CRÍTICO  •  " + state
        if section.previous:
            state = "Histórico anterior à última tentativa  •  " + state
            if section.last_attempt:
                state += f"  •  Última tentativa ({section.last_attempt})"
        self.y = (
            176
            + self._text(
                state, 0, 170, self.width, 20, _RED if section.critical else _INK, True
            )
            + 18
        )

    def _row(self, values, header=False):
        weights = {
            2: (0.36, 0.64),
            4: (0.43, 0.19, 0.19, 0.19),
            5: (0.17, 0.17, 0.17, 0.29, 0.20),
        }[len(values)]
        cells = []
        height = 0
        x = 0
        for index, (value, weight) in enumerate(zip(values, weights, strict=True)):
            width = weight * self.width
            layout, h = self._layout(
                value, width - 26, 18 if header else 20, header or index == 0
            )
            cells.append((x + 13, layout))
            x += width
            height = max(height, h)
        return cells, height + 16

    def _paint(self, row, background, color):
        cells, h = row
        if self.y + h > self.bottom:
            raise ValueError("Row exceeds safe page area")
        self._box(0, self.y, self.width, h, background)
        self.p.setPen(QColor(color))
        for x, layout in cells:
            layout.draw(self.p, QPointF(x, self.y + 8))
        self.y += h

    def _table(self, section: Section, table: Table):
        head = self._row(table.headers, True)
        title, th = self._layout(table.title, self.width, 23, True)
        for index, values in enumerate(table.rows):
            row = self._row(values)
            if index == 0 or self.y + row[1] > self.bottom:
                if self.y + th + head[1] + row[1] + 12 > self.bottom:
                    self._page(section)
                self.p.setPen(QColor(_INK))
                title.draw(self.p, QPointF(0, self.y))
                self.y += th + 12
                self._paint(head, "#203949", "#ffffff")
            self._paint(row, "#edf4f6" if index % 2 == 0 else "#f8fafb", _INK)
        self.y += 22

    def render(self):
        for section in self.report.sections:
            self._page(section)
            note, h = self._layout(section.note, self.width - 32, 19)
            self._box(0, self.y, self.width, h + 24, "#e2f5f0")
            self.p.setPen(QColor(_TEAL))
            note.draw(self.p, QPointF(16, self.y + 12))
            self.y += h + 46
            for table in section.tables:
                self._table(section, table)


def generate(report: Snapshot) -> bytes:
    if not report.sections:
        raise ValueError("No results")
    buffer = QBuffer()
    if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError("Buffer unavailable")
    writer = QPdfWriter(buffer)
    writer.setResolution(144)
    writer.setPageLayout(
        QPageLayout(
            QPageSize(QPageSize.PageSizeId.A4),
            QPageLayout.Orientation.Portrait,
            QMarginsF(14, 14, 14, 14),
            QPageLayout.Unit.Millimeter,
        )
    )
    writer.setTitle("PC Diagnostic · Relatório técnico")
    writer.setCreator("PC Diagnostic")
    writer.setAuthor("PC Diagnostic")
    painter = QPainter()
    if not painter.begin(writer):
        raise OSError("PDF unavailable")
    try:
        _Pages(writer, painter, report).render()
    finally:
        ended = painter.end()
    data = bytes(buffer.data())
    if (
        not ended
        or not data.startswith(b"%PDF-")
        or not data.rstrip().endswith(b"%%EOF")
    ):
        raise OSError("Incomplete document")
    return data
