"""How much of the computer Arnold may take: one dial with five positions.

What it is for, measured on 2026-12-27 with ``scripts/smooth_check.py`` (12 GB card, a load tester of random weights
the size of a 27B model): llama.cpp counted 11,056 MB of graphics memory as free while Windows and the browser already
held 2 GB of it. Overfilled like that, Windows moves graphics memory out to ordinary memory and back all the time: the
model wrote nothing in 20 seconds and every window fell to 11 frames a second. With 2 GB really left free the same
model wrote at once and the screen kept its 60. Six threads wrote as fast as twelve (4.3 and 4.0 tokens a second) for
half of the processor (25 % and 46 %).

So a level is above all a *reserve* of graphics memory that is really free, by the driver's own count. The rest are
limits on the model's process: its threads, the cores it may touch, its priority, and when it leaves the memory
after a while without work. The reserve and the threads count from the next time a model loads; priorities and cores
change at once. No level overfills the card: that is never faster.
"""
from __future__ import annotations

import logging
import re
import subprocess
from dataclasses import dataclass
from typing import Callable, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from . import limits
from .background import run_in_background

log = logging.getLogger(__name__)

CORE, CORTEX = "core", "cortex"             # the big model's server, the small one's
UNCOUNTED = 0.9                             # llama.cpp's idea of the free memory of an unused card, until it is asked
SMALLEST = 512                              # MB: never tell llama.cpp to leave less than this by its own count
FULL_MB, SPILL_MB = 400, 250                # less free than this and more spilled than that: the card is overfull


@dataclass(frozen=True)
class Level:
    id: str
    name: str
    note: str
    reserve_mb: int                         # graphics memory that stays free for Windows, other programs and visuals
    threads: float                          # share of the real cores the big model computes with
    cores: float                            # share of the logical cores its process may touch at all
    cpu: str
    gpu: str
    sleep_min: int                          # minutes without work until the model leaves the memory (0: it stays)


LEVELS = (
    Level("background", "Background", "The computer comes first. Arnold works with what is left over, slowly.",
          4096, 1 / 3, 1 / 3, limits.IDLE, limits.IDLE, 5),
    Level("light", "Light", "Plenty of room for games, video and heavy programs beside Arnold.",
          3072, 1 / 3, 1 / 2, limits.BELOW, limits.BELOW, 15),
    Level("balanced", "Balanced", "Smooth screen, steady answers: the right place for most days.",
          2048, 1 / 2, 2 / 3, limits.BELOW, limits.BELOW, 30),
    Level("strong", "Strong", "Faster answers from models that do not fit completely on the graphics card.",
          1536, 2 / 3, 1.0, limits.NORMAL, limits.NORMAL, 60),
    Level("full", "Full power", "Everything for Arnold; other programs may feel it. The card is still not overfilled.",
          1024, 1.0, 1.0, limits.NORMAL, limits.NORMAL, 0),
)
DEFAULT = "balanced"
_INDEX = {x.id: i for i, x in enumerate(LEVELS)}


def level_of(level_id: str) -> Level:
    return LEVELS[_INDEX.get(level_id, _INDEX[DEFAULT])]


def threads_for(level: Level, role: str = CORE, real_cores: int = 0) -> int:
    real = real_cores or limits.physical_cpus()
    if role == CORTEX:                      # the small model speaks first: a few quick threads
        return max(2, min(8, round(real * min(0.5, level.threads))))
    return max(2, round(real * level.threads))


def facts(level: Level) -> list[str]:
    """What a level does, in numbers of this computer."""
    real = limits.physical_cpus()
    return [f"{level.reserve_mb / 1024:.0f} GB of graphics memory stay free" if level.reserve_mb % 1024 == 0
            else f"{level.reserve_mb / 1024:.1f} GB of graphics memory stay free",
            f"computes with {threads_for(level)} of {real} cores",
            f"leaves the memory after {level.sleep_min} min without work" if level.sleep_min else "stays in the memory"]


def believed_free(text: str) -> Optional[int]:
    """The free memory llama-server prints for the first graphics card (``--list-devices``)."""
    m = re.search(r"\((\d+) MiB, (\d+) MiB free\)", text or "")
    return int(m.group(2)) if m else None


def fit_target(reserve_mb: int, really_free: float, believed: float) -> int:
    """What ``--fit-target`` must say so that ``reserve_mb`` stay free by the driver's count."""
    return max(SMALLEST, round(believed - really_free + reserve_mb))


def overfull(free_mb: float, spilled_mb: float) -> bool:
    """The card is thrashing. A healthy model shows about 110 MB as shared memory (its transfer buffers)."""
    return free_mb < FULL_MB and spilled_mb > SPILL_MB


class Governor(QObject):
    changed = Signal()                      # another level, or the running limits moved

    def __init__(self, config, graphics: Optional[Callable] = None, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.config = config
        self._graphics = graphics or _graphics          # () -> monitor.Gpu or None
        self._believed: dict[str, int] = {}             # llama-server -> MB it counts as free on an unused card
        self._running: dict[int, str] = {}              # process id -> role
        self.loaded: dict[str, str] = {}                # role -> the level its model was loaded at
        self._away = False                              # another program is in front ...
        self._covered = False                           # ... and fills the whole screen (a game, a film)
        config.subscribe(self._on_config)

    # -- the dial --------------------------------------------------------------------------------------------
    @property
    def level(self) -> Level:
        return level_of(str(self.config.get("performance.level", DEFAULT)))

    @property
    def index(self) -> int:
        return LEVELS.index(self.level)

    def set_index(self, index: int) -> None:
        self.config.set("performance.level", LEVELS[max(0, min(len(LEVELS) - 1, int(index)))].id)

    @property
    def now(self) -> Level:
        """The level whose live limits count right now: one lower while another program is in front, the lowest while
        that program fills the screen. Full power never steps back."""
        i = self.index
        if not self._away or self.level.id == "full" or not self.config.get("performance.step_back", True):
            return LEVELS[i]
        return LEVELS[0 if self._covered else max(0, i - 1)]

    @property
    def covered(self) -> bool:
        """Another program fills the screen (a game, a film)."""
        return self._covered

    @property
    def busy(self) -> bool:
        """Some model is running."""
        return bool(self._running)

    @property
    def outdated(self) -> bool:
        """A big model is running that was loaded at another level: its reserve and threads are still the old ones."""
        return CORE in self._running.values() and self.loaded.get(CORE, self.level.id) != self.level.id

    def _on_config(self, key: str) -> None:
        if key.startswith("performance."):
            self._apply_all()
            self.changed.emit()

    def set_away(self, away: bool, covered: bool = False) -> None:
        """Another program came to the front, perhaps full screen (or Arnold did): step back, or return."""
        before = self.now
        self._away, self._covered = away, away and covered
        if self.now is not before:
            self._apply_all()
            self.changed.emit()

    # -- loading a model -------------------------------------------------------------------------------------
    def learn(self, exe) -> None:
        """Ask llama-server once, in the background, how much memory it takes for free on this card."""
        exe = str(exe or "")
        if exe and exe not in self._believed:
            run_in_background(lambda: _ask(exe), lambda mb: self._believed.update({exe: mb} if mb else {}),
                              lambda err: log.info("llama-server did not list its devices: %s", err))

    def server_args(self, role: str, exe="", gpu_layers: int = -1, threads: int = 0, cpu_only: bool = False) -> list[str]:
        """The extra llama-server arguments of this level. A number of threads chosen in Settings is kept."""
        level = self.level
        self.loaded[role] = level.id
        args = ["--threads", str(threads if threads > 0 else threads_for(level, role))]
        if level.id != "full":
            args += ["--poll", "0"]                     # wait for work asleep instead of spinning
        if role != CORE:
            return args
        if not cpu_only and gpu_layers < 0:
            gpu = self._graphics()
            if gpu is not None:
                believed = self._believed.get(str(exe)) or gpu.total_mb * UNCOUNTED
                args += ["--fit-target", str(fit_target(level.reserve_mb, gpu.free_mb, believed))]
        if level.sleep_min and self.config.get("performance.sleep", True):
            args += ["--sleep-idle-seconds", str(level.sleep_min * 60)]
        return args

    def graphics(self):
        """A look at the graphics card now (``monitor.Gpu``), or None."""
        return self._graphics()

    def when_settled(self, then: Callable[[], None], tries: int = 25) -> None:
        """Call ``then`` once the graphics memory of a model that was just stopped is really given back: what is free
        now decides how much of the next model goes on the card."""
        gpu = self._graphics()
        if gpu is None:
            then()
            return
        state = {"last": gpu.free_mb, "same": 0, "left": tries}

        def look() -> None:
            gpu = self._graphics()
            free = gpu.free_mb if gpu else state["last"]
            state["same"] = state["same"] + 1 if abs(free - state["last"]) < 48 else 0
            state["last"], state["left"] = free, state["left"] - 1
            if state["same"] >= 2 or state["left"] <= 0:
                then()
            else:
                QTimer.singleShot(60, self, look)

        QTimer.singleShot(60, self, look)

    # -- running models --------------------------------------------------------------------------------------
    def adopt(self, pid: int, role: str) -> None:
        """Keep this process inside the limits, now and whenever the dial moves."""
        if pid:
            self._running[pid] = role
            self._apply(pid, role)

    def release(self, pid: int) -> None:
        self._running.pop(pid, None)

    def _apply_all(self) -> None:
        for pid, role in list(self._running.items()):
            self._apply(pid, role)

    def _apply(self, pid: int, role: str) -> None:
        level = self.now
        small = role == CORTEX
        # the small model answers in a second or two: it only steps aside on the lowest level
        limits.set_cpu_priority(pid, (limits.BELOW if level.id == "background" else limits.NORMAL) if small else level.cpu)
        limits.set_cores(pid, max(2, round(limits.logical_cpus() * (max(0.5, level.cores) if small else level.cores))))
        limits.set_gpu_priority(pid, level.gpu)


def _graphics():
    from . import monitor

    return monitor.graphics()


def _ask(exe: str) -> Optional[int]:
    out = subprocess.run([exe, "--list-devices"], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return believed_free(out.stdout + out.stderr)
