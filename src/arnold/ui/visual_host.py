"""VisualHost: the isolated web surface that draws visual answers (every kind in ``visual.spec``).

The page is ``arnold/visual/assets/stage.html`` (built from ``arnold/visual/web`` and pinned,
digest-checked libraries by ``scripts/build_visual_stage.py``): ECharts (SVG), Cytoscape.js,
Three.js, d3 + topojson with Natural Earth country shapes, bundled offline under a strict
Content-Security-Policy (hashed scripts only, no eval, no network). Arnold's stage paints the atmosphere, the eye and the
single light underneath; the page background is transparent.

Isolation (a browser process is not a security sandbox by itself; these are the boundaries):
* an off-the-record profile of its own (no disk cache, cookies or storage), separate from the
  browser-task profile and from anything the user browses; Chromium's normal sandbox stays on;
* a request interceptor that allows exactly one URL, the stage file; everything else
  (network, other files, ``qrc:``) is blocked; no navigation after the first load, no new
  windows, no downloads, every permission request denied, audio muted, no context menu;
* the page only ever receives a validated visual specification (``arnold.visual.spec``):
  data, never code, options, URLs or file paths; it never sees chat history, credentials,
  models, the browser runtime or the main window;
* one narrow channel object (``_Bridge``); everything the page reports back (selection,
  slider values, snapshots) is type- and size-checked here and checked against the current
  revision before anyone else sees it.

Life cycle: the view is created on first use, kept sized and composited (fully transparent and
click-through) while it prepares a frame, and reports ``rendered(revision)`` only for the
current revision. Hidden, it is frozen (no work); a crashed renderer is replaced on the next
request, and the previous text answer is never affected.
"""
from __future__ import annotations

import json
import logging
import math
import re
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QFile, QIODevice, QObject, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget

from ..visual.spec import item_ids

log = logging.getLogger(__name__)

STAGE_PATH = Path(__file__).resolve().parents[1] / "visual" / "assets" / "stage.html"
MAX_MESSAGE = 4096                     # bytes accepted from the page per call
ORBIT_IDS = ("planet", "satellite", "path")

# Runs in the page (main world) after the document is parsed. It only relays: present/focus/
# story/grid/history/reset/snapshot/opacity/reduced motion from the host, and select/close/change/
# page/history events back (every value type-checked here and again in ``_on_event``).
BRIDGE_JS = r"""
(function () {
  if (window.__arnoldBridge) return;
  window.__arnoldBridge = true;
  var shown = 0;
  new QWebChannel(qt.webChannelTransport, function (channel) {
    var host = channel.objects.arnoldHost;
    window.addEventListener("arnold-viz", function (e) {
      var d = e.detail || {};
      if (["select", "close", "change", "page", "history"].indexOf(d.type) < 0) return;
      host.event(JSON.stringify({rev: shown, type: d.type,
        id: typeof d.id === "string" ? d.id : null,
        speed: typeof d.speed === "number" ? d.speed : null,
        gravity: typeof d.gravity === "number" ? d.gravity : null,
        index: typeof d.index === "number" ? d.index : null,
        dir: typeof d.dir === "number" ? d.dir : null}));
    });
    host.imagesRequested.connect(function (text) {
      try { window.ArnoldViz.setImages(JSON.parse(text)); } catch (e) { window.ArnoldViz.setImages({}); }
    });
    host.presentRequested.connect(function (rev, text, story) {
      var spec;
      try { spec = JSON.parse(text); } catch (err) { host.failed(rev, "bad json"); return; }
      window.ArnoldViz.present(spec, {story: !!story}).then(function () { shown = rev; host.rendered(rev); },
        function (err) { host.failed(rev, String((err && err.message) || err).slice(0, 160)); });
    });
    host.focusRequested.connect(function (id) { try { window.ArnoldViz.focus(id); } catch (e) {} });
    host.storyRequested.connect(function (i) { try { window.ArnoldViz.story(i); } catch (e) {} });
    host.gridRequested.connect(function () { try { window.ArnoldViz.grid(); } catch (e) {} });
    host.beatRequested.connect(function (i, text) { try { window.ArnoldViz.beat(i, JSON.parse(text)); } catch (e) {} });
    host.historyRequested.connect(function (i, n) { try { window.ArnoldViz.history(i, n); } catch (e) {} });
    host.resetRequested.connect(function () { try { window.ArnoldViz.reset(); } catch (e) {} });
    host.snapshotRequested.connect(function (req) {
      var snap = {};
      try { snap = window.ArnoldViz.snapshot() || {}; } catch (e) {}
      host.snapshot(req, JSON.stringify({rev: shown, snap: snap}));
    });
    host.opacityRequested.connect(function (v) { document.documentElement.style.opacity = String(v); });
    host.reducedMotionRequested.connect(function (on) { window.ArnoldViz.setReducedMotion(!!on); });
    host.disposeRequested.connect(function () { shown = 0; window.ArnoldViz.dispose(); });
    host.ready();
  });
})();
"""


def available() -> bool:
    """True when Qt WebEngine and the built stage page are present."""
    if not STAGE_PATH.is_file():
        return False
    try:
        import PySide6.QtWebChannel  # noqa: F401
        import PySide6.QtWebEngineWidgets  # noqa: F401
    except ImportError:
        return False
    return True


def _qwebchannel_js() -> str:
    f = QFile(":/qtwebchannel/qwebchannel.js")
    if not f.open(QIODevice.OpenModeFlag.ReadOnly):
        raise RuntimeError("qwebchannel.js is not available in this Qt build")
    try:
        return bytes(f.readAll()).decode("utf-8")
    finally:
        f.close()


def _finite(value, lo: float, hi: float) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value) if lo <= value <= hi else None


def _settings(raw, figures: bool = False) -> dict:
    """The control values (or the live figures) a simulation reports: short names, finite numbers, switches and option
    ids only. The planner checks them again against the visual's own controls before it uses any."""
    out: dict = {}
    for key, value in list(raw.items())[:24] if isinstance(raw, dict) else []:
        if not isinstance(key, str) or not re.fullmatch(r"[^<>\x00-\x1f]{1,40}" if figures else r"[A-Za-z][A-Za-z0-9_]{0,23}", key):
            continue
        number = _finite(value, -1e15, 1e15)
        if number is not None:
            out[key] = number
        elif isinstance(value, bool) and not figures:
            out[key] = value
        elif isinstance(value, str) and not figures and re.fullmatch(r"[A-Za-z0-9_]{1,24}", value):
            out[key] = value
    return out


class _Bridge(QObject):
    """The only object the page can reach. Signals go to the page; slots come from it."""
    presentRequested = Signal(int, str, bool)      # revision, spec JSON, a board starts as a storyboard
    imagesRequested = Signal(str)                 # {digest: data URI} for the image visual that follows
    focusRequested = Signal(str)
    storyRequested = Signal(int)                  # show board panel i alone (following the voice)
    gridRequested = Signal()
    beatRequested = Signal(int, str)              # the voice reached the next part: panel i, its simulation's new settings
    historyRequested = Signal(int, int)           # this visual's place among the conversation's visuals
    resetRequested = Signal()
    snapshotRequested = Signal(int)
    opacityRequested = Signal(float)
    reducedMotionRequested = Signal(bool)
    disposeRequested = Signal()

    def __init__(self, host: "VisualHost") -> None:
        super().__init__()
        self._host = host

    @Slot()
    def ready(self) -> None:
        self._host._on_ready()

    @Slot(int)
    def rendered(self, revision: int) -> None:
        self._host._on_rendered(int(revision))

    @Slot(int, str)
    def failed(self, revision: int, message: str) -> None:
        self._host._on_failed(int(revision), str(message)[:160])

    @Slot(str)
    def event(self, text: str) -> None:
        if isinstance(text, str) and len(text) <= MAX_MESSAGE:
            self._host._on_event(text)

    @Slot(int, str)
    def snapshot(self, request: int, text: str) -> None:
        if isinstance(text, str) and len(text) <= MAX_MESSAGE:
            self._host._on_snapshot(int(request), text)


class VisualHost(QObject):
    """Owns one web view inside ``parent`` (the stage). All state is checked by revision."""
    ready = Signal()
    rendered = Signal(int)                 # revision now on screen
    failed = Signal(int, str)              # revision, reason (the previous view is kept)
    selected = Signal(int, str)            # revision, item id (verified against the spec)
    changed = Signal(int, dict)            # revision, {"speed", "gravity"} (orbit sliders)
    panel_turned = Signal(int, int)        # revision, board panel: the user turned the page (or switched mode)
    history_requested = Signal(int)        # -1 / +1: the previous or next visual of the conversation
    close_requested = Signal()
    snapshot_ready = Signal(int, dict)     # request id, {"revision", "selected", ...}
    crashed = Signal(str)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._parent = parent
        self.view = None
        self.page = None
        self.profile = None
        self._bridge: Optional[_Bridge] = None
        self._channel = None
        self._interceptor = None
        self._loaded = False
        self._ready = False
        self._pending: Optional[tuple[int, str, bool]] = None
        self._history = (0, 0)
        self._revision = 0                 # last requested
        self.shown_revision = 0            # last rendered
        self._specs: dict[int, dict] = {}  # revision -> spec (current and the one on screen)
        self._snap_seq = 0
        self._snap_waiting: dict[int, QTimer] = {}
        self._opacity = 0.0
        self._reduced = False
        self.blocked_requests = 0
        self.stage_url = QUrl.fromLocalFile(str(STAGE_PATH))

    # -- creation ---------------------------------------------------------------------------
    def _ensure(self) -> bool:
        if self.view is not None:
            return True
        if not available():
            return False
        from PySide6.QtWebChannel import QWebChannel
        from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineScript,
                                             QWebEngineSettings, QWebEngineUrlRequestInterceptor)
        from PySide6.QtWebEngineWidgets import QWebEngineView

        allowed = self.stage_url.toString()
        host = self

        class Interceptor(QWebEngineUrlRequestInterceptor):
            def interceptRequest(self, info) -> None:  # noqa: N802 - Qt override (IO thread)
                if info.requestUrl().toString() != allowed:
                    host.blocked_requests += 1
                    info.block(True)

        class Page(QWebEnginePage):
            def __init__(self, profile, parent) -> None:
                super().__init__(profile, parent)
                self.navigated = False

            def acceptNavigationRequest(self, url, nav_type, is_main_frame) -> bool:  # noqa: N802
                ok = is_main_frame and not self.navigated and url.toString() == allowed
                if ok:
                    self.navigated = True
                return ok

            def createWindow(self, _type):  # noqa: N802
                return None

            def javaScriptConsoleMessage(self, level, message, line, source) -> None:  # noqa: N802
                log.debug("visual page: %s", str(message)[:300])

        if self.profile is None:                            # kept across a renderer crash
            self.profile = QWebEngineProfile(self)          # no storage name: off the record
            self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
            self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
            self.profile.setSpellCheckEnabled(False)
            self._interceptor = Interceptor(self)
            self.profile.setUrlRequestInterceptor(self._interceptor)
            self.profile.downloadRequested.connect(lambda item: item.cancel())
        s = self.profile.settings()
        A = QWebEngineSettings.WebAttribute
        for attr, on in ((A.JavascriptEnabled, True), (A.WebGLEnabled, True), (A.Accelerated2dCanvasEnabled, True),
                         (A.LocalContentCanAccessRemoteUrls, False), (A.LocalContentCanAccessFileUrls, False),
                         (A.JavascriptCanOpenWindows, False), (A.JavascriptCanAccessClipboard, False),
                         (A.JavascriptCanPaste, False), (A.PluginsEnabled, False), (A.PdfViewerEnabled, False),
                         (A.AllowRunningInsecureContent, False), (A.AllowGeolocationOnInsecureOrigins, False),
                         (A.ScreenCaptureEnabled, False), (A.DnsPrefetchEnabled, False), (A.ErrorPageEnabled, False),
                         (A.NavigateOnDropEnabled, False), (A.FocusOnNavigationEnabled, False),
                         (A.PlaybackRequiresUserGesture, True), (A.LocalStorageEnabled, False),
                         (A.AutoLoadIconsForPage, False), (A.ScrollAnimatorEnabled, False)):
            s.setAttribute(attr, on)

        self.view = QWebEngineView(self._parent)
        self.view.setObjectName("visualView")
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.view.setAccessibleName("Visual answer")
        self.page = Page(self.profile, self.view)
        self.page.setBackgroundColor(QColor(0, 0, 0, 0))
        self.page.setAudioMuted(True)
        self.page.permissionRequested.connect(lambda permission: permission.deny())
        self.page.renderProcessTerminated.connect(self._on_terminated)
        self.page.loadFinished.connect(self._on_loaded)
        self._bridge = _Bridge(self)
        self._channel = QWebChannel(self.page)
        self._channel.registerObject("arnoldHost", self._bridge)
        self.page.setWebChannel(self._channel, QWebEngineScript.ScriptWorldId.MainWorld)
        script = QWebEngineScript()
        script.setName("arnold-bridge")
        script.setSourceCode(_qwebchannel_js() + "\n" + BRIDGE_JS)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(False)
        self.page.scripts().insert(script)
        self.view.setPage(self.page)
        self.view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.view.setGeometry(self._parent.rect())
        self.view.show()                    # composited (transparent) so the first frame can render
        self.view.lower()
        self.view.load(self.stage_url)
        return True

    # -- host -> page -------------------------------------------------------------------------
    @property
    def active(self) -> bool:
        return self.view is not None

    def present(self, spec: dict, story: bool = False) -> int:
        """Request a validated spec; returns its revision (0 when the host is unavailable). ``story``:
        a board starts with its first panel alone (the voice will turn the pages)."""
        if not self._ensure():
            return 0
        self._revision += 1
        rev = self._revision
        self._specs[rev] = spec
        for old in [r for r in self._specs if r not in (rev, self.shown_revision)]:
            self._specs.pop(old, None)
        text = json.dumps(spec, ensure_ascii=True, allow_nan=False)
        story = bool(story) and spec.get("kind") == "board"
        self.resume()
        if self._ready:
            self._send_images(spec)
            self._bridge.presentRequested.emit(rev, text, story)
        else:
            self._pending = (rev, text, story)
        return rev

    def _send_images(self, spec: dict) -> None:
        """The pixels of an image visual (from Arnold's image store, never from the spec), before the spec."""
        from ..visual import images

        try:
            payload = images.payload_for(spec)
        except Exception:  # noqa: BLE001 - a missing picture is drawn as missing
            payload = {}
        self._bridge.imagesRequested.emit(json.dumps(payload, ensure_ascii=True))

    def _board_size(self) -> int:
        spec = self._specs.get(self.shown_revision) or {}
        return len(spec.get("panels") or []) if spec.get("kind") == "board" else 0

    def show_panel(self, index: int) -> bool:
        """Story mode on panel ``index`` of the board on screen."""
        if not self._ready or not isinstance(index, int) or isinstance(index, bool) \
                or not 0 <= index < self._board_size():
            return False
        self._bridge.storyRequested.emit(index)
        return True

    def play_beat(self, index: int, change: Optional[dict] = None) -> bool:
        """The next part of a reply has begun: view ``index`` comes to the front (0 for a visual with one view) and its
        simulation goes to ``change`` ({"preset", "params"}, already checked by ``visual.tours``). The page holds it back
        while the user has a hand on the visual, and leaves a visual alone whose controls they have set."""
        if not self._ready or not self.shown_revision or isinstance(index, bool) or not isinstance(index, int) \
                or not 0 <= index < max(1, self._board_size()):
            return False
        wanted = {k: v for k, v in (change or {}).items() if k in ("preset", "params")}
        self._bridge.beatRequested.emit(index, json.dumps(wanted, ensure_ascii=True, allow_nan=False) if wanted else "null")
        return True

    def show_grid(self) -> bool:
        if not self._ready or not self._board_size():
            return False
        self._bridge.gridRequested.emit()
        return True

    def set_history(self, index: int, count: int) -> None:
        """Where this visual sits among the conversation's visuals (the page's ‹ n / N › control)."""
        self._history = (int(index), int(count))
        if self._ready:
            self._bridge.historyRequested.emit(*self._history)

    @property
    def current_revision(self) -> int:
        return self._revision

    def spec(self, revision: int) -> Optional[dict]:
        return self._specs.get(revision)

    def set_geometry(self, rect) -> None:
        if self.view is not None:
            self.view.setGeometry(rect)

    def set_opacity(self, value: float) -> None:
        value = round(max(0.0, min(1.0, value)), 3)
        if self.view is None or value == self._opacity:
            return
        self._opacity = value
        self.view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, value < 0.98)
        if value >= 0.98:
            self.view.raise_()
        if self._ready:
            self._bridge.opacityRequested.emit(value)

    def set_reduced_motion(self, on: bool) -> None:
        self._reduced = bool(on)
        if self._ready:
            self._bridge.reducedMotionRequested.emit(self._reduced)

    def focus_item(self, item_id: str) -> bool:
        spec = self._specs.get(self.shown_revision)
        if spec is None or not self._ready or not self._valid_id(spec, item_id):
            return False
        self._bridge.focusRequested.emit(item_id)
        return True

    def reset_view(self) -> None:
        if self._ready:
            self._bridge.resetRequested.emit()

    def request_snapshot(self, timeout_ms: int = 400) -> int:
        """Ask the page for its live state; ``snapshot_ready`` follows, or nothing on timeout."""
        if not self._ready or self.shown_revision == 0:
            return 0
        self._snap_seq += 1
        req = self._snap_seq
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda r=req: self._snap_waiting.pop(r, None))
        timer.start(timeout_ms)
        self._snap_waiting[req] = timer
        self._bridge.snapshotRequested.emit(req)
        return req

    def suspend(self) -> None:
        """Hidden: stop all work in the page (reconciled by the next present/resume)."""
        if self.view is None or not self.view.isVisible():
            return
        from PySide6.QtWebEngineCore import QWebEnginePage

        self.set_opacity(0.0)
        self.view.hide()
        try:
            self.page.setLifecycleState(QWebEnginePage.LifecycleState.Frozen)
        except Exception:  # noqa: BLE001 - freezing is an optimisation
            log.debug("could not freeze the visual page", exc_info=True)

    def resume(self) -> None:
        if self.view is None:
            return
        from PySide6.QtWebEngineCore import QWebEnginePage

        if self.page.lifecycleState() != QWebEnginePage.LifecycleState.Active:
            self.page.setLifecycleState(QWebEnginePage.LifecycleState.Active)
        if not self.view.isVisible():
            self.view.setGeometry(self._parent.rect())
            self.view.show()

    def dispose_current(self) -> None:
        """The visual was closed: free its renderer resources in the page."""
        self.shown_revision = 0
        self._specs.clear()
        if self._ready:
            self._bridge.disposeRequested.emit()

    def shutdown(self) -> None:
        for timer in self._snap_waiting.values():
            timer.stop()
        self._snap_waiting.clear()
        self._ready = self._loaded = False
        self._pending = None
        self.shown_revision = 0
        self._specs.clear()
        view, page, profile = self.view, self.page, self.profile
        self.view = self.page = self.profile = None
        # Deleted now, in WebEngine's order (page, view, profile): ``deleteLater`` would leave
        # them to interpreter exit when no event loop runs again, and Chromium then crashes.
        import shiboken6

        if view is not None:
            view.hide()
        for obj in (page, view, profile):
            if obj is not None and shiboken6.isValid(obj):
                shiboken6.delete(obj)

    # -- page -> host ---------------------------------------------------------------------------
    def _on_loaded(self, ok: bool) -> None:
        self._loaded = bool(ok)
        if not ok:
            rev = self._pending[0] if self._pending else self._revision
            self._pending = None
            self.failed.emit(rev, "The visual page could not be loaded.")

    def _on_ready(self) -> None:
        self._ready = True
        self._bridge.opacityRequested.emit(self._opacity)
        self._bridge.reducedMotionRequested.emit(self._reduced)
        self.ready.emit()
        if self._pending is not None:
            rev, text, story = self._pending
            self._pending = None
            if rev == self._revision:
                self._send_images(self._specs.get(rev) or {})
                self._bridge.presentRequested.emit(rev, text, story)
        if self._history[1]:
            self._bridge.historyRequested.emit(*self._history)

    def _on_rendered(self, revision: int) -> None:
        if revision != self._revision:       # superseded while it was being drawn
            return
        self.shown_revision = revision
        self.rendered.emit(revision)

    def _on_failed(self, revision: int, message: str) -> None:
        if revision == self._revision:
            log.warning("visual revision %d failed in the page: %s", revision, message)
            self.failed.emit(revision, message)

    @staticmethod
    def _valid_id(spec: dict, item_id: str) -> bool:
        """An id the page may report for this spec (every kind; ``p<k>.<id>`` inside a board)."""
        if not isinstance(item_id, str) or len(item_id) > 80:
            return False
        try:
            return item_id in item_ids(spec)
        except (KeyError, TypeError, ValueError):
            return False

    def _on_event(self, text: str) -> None:
        try:
            data = json.loads(text)
        except ValueError:
            return
        if not isinstance(data, dict) or data.get("rev") != self.shown_revision or self.shown_revision == 0:
            return                            # stale: from a view that is no longer current
        spec = self._specs.get(self.shown_revision) or {}
        kind = data.get("type")
        if kind == "close":
            self.close_requested.emit()
        elif kind == "select":
            item = data.get("id")
            if isinstance(item, str) and self._valid_id(spec, item):
                self.selected.emit(self.shown_revision, item)
        elif kind == "change" and spec.get("kind") == "orbit":
            speed, gravity = _finite(data.get("speed"), 0.65, 1.35), _finite(data.get("gravity"), 0.65, 1.5)
            if speed is not None and gravity is not None:
                self.changed.emit(self.shown_revision, {"speed": speed, "gravity": gravity})
        elif kind == "page":
            index = data.get("index")
            if isinstance(index, int) and not isinstance(index, bool) and 0 <= index < self._board_size():
                self.panel_turned.emit(self.shown_revision, index)
        elif kind == "history":
            step = data.get("dir")
            if step in (-1, 1) and not isinstance(step, bool):
                self.history_requested.emit(int(step))

    def _on_snapshot(self, request: int, text: str) -> None:
        timer = self._snap_waiting.pop(request, None)
        if timer is None:                     # timed out or unknown: discard
            return
        timer.stop()
        try:
            data = json.loads(text)
        except ValueError:
            return
        if not isinstance(data, dict) or data.get("rev") != self.shown_revision or self.shown_revision == 0:
            return
        snap = data.get("snap") if isinstance(data.get("snap"), dict) else {}
        spec = self._specs.get(self.shown_revision) or {}
        selected = snap.get("selected")
        out = {"revision": self.shown_revision, "kind": spec.get("kind"),
               "selected": selected if isinstance(selected, str) and self._valid_id(spec, selected) else None}
        if spec.get("kind") == "board":
            pages, page = snap.get("pages"), snap.get("page")
            ok = all(isinstance(v, int) and not isinstance(v, bool) for v in (pages, page))
            out["mode"] = snap.get("mode") if snap.get("mode") in ("story", "grid") else None
            out["page"] = page if ok and 0 <= page < pages <= len(spec.get("panels") or []) else None
            out["pages"] = pages if out["page"] is not None else None
            size = len(spec.get("panels") or [])
            panel, views = snap.get("panel"), snap.get("views")
            out["panel"] = panel if isinstance(panel, int) and not isinstance(panel, bool) and 0 <= panel < size else None
            views = [v if isinstance(v, dict) else {} for v in views[:size]] if isinstance(views, list) else []
            out["views"] = [{"values": _settings(v.get("values")), "figures": _settings(v.get("figures"), figures=True),
                             "speed": _finite(v.get("speed"), 0.65, 1.35), "gravity": _finite(v.get("gravity"), 0.65, 1.5)} for v in views]
        if spec.get("kind") == "orbit":
            out["speed"] = _finite(snap.get("speed"), 0.65, 1.35)
            out["gravity"] = _finite(snap.get("gravity"), 0.65, 1.5)
            out["playing"] = bool(snap.get("playing"))
        if spec.get("kind") in ("lab", "dynamics", "space", "system"):
            out["values"], out["figures"] = _settings(snap.get("values")), _settings(snap.get("figures"), figures=True)
        self.snapshot_ready.emit(request, out)

    def _on_terminated(self, status, code) -> None:
        log.warning("visual renderer stopped (%s, %s); it will be recreated on the next visual", status, code)
        self._ready = False
        self._loaded = False
        self.shown_revision = 0
        self._specs.clear()
        view, page = self.view, self.page
        self.view = self.page = None
        if view is not None:
            view.hide()
            view.deleteLater()
        if page is not None:
            page.deleteLater()
        self.crashed.emit(str(status))
