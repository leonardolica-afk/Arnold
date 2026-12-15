"""Arnold desktop application entry point.

    python -m arnold            (from the repository: python main.py)
"""
from __future__ import annotations

import logging
import sys


def main(argv: list[str] | None = None) -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    from .core import logsetup

    logsetup.configure()
    log = logging.getLogger("arnold")
    args = list(sys.argv if argv is None else argv)
    demo = "--ui-demo" in args          # show the Project map fixture on the stage (no model involved)
    args = [a for a in args if a != "--ui-demo"]
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(args)
    app.setApplicationName("Arnold")
    app.setOrganizationName("Arnold")
    from .services import Services
    from .ui import theme, tuning
    from .ui.main_window import MainWindow

    theme.apply(app)
    for problem in tuning.reload():
        log.warning("ui tuning: %s", problem)
    services = Services()
    notes = services.start()
    for note in notes:
        log.info("start-up: %s", note)
    window = MainWindow(services)
    window.show()
    window.request_greeting()          # Arnold speaks first, once it is usable
    if demo:
        window.show_demo_diagram()
    code = app.exec()
    services.shutdown()  # idempotent; covers exits that bypass closeEvent
    return code


if __name__ == "__main__":
    sys.exit(main())
