"""Screenshots and motion contact sheets of the real UI (offscreen, fixtures only, no model).

    .venv\\Scripts\\python.exe scripts\\ui_snapshots.py <output-folder> [--size 1600x900]

Writes, for comparison with ``UI Kit/Arnold_States.png`` and the motion film:
    <size>_1_hollow.png ... <size>_8_memory.png   the reference states (launch, ready, thinking,
                                                  glance, chat, diagram, settings, memory)
    sheet_eye_timeline.png                         launch -> turn -> glance -> voice -> idle, exact times
    sheet_graphic_handoff.png                      eye -> diagram -> reversal mid-close
    sheet_chat_open.png                            one width drives stage, eye and chat
A temporary data folder and an empty runtimes folder are used: nothing of yours is read or
written, no model is loaded and no sound is played. Frames of the sheets are rendered at exact
timestamps by driving the shared motion clock (every animated value is a function of time).
"""
from __future__ import annotations

import argparse
import math
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("out", type=Path)
ap.add_argument("--size", default="1600x900")
ARGS = ap.parse_args()
OUT = ARGS.out
OUT.mkdir(parents=True, exist_ok=True)
TMP = Path(tempfile.mkdtemp(prefix="arnold-ui-snapshots-"))
os.environ.update(ARNOLD_DATA_DIR=str(TMP / "data"), ARNOLD_RUNTIMES_DIR=str(TMP / "no-runtimes"),
                  HF_HUB_CACHE=str(TMP / "hf"), HF_HUB_OFFLINE="1", ARNOLD_AUDIO_OUTPUT="fake")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QRect, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from arnold.core.credentials import CredentialStore  # noqa: E402
from arnold.services import Services  # noqa: E402
from arnold.ui import motion, theme  # noqa: E402
from arnold.ui.graphic import project_map  # noqa: E402
from arnold.ui.main_window import MainWindow  # noqa: E402


class MemoryKeyring:
    """Session-only stand-in for the credential store (the real one is never touched)."""

    def __init__(self) -> None:
        self.data: dict = {}

    def get_password(self, service, name):
        return self.data.get((service, name))

    def set_password(self, service, name, value) -> None:
        self.data[(service, name)] = value

    def delete_password(self, service, name) -> None:
        self.data.pop((service, name), None)


NOW = {"t": 1000.0}
motion.clock = lambda: NOW["t"]


def at(t: float) -> None:
    NOW["t"] = 1000.0 + t


def settle(frames: int = 3) -> None:
    for _ in range(frames):
        app.processEvents()


theme.apply(app)
services = Services(credentials=CredentialStore(backend=MemoryKeyring()))
services.start(scan_cache=False)
width, height = (int(v) for v in ARGS.size.lower().split("x"))
tag = f"{width}x{height}"
win = MainWindow(services)
win.resize(width, height)
win.show()
settle(20)
stage, eye = win.stage, win.stage.eye


def save(name: str) -> None:
    settle()
    win.grab().save(str(OUT / f"{tag}_{name}.png"))


# -- the reference states ---------------------------------------------------------------------------
at(0.0)
save("1_hollow")
eye.on_usable(motion.clock())
at(1.2)
save("2_ready")
eye.on_turn(motion.clock(), "snapshot-turn")
at(1.6)
save("3_thinking_focus")
at(2.6)
save("4_thinking_glance")
eye.on_generation_done(motion.clock())
at(4.0)
conv = services.chat.conversation
conv.add("user", "Can you give me a map of what this project does?")
conv.add("assistant", "Sure. Four parts: a **local brain**, a *voice*, a browser and memory. The map is on the "
         "left.\n\n- Local models run on this computer\n- Speech never leaves it\n\n```diagram\n"
         '{"title": "x", "root": "Arnold", "branches": ["a"]}\n```', backend="Local · demo")
services.chat.conversation_changed.emit()
win.show_page("chat", animated=False)
win.home.spring.jump(win.home.target_width(), motion.clock())
win.home._apply()
save("5_chat")
stage.show_diagram(project_map(), "demo")
at(5.0)
save("6_diagram")
stage.close_graphic()
at(6.0)
win.close_chat()
win.home.spring.jump(0.0, motion.clock())
win.home._apply()
win.show_page("settings", animated=False)
save("7_settings")
win.show_page("memory", animated=False)
save("8_memory")
win.show_page("home", animated=False)
settle()


# -- motion contact sheets -------------------------------------------------------------------------------
def sheet(name: str, frames: list, cols: int, scale: float = 1.0, crop=None) -> None:
    imgs = []
    for label, img in frames:
        if crop is not None:
            img = img.copy(crop)
        if scale != 1.0:
            img = img.scaled(int(img.width() * scale), int(img.height() * scale),
                             Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        imgs.append((label, img))
    w, h = imgs[0][1].width(), imgs[0][1].height()
    rows = math.ceil(len(imgs) / cols)
    out = QImage(cols * (w + 8) + 8, rows * (h + 30) + 8, QImage.Format.Format_RGB32)
    out.fill(QColor("#000000"))
    p = QPainter(out)
    p.setFont(QFont("Segoe UI", 10))
    for i, (label, img) in enumerate(imgs):
        x, y = 8 + (i % cols) * (w + 8), 8 + (i // cols) * (h + 30)
        p.drawImage(x, y + 22, img)
        p.setPen(QColor("#AFB9C3"))
        p.drawText(QRectF(x, y, w, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
    p.end()
    out.save(str(OUT / name))


def grab_stage() -> QImage:
    return stage.grab().toImage()


fresh = type(eye)(seed=7)
stage.eye = eye = fresh
eye.level_at = lambda _t: None
cx, cy = stage.width() // 2, stage.height() // 2
crop = QRect(cx - 150, cy - 150, 300, 300)
frames = []
base = 100.0
at(base - 0.2)
frames.append(("hollow (starting)", grab_stage()))
at(base)
eye.on_usable(motion.clock())
for dt, label in [(0.0, "ready +0 ms"), (0.19, "+190 reveal"), (0.38, "+380 point on"), (0.6, "+600 acknowledge"),
                  (1.2, "+1200 idle 0.22")]:
    at(base + dt)
    frames.append((label, grab_stage()))
turn = base + 2.0
at(turn)
eye.on_turn(motion.clock(), "turn-sheet")
for dt, label in [(0.0, "turn +0"), (0.14, "+140 warming"), (0.28, "+280 red, focus 0.74"), (0.38, "+380 hold"),
                  (0.55, "+550 glance may start"), (0.83, "+830 rest 0.93"), (1.2, "+1200 glance hold"),
                  (2.2, "+2200 returning"), (3.0, "+3000 centred, red")]:
    at(turn + dt)
    frames.append((label, grab_stage()))
speak = turn + 3.2
eye.level_at = lambda t: 10 ** ((-30 + 14 * abs(math.sin(2 * math.pi * 2.5 * t))) / 20)   # synthetic syllables
at(speak)
eye.on_speech_start(motion.clock())
for dt, label in [(0.0, "voice starts"), (0.1, "+100 white"), (0.25, "+250 louder"), (0.35, "+350 softer"),
                  (0.6, "+600")]:
    at(speak + dt)
    frames.append((label, grab_stage()))
eye.level_at = lambda _t: None
eye.on_generation_done(motion.clock())
at(speak + 1.0)
eye.on_speech_end(motion.clock())
at(speak + 1.8)
frames.append(("audio done: idle floor", grab_stage()))
sheet("sheet_eye_timeline.png", frames, 7, 1.0, crop)

t0 = speak + 4.0
at(t0)
stage.show_diagram(project_map(), "demo")
frames = []
for dt in (0.0, 0.08, 0.16, 0.24, 0.32, 0.40):
    at(t0 + dt)
    frames.append((f"show +{int(dt * 1000)} ms  p={stage.p.value(motion.clock()):.2f}", grab_stage()))
at(t0 + 0.6)
stage.close_graphic()
at(t0 + 0.7)
frames.append(("close +100 ms", grab_stage()))
at(t0 + 0.75)
stage.show_diagram(project_map(), "demo")          # a change of mind mid-close continues from the live value
for dt in (0.0, 0.1, 0.3):
    at(t0 + 0.75 + dt)
    frames.append((f"reversed +{int(dt * 1000)} ms  p={stage.p.value(motion.clock()):.2f}", grab_stage()))
sheet("sheet_graphic_handoff.png", frames, 5, 0.32)

t1 = t0 + 2.0
at(t1)
stage.close_graphic()
at(t1 + 1.0)
host = win.home
frames = [("closed", win.grab().toImage())]
host.set_chat_open(True)
for dt in (0.04, 0.08, 0.16, 0.24, 0.32, 0.5):
    at(t1 + 1.0 + dt)
    host.spring.advance(motion.clock())
    host._apply()
    frames.append((f"open +{int(dt * 1000)} ms  w={host.spring.x:.0f}", win.grab().toImage()))
host.set_chat_open(False)
at(t1 + 1.6)
host.spring.advance(motion.clock())
host._apply()
frames.append((f"closing +100 ms  w={host.spring.x:.0f}", win.grab().toImage()))
sheet("sheet_chat_open.png", frames, 4, 0.28)
win.close()
print(f"wrote {len(list(OUT.glob('*.png')))} images to {OUT}")
