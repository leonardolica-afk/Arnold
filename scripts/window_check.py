"""Arnold's whole window on the graphics card, measured while a scripted model answers. Opens a real window for about a minute.

    .venv\\Scripts\\python.exe scripts\\window_check.py [--size 1800x1050] [--shots <folder>] [drag] [home]

No real model and no real data: the "model" is a small server of this script on 127.0.0.1 with one fixed answer, the data folder is a
new one in Temp, the credential store lives in memory and the registry is not touched. With ``--shots`` it photographs its own
widgets, never the screen. ``drag`` measures only the Overview's map under the hand, ``home`` only Home at rest.

Each line: how often Qt's animations ran, the frames of the visual page, and the processor time of this process."""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FORM = {"title": "How a heat pump warms a house", "summary": "A little electricity moves a lot of heat.",
 "parts": [{"id": "air", "label": "Outside air", "detail": "Even cold air holds heat", "look": "cloud"}, {"id": "evap", "label": "Evaporator", "detail": "The fluid boils at -25 C", "look": "wave"},
           {"id": "comp", "label": "Compressor", "detail": "Squeezing makes it hot", "look": "gear"}, {"id": "cond", "label": "Condenser", "detail": "Gives heat to the water", "look": "energy"},
           {"id": "valve", "label": "Expansion valve", "detail": "Pressure drops, so it cools", "look": "filter"}, {"id": "house", "label": "House", "detail": "Radiators at 45 C", "look": "person"}],
 "links": [{"from": "air", "to": "evap", "label": "heat"}, {"from": "evap", "to": "comp"}, {"from": "comp", "to": "cond"}, {"from": "cond", "to": "valve"}, {"from": "valve", "to": "evap", "kind": "back"}, {"from": "cond", "to": "house", "label": "heat"}],
 "figures": [{"label": "Temperature", "unit": "C"}],
 "modes": [{"label": "A winter day", "steps": [{"at": "air", "do": "Take", "say": "The air outside is at 2 degrees.", "values": [2]}, {"at": "evap", "do": "Boil", "say": "The cold fluid takes heat and boils.", "values": [-3]},
   {"at": "comp", "do": "Squeeze", "say": "Pressure lifts the temperature.", "values": [70]}, {"at": "cond", "do": "Give", "say": "The heat goes into the water.", "values": [45]},
   {"at": "house", "do": "Warm", "say": "The radiators warm the rooms.", "values": [21]}, {"at": "valve", "do": "Relax", "say": "The fluid cools and starts again.", "values": [-8]}]}]}
THOUGHT = """The user asks how a heat pump works. They like visual explanations.

A heat pump moves heat instead of making it. The refrigerant boils at a low temperature in the evaporator and takes heat from the outside air.

The compressor raises the pressure, and with it the temperature. Wait, does the heat come from the electricity? Only a small part of it does.

The coefficient of performance is Q over W. For a Carnot machine it is T_hot / (T_hot - T_cold): 318 / (318 - 275) = 7.4. Real machines reach 3 to 5.

So the final answer: four parts in a loop, then the formula, then a small table with numbers."""
ANSWER = """A heat pump does not make heat, it **moves** heat from the outside air into your house. Four parts work in a loop.

1. In the evaporator a cold fluid boils and takes heat from the outside air, even at 2 °C.
2. The compressor squeezes the vapour, and it becomes hot.
3. In the condenser it gives its heat to the water of the radiators.
4. The expansion valve lets the pressure fall. The fluid is cold again, and the loop starts anew.

How good it is says one number, the coefficient of performance $\\mathrm{COP} = Q/W$. The best that nature allows is

$$\\mathrm{COP}_{\\max} = \\frac{T_{hot}}{T_{hot} - T_{cold}} = \\frac{318}{318 - 275} \\approx 7.4$$

| Outside | Real COP | Heat from 1 kWh |
|---|---|---|
| 7 °C | 4.5 | 4.5 kWh |
| 2 °C | 3.6 | 3.6 kWh |
| -7 °C | 2.7 | 2.7 kWh |

So the compressor pays for one unit, and the outside air adds the other two or three."""


class Scripted(BaseHTTPRequestHandler):
    """Thinks, answers in words, and fills in one diagram when it is asked for a form."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *_args) -> None:
        pass

    def do_GET(self) -> None:  # noqa: N802
        body = b'{"data": [{"id": "scripted"}]}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if asked.get("response_format"):
            time.sleep(2.0)
            text, gap = json.dumps(FORM), 0.004
            parts = [("content", text[i:i + 24]) for i in range(0, len(text), 24)]
        else:
            gap = 0.022
            parts = [("reasoning_content", THOUGHT[i:i + 5]) for i in range(0, len(THOUGHT), 5)]
            parts += [("content", ANSWER[i:i + 4]) for i in range(0, len(ANSWER), 4)]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            for key, piece in parts:
                self._event({"index": 0, "delta": {key: piece}, "finish_reason": None})
                time.sleep(gap)
            self._event({"index": 0, "delta": {}, "finish_reason": "stop"})
            self.wfile.write(b"data: [DONE]\n\n")
        except OSError:
            pass
        self.close_connection = True

    def _event(self, choice: dict) -> None:
        self.wfile.write(("data: " + json.dumps({"choices": [choice]}) + "\n\n").encode())
        self.wfile.flush()


def serve() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Scripted)
    print(server.server_port, flush=True)
    threading.Thread(target=lambda: (sys.stdin.read(), server.shutdown()), daemon=True).start()     # ends with its parent
    server.serve_forever()


class Ring:
    """A credential store in memory."""

    def __init__(self) -> None:
        self.kept: dict = {}

    def get_password(self, service, name):
        return self.kept.get((service, name))

    def set_password(self, service, name, value) -> None:
        self.kept[(service, name)] = value

    def delete_password(self, service, name) -> None:
        self.kept.pop((service, name), None)


class NoRegistry:
    """Stands in for QSettings: the real registry is neither read nor written."""

    def __init__(self, *_args) -> None:
        pass

    def value(self, _name, default=None, **_kw):
        return default

    def contains(self, _name) -> bool:
        return False

    def allKeys(self) -> list:  # noqa: N802
        return []

    def setValue(self, *_args) -> None:  # noqa: N802
        pass

    remove = sync = setValue


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("only", nargs="*", choices=["drag", "home", []])
    ap.add_argument("--size", default="1800x1050")
    ap.add_argument("--shots", default="")
    args = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="arnold-window-")
    os.environ.update(ARNOLD_DATA_DIR=tmp + "/data", ARNOLD_RUNTIMES_DIR=tmp + "/no-runtimes", HF_HUB_CACHE=tmp + "/hf",
                      HF_HUB_OFFLINE="1", ARNOLD_AUDIO_OUTPUT="fake")
    os.environ.pop("QT_QPA_PLATFORM", None)
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "scripts"))
    model = subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "--serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    url = "http" + "://127.0.0.1:%d/v1" % int(model.stdout.readline())

    import PySide6.QtCore as core
    from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QPointF, Qt, QTimer
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    NoRegistry.real = core.QSettings          # PySide makes its classes on first use: replaced before that, Qt crashes later
    core.QSettings = NoRegistry
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication([])

    from smooth_check import WATCH

    from arnold.core.credentials import CredentialStore
    from arnold.services import Services
    from arnold.ui import theme
    from arnold.ui.animated import driver
    from arnold.ui.main_window import MainWindow

    theme.apply(app)
    services = Services(credentials=CredentialStore(backend=Ring()))
    services.config.set("reasoning.api_profiles", [{"id": "p", "name": "Scripted", "base_url": url, "model": "scripted", "remember_key": False}])
    services.config.set("reasoning.active_api_profile", "p")
    services.config.set("reasoning.mode", "api")
    win = MainWindow(services)
    win.resize(*map(int, args.size.split("x")))
    win.show()

    def pump(seconds: float, until=None) -> None:
        if until is not None and until():
            return
        loop, end, look = QEventLoop(), QTimer(), QTimer()
        end.setSingleShot(True)
        end.timeout.connect(loop.quit)
        end.start(int(seconds * 1000))
        if until is not None:
            look.timeout.connect(lambda: until() and loop.quit())
            look.start(20)
        loop.exec()

    def shot(name: str) -> None:
        if args.shots:
            Path(args.shots).mkdir(parents=True, exist_ok=True)
            win.grab().save(f"{args.shots}/{name}.png")
            pump(0.4)                                   # a picture of the window takes a third of a second itself

    def told(steps: list) -> str:
        steps = sorted(steps)
        return "%3.0f a second, p95 %.1f, worst %.1f ms" % (len(steps) / sum(steps), 1000 * steps[int(0.95 * len(steps))], 1000 * steps[-1])

    def measure(name: str, seconds: float, act=None) -> None:
        pump(0.4)
        driver().intervals.clear()
        view, got = win.stage.host.view if win.stage.host is not None else None, []
        if view is not None:
            view.page().runJavaScript(WATCH % int(seconds * 1000))
        start, spent, tick = time.monotonic(), time.process_time(), QTimer()
        tick.setTimerType(Qt.TimerType.PreciseTimer)
        if act is not None:
            tick.timeout.connect(lambda: act(time.monotonic() - start))
            tick.start(8)
        pump(seconds)
        tick.stop()
        share = 100 * (time.process_time() - spent) / (time.monotonic() - start)
        if view is not None:
            pump(0.3)
            view.page().runJavaScript("JSON.stringify(window.__fps)", 0, lambda v: got.append(json.loads(v or "null")))
            pump(1, lambda: bool(got))
        qt = told(list(driver().intervals)) if len(driver().intervals) > 9 else "at rest"
        page = "%.0f fps, p95 %.1f, worst %.1f ms" % tuple(got[0]) if got and got[0] else "-"
        print(f"{name:32s} Qt {qt:42s} page {page:36s} {share:4.0f} % of a core", flush=True)

    def drag() -> None:
        win.show_page("overview")
        pump(1.5)
        shot("overview")
        measure("Overview, at rest", 3)
        win.overview.inspect("core")
        pump(1)
        canvas, painted = win.overview.canvas, []
        paint = canvas.paintEvent
        canvas.paintEvent = lambda e: (painted.append(time.monotonic()), paint(e))[1]
        at = QPointF(canvas.width() * 0.06, canvas.height() * 0.9)

        def mouse(kind, p, button=Qt.MouseButton.LeftButton) -> None:
            app.sendEvent(canvas, QMouseEvent(kind, p, canvas.mapToGlobal(p), button, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))

        mouse(QEvent.Type.MouseButtonPress, at)
        measure("Overview dragged, panel open", 4, lambda t: mouse(
            QEvent.Type.MouseMove, at + QPointF(260 * math.sin(2 * t), -160 * math.sin(3 * t)), Qt.MouseButton.NoButton))
        steps = [b - a for a, b in zip(painted[20:], painted[21:]) if b - a < 0.35]
        print(f"{'':32s} the map: {told(steps)}", flush=True)
        shot("overview-dragged")
        mouse(QEvent.Type.MouseButtonRelease, at)

    pump(3)
    print(f"{args.size} at {100 * win.devicePixelRatioF():.0f} %, screen {win.screen().refreshRate():.0f} Hz", flush=True)
    if not args.only or "home" in args.only:
        shot("home")
        measure("Home, at rest", 3)
    if not args.only:
        win.side.set_open(True, animated=True)
        pump(1)
        win.visuals.submit("How does a heat pump work?")
        measure("thinks, the map of it open", 4)
        shot("thinks")
        messages = services.chat.conversation.messages
        pump(12, lambda: bool(messages and messages[-1].get("content")))
        measure("writes", 4)
        pump(25, lambda: not services.chat.busy and win.stage.graphic_visible)
        pump(3)
        shot("answered")
        measure("the diagram moves", 3)
        win.monitor.toggle()
        pump(1)
        measure("hardware panel open", 3)
        shot("hardware")
        win.monitor.toggle()
        win.side.set_open(False, animated=True)
        win.home.set_chat_open(True)
        measure("panels slide", 0.8)
        pump(1)
        shot("chat")
        measure("diagram and chat", 3)
    if not args.only or "drag" in args.only:
        drag()
    model.kill()
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    serve() if "--serve" in sys.argv else sys.exit(main())
