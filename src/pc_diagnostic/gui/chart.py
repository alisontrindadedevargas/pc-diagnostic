"""Time-based traces with discrete segments and a fixed percentage axis."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from pc_diagnostic.monitoring.session import WINDOW_SECONDS, Session

from .presentation import EMPTY, MISSING
from .widgets import Card, label


class Chart(QWidget):
    def __init__(self, metric: str, color: str):
        super().__init__()
        self.metric_name = metric
        self.color = QColor(color)
        self.session = Session()
        self.setFixedHeight(162)

    def paintEvent(self, event):
        latest = self.session.latest
        end = latest.elapsed if latest else 0
        span = next((s for s in (10, 30, 60) if end <= s), WINDOW_SECONDS)
        left, top = 44, 10
        width, height = self.width() - left - 8, self.height() - top - 28
        if width <= 0:
            return
        with QPainter(self) as painter:
            font = painter.font()
            font.setPixelSize(12)
            painter.setFont(font)
            for tick in range(0, 101, 25):
                y = top + height * (1 - tick / 100)
                painter.setPen(QColor("#354759"))
                painter.drawLine(QPointF(left, y), QPointF(left + width, y))
                painter.setPen(QColor("#adc1d3"))
                painter.drawText(
                    QRectF(0, y - 9, left - 9, 18),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    f"{tick}%",
                )
            for i, text in enumerate((f"−{span} s", f"−{span // 2} s", "0 s")):
                x = (
                    left
                    + width * i / 2
                    - painter.fontMetrics().horizontalAdvance(text) * i / 2
                )
                painter.drawText(QPointF(x, self.height() - 5), text)

            segments = self.session.segments(self.metric_name)
            if not segments:
                painter.drawText(
                    self.rect(),
                    Qt.AlignmentFlag.AlignCenter,
                    MISSING if latest else "Sem medições",
                )
                return
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            fill = QLinearGradient(0, top, 0, top + height)
            tint = QColor(self.color)
            tint.setAlpha(95)
            fill.setColorAt(0, tint)
            tint.setAlpha(6)
            fill.setColorAt(1, tint)
            for segment in segments:
                points = [
                    QPointF(
                        left + width * (1 + (t - end) / span),
                        top + height * (1 - v / 100),
                    )
                    for t, v in segment
                ]
                path = QPainterPath(points[0])
                for point in points[1:]:
                    path.lineTo(point)
                pen = QPen(self.color, 2)
                painter.strokePath(path, pen)
                path.lineTo(points[-1].x(), top + height)
                path.lineTo(points[0].x(), top + height)
                painter.fillPath(path, fill)
                painter.setPen(pen)
                painter.setBrush(self.color)
                painter.drawEllipse(points[-1], 2.5, 2.5)


class UsageCard(Card):
    def __init__(self, title, image, metric, color):
        self.reading = label(EMPTY, "heading")
        self.reading.setStyleSheet(f"color: {color}; font-size: 21px;")
        super().__init__(title, image, trailing=self.reading)
        self.chart = Chart(metric, color)
        self.chart.setAccessibleName(title)
        self.body.addWidget(self.chart)

    def display(self, session: Session, text: str):
        self.reading.setText(text)
        self.chart.session = session
        self.chart.setAccessibleDescription(text)
        self.chart.update()
