"""Reusable read-only cards. Never interpret collected text as rich text."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .presentation import EMPTY, MISSING, number
from .theme import icon


def label(text: str, role: str = "muted", *, wrap: bool = False) -> QLabel:
    widget = QLabel()
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(role)
    widget.setWordWrap(wrap)
    widget.setText(text)
    return widget


def symbol(name: str, size: int = 20) -> QLabel:
    widget = label("")
    widget.setPixmap(icon(name, size))
    return widget


class Card(QFrame):
    def __init__(self, title: str, image: str, *, trailing: QWidget | None = None):
        super().__init__()
        self.setObjectName("card")
        self.setAccessibleName(title)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(20, 17, 20, 18)
        self.body.setSpacing(10)
        self.body.setAlignment(Qt.AlignmentFlag.AlignTop)
        heading = QHBoxLayout()
        heading.setSpacing(10)
        heading.addWidget(symbol(image))
        heading.addWidget(label(title, "heading"), 1)
        if trailing is not None:
            heading.addWidget(trailing)
        self.body.addLayout(heading)
        self.body.addSpacing(3)
        self.values: dict[str, QLabel] = {}

    def row(self, name: str, text: str = EMPTY) -> None:
        line = QHBoxLayout()
        value = label(text, "value", wrap=True)
        value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        value.setAccessibleName(name)
        self.values[name] = value
        line.addWidget(label(name))
        line.addWidget(value, 1)
        self.body.addLayout(line)

    def fields(self, names: tuple[str, ...]) -> None:
        for name in names:
            self.row(name)

    def update_fields(self, *values: str | None) -> None:
        for widget, text in zip(self.values.values(), values, strict=True):
            widget.setText(MISSING if text is None else text)


class Usage(QWidget):
    def __init__(self, name: str):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        line = QHBoxLayout()
        self.percent = label(EMPTY, "good")
        line.addWidget(label(name), 1)
        line.addWidget(self.percent)
        layout.addLayout(line)
        self.bar = QProgressBar()
        self.bar.setAccessibleName(name)
        self.bar.setRange(0, 1000)
        self.bar.setFixedHeight(8)
        self.bar.setTextVisible(False)
        self.bar.hide()
        layout.addWidget(self.bar)

    def show_value(self, value: float | None) -> None:
        self.percent.setText(number(value, "%"))
        self.bar.setVisible(value is not None)
        if value is not None:
            self.bar.setValue(round(value * 10))
            self.bar.setAccessibleDescription(self.percent.text())
