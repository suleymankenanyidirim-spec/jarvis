"""Uygulama giriş noktası."""

from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication

from esp_twin import APP_ID, APP_NAME

from .main_window import MainWindow


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_ID)
    window = MainWindow()
    window.show()
    if len(argv) > 1:
        window.load_model(argv[1])
    return app.exec()
