"""Draw every visual fixture in the real page and report what happened (development aid).

    .venv\\Scripts\\python.exe -I scripts\\visual_smoke.py [--gpu] [--shots <folder>] [names...]

Offscreen by default (software rendering, WebGL off: the 2D fallbacks are used). With --gpu the
window is shown on the real platform (WebGL on). Prints, per fixture: rendered or failed, time
to render, console errors from the page, and (with --shots) saves a screenshot.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
FIX = ROOT / "tests" / "fixtures" / "visual"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--shots", type=Path)
    ap.add_argument("--size", default="1100x700")
    ap.add_argument("names", nargs="*")
    args = ap.parse_args()
    if not args.gpu:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu"
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
    console: list[str] = []

    class Grab(logging.Handler):
        def emit(self, record):
            console.append(record.getMessage())

    logging.getLogger("arnold.ui.visual_host").addHandler(Grab())
    logging.getLogger("arnold.ui.visual_host").setLevel(logging.DEBUG)
    from PySide6.QtCore import QCoreApplication, Qt
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    from PySide6.QtWidgets import QApplication, QWidget

    app = QApplication(sys.argv)
    from arnold.ui.visual_host import VisualHost

    w, h = (int(x) for x in args.size.split("x"))
    parent = QWidget()
    parent.setStyleSheet("background:#0b0f13")
    parent.resize(w, h)
    parent.show()
    host = VisualHost(parent)
    log = {"rendered": [], "failed": []}
    host.rendered.connect(lambda r: log["rendered"].append(r))
    host.failed.connect(lambda r, m: log["failed"].append((r, m)))

    def pump(seconds):
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(0.01)

    names = args.names or sorted(p.stem for p in FIX.glob("*.json"))
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    bad = 0
    for name in names:
        spec = json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))
        console.clear()
        t0 = time.time()
        rev = host.present(spec)
        while time.time() - t0 < 30 and rev not in log["rendered"] and not any(r == rev for r, _ in log["failed"]):
            app.processEvents()
            time.sleep(0.01)
        dt = time.time() - t0
        host.set_opacity(1.0)
        pump(1.4)
        errs = [c for c in console if "rror" in c or "ncaught" in c or "fail" in c.lower()]
        ok = rev in log["rendered"]
        fails = [m for r, m in log["failed"] if r == rev]
        bad += (not ok) or bool(errs)
        print(f"{'OK  ' if ok and not errs else 'FAIL'} {name:22s} {dt:5.2f}s {fails} {errs[:3]}", flush=True)
        if args.shots:
            host.view.grab().save(str(args.shots / f"{name}.png"))
    host.shutdown()
    parent.close()
    pump(0.3)
    print(f"{len(names) - bad}/{len(names)} clean")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
