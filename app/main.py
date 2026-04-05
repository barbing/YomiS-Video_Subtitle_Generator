from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app.ui.main_window import MainWindow
from app.ui.styles import build_stylesheet


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setOrganizationName("YomiSub")
    app.setApplicationName("YomiSub Studio")
    app.setStyle("Fusion")
    app.setStyleSheet(build_stylesheet())

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
