"""A stand-in for ``arnold.ui.visual_host.VisualHost`` (same signals and methods, no browser).

``present`` renders asynchronously on the next event-loop turn (like the real page), unless
``auto_render`` is off or ``fail_next`` is set. Test helpers emulate what the page reports:
``user_selects``, ``user_changes``, ``user_closes``, ``user_turns_page``, ``user_asks_history``.
Everything the host would forward to the page is recorded (``presented``, ``focused``, ``panels``,
``history``, ``opacity``...).
"""
from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal

from arnold.ui.visual_host import VisualHost


class FakeVisualHost(QObject):
    ready = Signal()
    rendered = Signal(int)
    failed = Signal(int, str)
    selected = Signal(int, str)
    changed = Signal(int, dict)
    panel_turned = Signal(int, int)
    history_requested = Signal(int)
    close_requested = Signal()
    snapshot_ready = Signal(int, dict)
    crashed = Signal(str)

    instances: list = []

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.view = object()
        self.auto_render = True
        self.fail_next = ""
        self.presented: list = []           # (revision, spec)
        self.stories: list = []             # revisions presented as storyboards
        self.focused: list = []
        self.beats: list = []               # (view, what its simulation was set to), as the words reached them
        self.at = 0
        self.panels: list = []              # story panels shown, in order ("grid" when switched back)
        self.history: list = []             # (index, count) told to the page
        self.opacity = 0.0
        self.opacity_log: list = []
        self.suspended = False
        self.disposed = 0
        self.resets = 0
        self.reduced = False
        self.snapshot = {}                  # what the "page" reports when asked
        self.snapshot_delay_ms = 0
        self.snapshot_requests = 0
        self._revision = 0
        self.shown_revision = 0
        self._specs: dict = {}
        self._snap = 0
        FakeVisualHost.instances.append(self)

    # -- interface of VisualHost ----------------------------------------------------------------
    @property
    def active(self) -> bool:
        return True

    @property
    def current_revision(self) -> int:
        return self._revision

    def spec(self, revision: int):
        return self._specs.get(revision)

    def present(self, spec: dict, story: bool = False) -> int:
        self._revision += 1
        rev = self._revision
        self._specs[rev] = spec
        self.presented.append((rev, spec))
        if story and spec.get("kind") == "board":
            self.stories.append(rev)
        self.suspended = False
        fail, self.fail_next = self.fail_next, ""
        if fail:
            QTimer.singleShot(0, lambda: self.failed.emit(rev, fail) if rev == self._revision else None)
        elif self.auto_render:
            QTimer.singleShot(0, lambda: self.render(rev))
        return rev

    def render(self, rev: int) -> None:
        if rev == self._revision:
            self.shown_revision, self.at = rev, 0
            self.rendered.emit(rev)

    def set_geometry(self, rect) -> None:
        self.geometry = rect

    def set_opacity(self, value: float) -> None:
        self.opacity = value
        self.opacity_log.append(value)

    def set_reduced_motion(self, on: bool) -> None:
        self.reduced = on

    def focus_item(self, item_id: str) -> bool:
        spec = self._specs.get(self.shown_revision)
        if spec is None or not VisualHost._valid_id(spec, item_id):
            return False
        self.focused.append(item_id)
        return True

    def reset_view(self) -> None:
        self.resets += 1

    def _board_size(self) -> int:
        spec = self._specs.get(self.shown_revision) or {}
        return len(spec.get("panels") or []) if spec.get("kind") == "board" else 0

    def show_panel(self, index: int) -> bool:
        if not 0 <= index < self._board_size():
            return False
        self.panels.append(index)
        return True

    def play_beat(self, index: int, change=None) -> bool:
        if not self.shown_revision or not 0 <= index < max(1, self._board_size()):
            return False
        if self._board_size() and index != self.at:
            self.panels.append(index)
        self.at = index
        self.beats.append((index, dict(change or {})))
        return True

    def show_grid(self) -> bool:
        if not self._board_size():
            return False
        self.panels.append("grid")
        return True

    def set_history(self, index: int, count: int) -> None:
        self.history.append((index, count))

    def request_snapshot(self, timeout_ms: int = 400) -> int:
        if self.shown_revision == 0:
            return 0
        self._snap += 1
        req, rev = self._snap, self.shown_revision
        self.snapshot_requests += 1
        if self.snapshot_delay_ms <= timeout_ms:
            def reply():
                if rev != self.shown_revision:
                    return                       # owner changed meanwhile: the real host drops it too
                spec = self._specs[rev]
                out = {"revision": rev, "kind": spec["kind"], "selected": self.snapshot.get("selected")}
                if spec["kind"] == "orbit":
                    out.update(speed=self.snapshot.get("speed", spec["speed"]),
                               gravity=self.snapshot.get("gravity", spec["gravity"]), playing=True)
                self.snapshot_ready.emit(req, out)
            QTimer.singleShot(self.snapshot_delay_ms, reply)
        return req

    def suspend(self) -> None:
        self.suspended = True
        self.set_opacity(0.0)

    def resume(self) -> None:
        self.suspended = False

    def dispose_current(self) -> None:
        self.disposed += 1
        self.shown_revision = 0
        self._specs.clear()

    def shutdown(self) -> None:
        pass

    # -- what the page would report ------------------------------------------------------------
    def user_selects(self, item_id: str) -> None:
        spec = self._specs.get(self.shown_revision)
        if spec is not None and VisualHost._valid_id(spec, item_id):
            self.snapshot["selected"] = item_id
            self.selected.emit(self.shown_revision, item_id)

    def user_changes(self, speed: float, gravity: float) -> None:
        self.snapshot.update(speed=speed, gravity=gravity)
        self.changed.emit(self.shown_revision, {"speed": speed, "gravity": gravity})

    def user_resets(self) -> None:
        """The page's Reset button: selection cleared, sliders back to the spec (no event is sent)."""
        self.snapshot = {}

    def user_closes(self) -> None:
        self.close_requested.emit()

    def user_turns_page(self, index: int) -> None:
        if 0 <= index < self._board_size():
            self.panel_turned.emit(self.shown_revision, index)

    def user_asks_history(self, step: int) -> None:
        self.history_requested.emit(step)
