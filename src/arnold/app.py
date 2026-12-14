"""Arnold desktop application entry point.

    python -m arnold            (from the repository: python main.py)
"""
from __future__ import annotations

import logging
import sys


def main(argv: list[str] | None = None) -> int:
    from PySide6.QtWidgets import QApplication

    from .core import logsetup

    logsetup.configure()
    log = logging.getLogger("arnold")
    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("Arnold")
    app.setOrganizationName("Arnold")
    from .services import Services
    from .ui import theme
    from .ui.main_window import MainWindow

    theme.apply(app)
    services = Services()
    notes = services.start()
    for note in notes:
        log.info("migration: %s", note)
    window = MainWindow(services)
    window.show()
    code = app.exec()
    services.shutdown()  # idempotent; covers exits that bypass closeEvent
    return code


if __name__ == "__main__":
    sys.exit(main())
