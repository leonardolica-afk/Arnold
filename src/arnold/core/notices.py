"""Notifications: short, truthful events the user may want to look at later.

A notice is one line (+ optional detail) from a subsystem: a model became ready or failed, a
download finished or failed, the internet went down or came back, the voice reported an error,
a browser task failed, a new model recommendation is available. Notices live for the session
only (they describe *this* run); nothing is sent anywhere.

A notice may carry a *target*: where the user fixes it, e.g.
``{"page": "settings", "section": "Voice & appearance", "setting": "voice", "action": "Fix in Settings"}``.
The bell and the toast then show the action, and clicking it opens that page with the setting
highlighted (``MainWindow.open_target``).

Connectivity comes from the operating system (``QNetworkInformation``: on Windows the Network
List Manager), so Arnold itself never probes a remote host to find out whether it is online.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

from PySide6.QtCore import QObject, Signal

INFO, SUCCESS, WARNING, ERROR = "info", "success", "warning", "error"
LEVELS = (INFO, SUCCESS, WARNING, ERROR)
MAX_NOTICES = 200
REPEAT_WINDOW_S = 30.0          # the same notice again within this window only bumps a counter


@dataclass
class Notice:
    level: str
    source: str
    title: str
    detail: str = ""
    ts: float = field(default_factory=time.time)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    read: bool = False
    count: int = 1
    target: Optional[dict] = None      # {"page", "section"?, "setting"?, "action"?}: where to fix it


# Where each kind of problem is fixed (see ``target``).
TARGETS = {
    "voice": {"page": "settings", "section": "Voice & appearance", "setting": "voice",
              "action": "Fix in Settings"},
    "reasoning": {"page": "settings", "section": "Reasoning", "setting": "reasoning", "action": "Configure"},
    "decision": {"page": "settings", "section": "Decision model", "setting": "decision", "action": "Configure"},
    "model": {"page": "models", "action": "Open Models"},
    "download": {"page": "models", "section": "Downloads", "action": "Open Downloads"},
    "browser": {"page": "browser", "action": "Open Browser"},
    "memory": {"page": "memory", "action": "Open Memory"},
    "knowledge": {"page": "knowledge", "section": "review", "action": "Look at it"},
    "voice_models": {"page": "models", "find": "voice", "action": "Find voice models"},
    "decision_models": {"page": "models", "find": "decision", "action": "Find System 1 models"},
}

# What a "find" target searches in Models → Discover: (query, model types picked in the filters).
FINDS = {"voice": ("", {"voice"}), "decision": ("", {"decision"}), "image": ("stable diffusion", {"image"}),
         "cortex": ("1.5B instruct", {"conversational"}), "search": ("embedding", set())}


class NoticeCenter(QObject):
    added = Signal(str)          # notice id
    changed = Signal()           # read state, clear, repeat counter

    def __init__(self, parent: Optional[QObject] = None, clock=time.time) -> None:
        super().__init__(parent)
        self._items: list[Notice] = []
        self._clock = clock
        self.online: Optional[bool] = None

    # -- writing ------------------------------------------------------------------------------------
    def post(self, level: str, source: str, title: str, detail: str = "",
             target: Optional[dict] = None) -> Notice:
        level = level if level in LEVELS else INFO
        title = " ".join(str(title).split())[:160]
        detail = str(detail).strip()[:600]
        now = self._clock()
        last = self._items[-1] if self._items else None
        if (last is not None and (last.level, last.source, last.title, last.detail) == (level, source, title, detail)
                and now - last.ts < REPEAT_WINDOW_S):
            last.count += 1
            last.ts = now
            last.read = False
            last.target = target or last.target
            self.changed.emit()
            return last
        notice = Notice(level, source, title, detail, ts=now, target=dict(target) if target else None)
        self._items.append(notice)
        del self._items[:-MAX_NOTICES]
        self.added.emit(notice.id)
        return notice

    # -- reading ------------------------------------------------------------------------------------
    def items(self) -> list[Notice]:
        """Newest first."""
        return list(reversed(self._items))

    @property
    def unread(self) -> int:
        return sum(1 for n in self._items if not n.read)

    @property
    def worst_unread(self) -> str:
        levels = {n.level for n in self._items if not n.read}
        for level in (ERROR, WARNING, SUCCESS, INFO):
            if level in levels:
                return level
        return ""

    def mark_all_read(self) -> None:
        if any(not n.read for n in self._items):
            for n in self._items:
                n.read = True
            self.changed.emit()

    def clear(self) -> None:
        if self._items:
            self._items.clear()
            self.changed.emit()

    # -- connectivity -------------------------------------------------------------------------------
    def set_online(self, online: Optional[bool]) -> None:
        """Called with the OS reachability; the first value is the baseline (no notice for it)."""
        if online is None or online == self.online:
            return
        first = self.online is None
        self.online = online
        if first:
            if not online:
                self.post(WARNING, "network", "No internet connection",
                          "Local models keep working; downloads, API models and web search wait for the connection.")
            return
        if online:
            self.post(SUCCESS, "network", "Internet connection is back")
        else:
            self.post(WARNING, "network", "Internet connection lost",
                      "Local models keep working; downloads, API models and web search wait for the connection.")


def watch_network(center: NoticeCenter) -> bool:
    """Follow the OS reachability through ``QNetworkInformation``. False when no backend exists
    (then connectivity is simply not reported: Arnold does not ping anything instead)."""
    try:
        from PySide6.QtNetwork import QNetworkInformation
    except ImportError:
        return False
    try:
        if QNetworkInformation.instance() is None and not QNetworkInformation.loadDefaultBackend():
            return False
        info = QNetworkInformation.instance()
    except Exception:  # noqa: BLE001 - a missing plugin must not stop the application
        return False
    if info is None:
        return False
    R = QNetworkInformation.Reachability

    def apply(reach) -> None:
        if reach == R.Online:
            center.set_online(True)
        elif reach in (R.Disconnected, R.Local, R.Site):
            center.set_online(False)     # Local/Site: a network, but no route to the internet

    info.reachabilityChanged.connect(apply)
    apply(info.reachability())
    return True
