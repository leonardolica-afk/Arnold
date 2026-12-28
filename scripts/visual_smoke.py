"""Draw every visual fixture in the real page and report what happened (development aid).

    .venv\\Scripts\\python.exe -I scripts\\visual_smoke.py [--gpu] [--shots <folder>] [--fps] [names...]

A name is a fixture (tests/fixtures/visual/<name>.json), ``lab:<id>`` / ``lab:<id>:<preset>`` or ``tour:<id>`` (the set
of views that answers "show me", taken through every part of its talk); ``labs`` is every lab, ``presets`` every preset
of every lab and ``tours`` every tour. ``record:<entry>:<n>`` is a picture of Arnold's own record, ``record:<entry>`` all of that entry, and ``record`` all of them. --fps watches the page for one second and prints its frame times; for a tour that
is the second in which it moves to its next part.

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
WATCH = """(function(){var a=[],l=performance.now(),e=l+1000;window.__fps=null;(function f(t){a.push(t-l);l=t;
if(t<e)requestAnimationFrame(f);else{a.shift();a.sort(function(x,y){return x-y});window.__fps=[a.length,a[Math.floor(a.length*.95)],a[a.length-1]]}})(l)})()"""


def load(name: str) -> dict:
    if name.startswith("tour:"):
        from arnold.visual import tours

        return tours.tour(name.split(":")[1]).spec
    if name.startswith("record:"):
        from arnold.record import entries

        _, ident, n = name.split(":")
        return entries.by_id()[ident].visuals[int(n)]
    if not name.startswith("lab:"):
        return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))
    from arnold.visual import labs

    _, lab_id, *preset = name.split(":")
    return labs.spec_for(lab_id, preset=preset[0] if preset else None)


def expand(names: list[str]) -> list[str]:
    from arnold.record import entries
    from arnold.visual.lab_catalog import LABS

    out: list[str] = []
    for n in names or sorted(p.stem for p in FIX.glob("*.json")):
        if n == "labs":
            out += [f"lab:{x['id']}" for x in LABS]
        elif n == "tours":
            out += [f"tour:{x['id']}" for x in LABS]
        elif n.startswith("record:") and n.count(":") == 1:        # every picture of one entry: record:version.0.70
            ident = n.split(":")[1]
            out += [f"{n}:{i}" for i in range(len(entries.by_id()[ident].draw))]
        elif n == "record":
            out += [f"record:{e.id}:{i}" for e in entries.every() for i in range(len(e.draw))]
        elif n == "presets":
            out += [f"lab:{x['id']}:{p['id']}" for x in LABS for p in x["presets"]]
        else:
            out.append(n)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--shots", type=Path)
    ap.add_argument("--size", default="1100x700")
    ap.add_argument("--fps", action="store_true")
    ap.add_argument("--wait", type=float, default=1.4)
    ap.add_argument("--do", default="", help="JavaScript to run in the page before the picture is taken (pick a mark, turn the chart)")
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
    from PySide6.QtCore import QCoreApplication, QEventLoop, Qt, QTimer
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

    def pump(seconds, until=None):
        # a real event loop: polling with sleeps would drop the page's frames and spoil --fps
        loop, limit = QEventLoop(), QTimer()
        limit.setSingleShot(True)
        limit.timeout.connect(loop.quit)
        limit.start(int(seconds * 1000))
        tick = QTimer()
        if until is not None:
            tick.timeout.connect(lambda: until() and loop.quit())
            tick.start(15)
        loop.exec()
        tick.stop()

    names = expand(args.names)
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    bad = 0
    for name in names:
        spec = load(name)
        console.clear()
        t0 = time.time()
        beats: list = []
        if name.startswith("tour:"):
            from arnold.visual import tours

            beats = tours.tour(name.split(":")[1]).beats
        rev = host.present(spec, story=bool(beats))
        settled = lambda: rev in log["rendered"] or any(r == rev for r, _ in log["failed"])  # noqa: E731
        if not settled():
            pump(30, settled)
        dt = time.time() - t0
        host.set_opacity(1.0)
        pump(args.wait)
        if args.do:
            host.view.page().runJavaScript(args.do)
            pump(0.7)
        speed: list = []
        if args.fps:
            host.view.page().runJavaScript(WATCH)
            pump(1.1)
            host.view.page().runJavaScript("JSON.stringify(window.__fps)", 0, lambda v: speed.append(json.loads(v or "null")))
            pump(2, lambda: bool(speed))
        errs = [c for c in console if "rror" in c or "ncaught" in c or "fail" in c.lower()]
        ok = rev in log["rendered"]
        fails = [m for r, m in log["failed"] if r == rev]
        bad += (not ok) or bool(errs)
        pace = "  {:5.1f} fps, p95 {:4.1f} ms, worst {:5.1f} ms".format(*speed[0]) if speed and speed[0] else ""
        print(f"{'OK  ' if ok and not errs else 'FAIL'} {name:34s} {dt:5.2f}s{pace} {fails} {errs[:3]}", flush=True)
        if args.shots:
            host.view.grab().save(str(args.shots / f"{name.replace(':', '_')}.png"))
        for k, beat in enumerate(beats[1:], 1):
            console.clear()
            if args.fps:
                host.view.page().runJavaScript(WATCH)
            moved = host.play_beat(beat["panel"], beat)
            pump(1.1 if args.fps else 0)
            speed.clear()
            if args.fps:
                host.view.page().runJavaScript("JSON.stringify(window.__fps)", 0, lambda v: speed.append(json.loads(v or "null")))
                pump(2, lambda: bool(speed))
            pump(args.wait)
            errs = [c for c in console if "rror" in c or "ncaught" in c or "fail" in c.lower()]
            bad += (not moved) or bool(errs)
            pace = "  {:5.1f} fps, p95 {:4.1f} ms, worst {:5.1f} ms".format(*speed[0]) if speed and speed[0] else ""
            what = beat.get("preset", "") + "".join(f" {a}={b}" for a, b in beat.get("params", {}).items())
            print(f"{'OK  ' if moved and not errs else 'FAIL'}    part {k}: view {beat['panel'] + 1} {what:22s}{pace} {errs[:3]}", flush=True)
            if args.shots:
                host.view.grab().save(str(args.shots / f"{name.replace(':', '_')}_{k}.png"))
    host.shutdown()
    parent.close()
    pump(0.3)
    print(f"{len(names) - bad}/{len(names)} clean")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
