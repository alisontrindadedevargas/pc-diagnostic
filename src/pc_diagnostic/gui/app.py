"""Desktop entry point, also installed in environments without Qt."""

import sys


def main() -> int:
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print(
            "Não foi possível carregar o PySide6. Na raiz do projeto, execute "
            'python -m pip install -e ".[gui]"',
            file=sys.stderr,
        )
        return 1

    from .theme import configure
    from .window import MainWindow

    app = QApplication([sys.argv[0]])
    configure(app)
    window = MainWindow()
    window.show()
    return app.exec()
