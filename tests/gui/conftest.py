import os
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

# The optional suite is not collected in a core-only installation.
collect_ignore = (
    [
        "test_desktop.py",
        "test_inventory.py",
        "test_monitoring.py",
        "test_sensors.py",
        "test_reports.py",
        "test_storage_health.py",
    ]
    if find_spec("PySide6") is None
    else []
)


@pytest.fixture(scope="session", autouse=True)
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    from pc_diagnostic.gui.theme import configure

    application = QApplication([])
    if sys.platform == "win32" and not QFontDatabase.families():
        fonts = Path(os.environ["WINDIR"]) / "Fonts"
        for font in ("segoeui.ttf", "segoeuib.ttf"):
            QFontDatabase.addApplicationFont(str(fonts / font))
    configure(application)
    yield application
