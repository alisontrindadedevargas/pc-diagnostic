"""Visual identity and hand-drawn line icons for the desktop client."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

_PATHS = {
    "report": "M5 2H14L19 7V22H5Z M14 2V7H19 M9 11H15M9 15H15M9 19H12",
    "brand": "M2 13H7L10 5L14 19L17 11H22",
    "system": "M3 4H21V17H3Z M12 17V21M8 21H16",
    "cpu": (
        "M5 5H19V19H5Z M9 9H15V15H9Z M9 2V5M15 2V5M9 19V22M15 19V22 "
        "M2 9H5M2 15H5M19 9H22M19 15H22"
    ),
    "memory": (
        "M2 6H22V17H14L12 15L10 17H2Z M6 10V13M10 10V13M14 10V13M18 10V13 "
        "M5 17V19M8 17V19M16 17V19M19 17V19"
    ),
    "storage": "M2 14L5 5H19L22 14V20H2Z M2 14H22M6 17H7M10 17H11",
    "shield": "M12 2L21 6V11Q21 18 12 22Q3 18 3 11V6Z M8 12L11 15L16 9",
    "list": "M8 6H21M8 12H21M8 18H21M3 6H4M3 12H4M3 18H4",
    "run": "M6 4L19 12L6 20Z",
    "stop": "M5 5H19V19H5Z",
    "board": "M3 3H21V21H3Z M6 6H12V12H6Z M16 6V12M18 6V12M6 16H13M6 18H15",
    "battery": "M2 6H20V18H2Z M22 10V14M6 10V14M10 10V14M14 10V14",
    "bios": "M5 6H19V18H5Z M8 3V6M12 3V6M16 3V6M8 18V21M12 18V21M16 18V21M8 10H10",
}


def icon(name: str, size: int = 20) -> QPixmap:
    color = "#092825" if name in ("run", "stop", "brand") else "#58dfc9"
    background = (
        '<rect width="24" height="24" rx="6" fill="#58dfc9"/>'
        if name == "brand"
        else ""
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{background}'
        f'<path d="{_PATHS[name]}" fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linejoin="round" stroke-linecap="round"/></svg>'
    )
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    with QPainter(pixmap) as painter:
        QSvgRenderer(svg.encode()).render(painter)
    pixmap.setDevicePixelRatio(2)
    return pixmap


def configure(app: QApplication) -> None:
    app.setApplicationName("PC Diagnostic")
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(icon("brand", 48)))
    app.setStyleSheet(STYLE)


STYLE = """
QWidget {
    color: #f2f7fc;
    font-size: 14px;
}
QMainWindow, QScrollArea, QWidget#page { background: #101822; border: none; }
QTabWidget::pane { border: 0; background: #101822; }
QTabBar::tab {
    background: #101822;
    color: #bdccda;
    padding: 12px 10px;
    border-bottom: 2px solid #304152;
}
QTabBar::tab:selected { color: #61e1cd; border-color: #58dfc9; }
QTabBar::tab:hover { background: #192634; }
QTabBar::tab:disabled { color: #8496a8; }
QFrame#header { background: #15212e; border-bottom: 1px solid #2a3949; }
QFrame#card {
    background: #192634;
    border: 1px solid #304152;
    border-radius: 14px;
}
QLabel { background: transparent; }
QLabel#brand { font-size: 21px; font-weight: 700; }
QLabel#title { font-size: 25px; font-weight: 700; }
QLabel#heading { font-size: 17px; font-weight: 600; }
QLabel#muted, QCheckBox { color: #bdccda; }
QLabel#note { color: #adc1d3; font-size: 13px; }
QLabel#good { color: #61e1cd; font-weight: 600; }
QLabel#warning { color: #ffcf83; font-weight: 600; }
QLabel#critical { color: #ff9999; font-weight: 700; font-size: 17px; }
QPushButton#secondary {
    background: #192634; color: #61e1cd; border: 1px solid #446579;
}
QPushButton#secondary:hover { background: #233747; }
QPushButton#secondary:disabled { color: #8496a8; border-color: #304152; }
QPushButton#secondary:focus, QComboBox:focus { border: 1px solid #61e1cd; }
QSpinBox {
    background: #101822; border: 1px solid #446579;
    padding: 6px; border-radius: 6px; min-width: 70px;
}
QSpinBox:disabled { color: #adc1d3; }
QComboBox {
    background: #192634; border: 1px solid #446579;
    padding: 10px; border-radius: 9px;
}
QComboBox QAbstractItemView, QTableWidget {
    background: #14202c; alternate-background-color: #1d2c3b; border: none;
    selection-background-color: #245450; selection-color: #f2f7fc;
}
QHeaderView::section {
    background: #26394a; color: #bdccda; padding: 5px 9px; border: none;
}
QLabel#value { font-weight: 600; }
QPushButton {
    background: #58dfc9;
    color: #092825;
    font-weight: 700;
    border: 2px solid transparent;
    padding: 10px 16px;
    border-radius: 9px;
}
QPushButton:hover { background: #84eedc; }
QPushButton:pressed { background: #43c0ae; }
QPushButton:disabled { background: #344555; color: #c4d3df; }
QPushButton:focus, QCheckBox:focus { border: 2px solid #e0fffa; }
QCheckBox { spacing: 8px; padding: 6px; border: 2px solid transparent; }
QCheckBox:disabled { color: #99adbf; }
QCheckBox::indicator { width: 17px; height: 17px; }
QCheckBox::indicator:unchecked {
    background: #192634;
    border: 1px solid #8da6b9;
    border-radius: 4px;
}
QProgressBar {
    border: none;
    border-radius: 4px;
    background: #344557;
}
QProgressBar::chunk { background: #4cd3bc; border-radius: 4px; }
QScrollBar:vertical { background: #101822; width: 12px; }
QScrollBar::handle:vertical {
    background: #50657a;
    min-height: 35px;
    border-radius: 6px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
"""
