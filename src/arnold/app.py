"""Arnold desktop application entry point.

    python -m arnold            (from the repository: python main.py)
"""
from __future__ import annotations

import logging
import re
import sys


def main(argv: list[str] | None = None) -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    from .core import logsetup

    logsetup.configure()
    log = logging.getLogger("arnold")
    args = list(sys.argv if argv is None else argv)
    # Developer-only: show a fixture from tests/fixtures/visual on the stage (graph, chart, orbit,
    # globe, plot_line, sim_double_slit, board, ...; no model involved). ``--ui-demo`` is the older spelling of ``--visual-demo graph``.
    demo = ""
    if "--ui-demo" in args:
        demo = "graph"
    if "--visual-demo" in args:
        i = args.index("--visual-demo")
        demo = args[i + 1] if i + 1 < len(args) and re.fullmatch(r"[a-z0-9_]{1,40}", args[i + 1]) else "graph"
        del args[i:i + (2 if i + 1 < len(args) and args[i + 1] == demo else 1)]
    args = [a for a in args if a != "--ui-demo"]
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    # Qt WebEngine (visual answers) shares the GL context with the widgets; must precede QApplication.
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(args)
    app.setApplicationName("Arnold")
    app.setOrganizationName("Arnold")
    from .core.config import read_json
    from .core.paths import data_dir
    from .ui import theme, tuning
    from .ui.boot import BootWindow

    theme.apply(app)
    for problem in tuning.reload():
        log.warning("ui tuning: %s", problem)
    outline = BootWindow.open(read_json(data_dir() / "config.json") or {})     # seen while the rest is being built
    step = outline.step if outline is not None else (lambda: None)
    from .services import Services

    step()
    from .ui.main_window import MainWindow

    step()
    services = Services()
    step()
    notes = services.start()
    step()
    services.start_network_watch()      # OS reachability for the notifications (no probing)
    for note in notes:
        log.info("start-up: %s", note)
    window = MainWindow(services, step)
    window.show()
    if outline is not None:
        outline.leave()
    window.request_greeting()          # Arnold speaks first, once it is usable
    if demo:
        window.show_demo_visual(demo)
    code = app.exec()
    services.shutdown()  # idempotent; covers exits that bypass closeEvent
    return code


if __name__ == "__main__":
    sys.exit(main())
