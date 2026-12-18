"""Screenshot visual specs in the real page, with WebGL on the real GPU path (development aid).

    .venv\\Scripts\\python.exe -I scripts\\visual_shots.py <out dir> <WxH> name=spec.json[#item-id | #hover:x,y] ...
    .venv\\Scripts\\python.exe -I scripts\\visual_shots.py <out dir> <WxH> @<run>.specs\\args.txt

"name=@gallery" / "name=@gallery-pt" shows the example gallery; "#item-id" selects an item after
rendering, "#hover:x,y" moves the pointer there. Specs go through visual.spec.checked_proposal like any
model output. The window opens on screen: Chromium pauses animation frames while it is covered, so a
covered window can give blank or half-drawn shots; render a small spec first as a warm-up, or set
SHOT_WAIT (seconds after "rendered", default 1.5) higher.
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if len(sys.argv) < 4:
    sys.exit(__doc__)
OUT = Path(sys.argv[1])
W, H = (int(v) for v in sys.argv[2].split("x"))
ARGS: list = []
for arg in sys.argv[3:]:
    if arg.startswith("@"):
        ARGS += [ln.strip() for ln in Path(arg[1:]).read_text(encoding="utf-8").splitlines() if ln.strip()]
    else:
        ARGS.append(arg)
WAIT = float(os.environ.get("SHOT_WAIT", "1.5"))
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
from PySide6.QtCore import QCoreApplication, QPoint, QPointF, Qt  # noqa: E402

QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication(sys.argv)
from arnold.ui.visual_host import VisualHost  # noqa: E402
from arnold.visual import gallery  # noqa: E402
from arnold.visual.spec import checked_proposal  # noqa: E402


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


parent = QWidget()
parent.setStyleSheet("background:#0b0f13")
parent.resize(W, H)
parent.show()
host = VisualHost(parent)
log = {"rendered": [], "failed": []}
host.rendered.connect(lambda r: log["rendered"].append(r))
host.failed.connect(lambda r, m: log["failed"].append((r, m)))
OUT.mkdir(parents=True, exist_ok=True)
for arg in ARGS:
    name, _, src = arg.partition("=")
    src, _, action = src.partition("#")
    if src == "@gallery":
        spec = gallery.board(False)
    elif src == "@gallery-pt":
        spec = gallery.board(True)
    else:
        spec = json.loads(Path(src).read_text(encoding="utf-8"))
    spec = checked_proposal(spec)
    rev = host.present(spec)
    t0 = time.time()
    while time.time() - t0 < 30 and rev not in log["rendered"] and not any(r == rev for r, _ in log["failed"]):
        app.processEvents()
        time.sleep(0.01)
    host.set_opacity(1.0)
    pump(WAIT)
    if action.startswith("hover:"):
        x, y = (int(v) for v in action[6:].split(","))
        target = host.view.focusProxy() or host.view
        ev = QMouseEvent(QMouseEvent.Type.MouseMove, QPointF(x, y), QPointF(target.mapToGlobal(QPoint(x, y))),
                         Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(target, ev)
        pump(0.6)
    elif action:
        host.focus_item(action)
        pump(0.8)
    ok = rev in log["rendered"]
    print(("OK  " if ok else "FAIL"), name, [m for r, m in log["failed"] if r == rev], flush=True)
    host.view.grab().save(str(OUT / f"{name}.png"))
host.shutdown()
parent.close()
pump(0.3)
