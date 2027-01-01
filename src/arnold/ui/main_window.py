"""Main window: header, navigation rail, and the pages (Home = Arnold's stage + chat).

Pages are created once and kept alive; switching pages never stops a stream, a download,
a recording or a browser task. Closing the window shuts every owned child process down
through :meth:`Services.shutdown`.

Layout (ARNOLD_UI.md section 02)::

    +---------------------------------------------------------------+
    | mark Arnold  ● Ready · model            Writing   mic chat _ □ x|  header (56 px)
    +------+--------------------------------------+-----------------+
    | Home |                                      | Chat            |
    | Mem  |              ( eye )                 |                 |
    | ...  |                                      | composer        |
    +------+--------------------------------------+-----------------+
     rail             stage (Home)                  chat pane (34 %)
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QByteArray, QEvent, QPoint, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QVBoxLayout, QWidget

from ..core import about
from ..core.notices import FINDS
from ..models.registry import display_name
from . import theme, tuning, winframe
from .activity import ActivityAdapter
from .browser_page import BrowserPage
from .dial import CornerDial
from .chat_page import ChatPage
from .chrome import Header, NavRail, NotificationsPanel, StatusPanel
from .knowledge_page import KnowledgePage
from .kit import EdgeTab
from .layout_host import SplitHost
from .library_page import LibraryPage
from .memory_page import MemoryPage
from .floating_chat import ChatBubble, FloatingChat
from .model_bubble import ModelSheet
from .models_page import ModelsPage
from .monitor_panel import MonitorPanel
from .overview_page import OverviewPage
from .pages import PageStack
from .presence import Presence
from .settings_page import SettingsPage
from .stage import Stage
from .toast import ActionToast
from .updates_page import LOGS, UpdatesPage
from .vault_page import VaultPage
from .thought_panel import SideHost, ThoughtPanel, ThoughtTab
from .tuning import T
from .visual_controller import VisualController

# Below this the header, the split chat and the settings forms start to clip (2026-12-17 report);
# it still fits a 1366 x 768 laptop screen.
MIN_WINDOW_W, MIN_WINDOW_H = 960, 620

NAV = [("overview", "overview", "Overview"), ("home", "home", "Home"), ("memory", "memory", "Memory"),
       ("knowledge", "book", "Knowledge"),
       ("models", "models", "Models"), ("library", "gallery", "Library"),
       ("browser", "browser", "Browser"), ("vault", "lock", "Vault"), ("settings", "settings", "Settings")]
NAV_BOTTOM = [("updates", "journal", "Updates", about.version_label())]    # the version, always in sight, leads to its story
PAGES = ["overview", "home", "memory", "knowledge", "models", "library", "browser", "vault", "settings", "updates"]
ALIASES = {"chat": "home", "logs": "updates"}                       # the logs are a tab of Arnold Updates


class MainWindow(QMainWindow):
    def __init__(self, services, step: Optional[Callable[[], None]] = None) -> None:
        """``step`` is called after each part that takes a while (the start-up outline, ``boot.py``)."""
        super().__init__()
        step = step or (lambda: None)
        self.s = services
        self.setWindowTitle(services.brain.name or "Arnold")
        self.setMinimumSize(MIN_WINDOW_W, MIN_WINDOW_H)
        self._closing = False
        self._frame = None
        use_custom_frame = winframe.supported() and not services.config.get("ui.native_title_bar", False)
        if use_custom_frame:
            self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)

        root = QWidget()
        root.setObjectName("root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.header = Header(services.brain.name or "Arnold", window_controls=use_custom_frame)
        outer.addWidget(self.header)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.rail = NavRail(NAV, NAV_BOTTOM)
        self._fit_rail()
        body.addWidget(self.rail)

        self.stage = Stage()
        self.chat = ChatPage(services)
        self.chat.input.textChanged.connect(self._typed)
        self.thoughts = ThoughtPanel(services.mind, services.config)
        self.side = SideHost(self.stage, self.thoughts, services.config)
        self.home = SplitHost(self.side, self.chat, services.config)
        step()
        self.memory = MemoryPage(services)
        self.knowledge = KnowledgePage(services)
        self.models = ModelsPage(services)
        step()
        self.library = LibraryPage()
        self.library.opened.connect(self._show_example)
        self.library.asked.connect(self._start_question)
        self.browser = BrowserPage(services)
        self.vault = VaultPage(services)
        step()
        self.settings = SettingsPage(services)
        step()
        self.updates = UpdatesPage(services)
        self.updates.show_visual.connect(self._show_record_visual)
        self.updates.asked.connect(self._ask_about_record)
        self.overview = OverviewPage(services)
        step()
        self.stack = PageStack()
        self.pages = {"overview": self.overview, "home": self.home, "memory": self.memory, "knowledge": self.knowledge, "models": self.models, "library": self.library, "browser": self.browser,
                      "vault": self.vault, "settings": self.settings, "updates": self.updates}
        for name in PAGES:
            self.stack.addWidget(self.pages[name])
        self.pages["chat"] = self.home            # the chat lives on Home, beside the stage
        # the page area: the stack plus what floats over it (toast, chat bubble, floating chat)
        # (it stands on ``desk``: a docked hardware panel takes its room from the desk, and everything on it moves over)
        self.content = QWidget()
        self.desk = QWidget(self.content)
        desk_box = QVBoxLayout(self.desk)
        desk_box.setContentsMargins(0, 0, 0, 0)
        desk_box.addWidget(self.stack)
        self.content.installEventFilter(self)
        self.desk.installEventFilter(self)
        body.addWidget(self.content, 1)
        outer.addLayout(body, 1)
        self.setCentralWidget(root)
        step()

        # status details (one truthful line per subsystem) behind the header status
        self.status_panel = StatusPanel(self)
        self.status_reasoning: QLabel = self.status_panel.reasoning
        self.status_decision: QLabel = self.status_panel.decision
        self.status_browser: QLabel = self.status_panel.browser
        self.status_voice: QLabel = self.status_panel.voice
        self.status_download: QLabel = self.status_panel.download
        self.sheet = ModelSheet(root, services, self.header.status_button)      # the models behind the header's bubble
        self.header.status_clicked.connect(self.sheet.toggle)
        self.sheet.opened.connect(self.header.status_button.set_open)
        self.sheet.details.connect(self._show_status_panel)
        self.sheet.navigate.connect(self.open_target)
        self.notices_panel = NotificationsPanel(services.notices, self)
        self.notices_panel.act.connect(self.open_target)
        self.header.bell.clicked.connect(self._show_notices)
        services.notices.added.connect(lambda _id: self._refresh_bell())
        self.toast = ActionToast(self.desk)
        self.toast.act.connect(self.open_target)
        services.notices.added.connect(self._maybe_toast)
        services.notices.changed.connect(self._refresh_bell)

        self.activity = ActivityAdapter(services, self.stage, self.header, self.chat, self)
        self.visuals = VisualController(services, self.stage, self.chat, self)
        self.chat.submit = self.visuals.submit
        self.activity.offer_visual = self.visuals.offer_reply
        self.bubble = ChatBubble(self.desk)
        self.bubble.eye.set_source(self.stage)          # the bubble and the header show the home eye
        self.header.mark.set_source(self.stage)
        self.float_chat = FloatingChat(self.desk, services, self.visuals.submit)
        self.bubble.clicked.connect(self.float_chat.toggle)
        self.float_chat.opened.connect(self.bubble.hold)
        self.float_chat.go_home.connect(self._float_to_home)
        self.monitor = MonitorPanel(self.content, services)
        self.monitor.asked.connect(self._take_advice)
        self.edge = EdgeTab(self.content, "pulse", "Performance and hardware", "Ctrl+M")               # on every page: opens the hardware panel
        self.edge.clicked.connect(self.toggle_monitor)
        self.monitor.placed.connect(self._place_monitor)
        self.monitor.closed.connect(lambda: self.edge.setChecked(False))
        self.think_tab = ThoughtTab(self.side)          # at Home's left edge: opens the chain of thought
        self.think_tab.clicked.connect(self.toggle_thoughts)
        self.side.placed.connect(self._place_think_tab)
        self.side.opened.connect(self._on_thoughts)
        self.thoughts.show_visual.connect(self._show_visual)
        services.mind.began.connect(lambda _t: self.think_tab.set_live(True))
        services.mind.grew.connect(lambda t: t.done and self.think_tab.set_live(False))
        self.dial = CornerDial(services.governor, self.stage, services.effort)
        self.presence = Presence(services.governor, parent=self)
        self.overview.navigate.connect(self.open_target)
        self.knowledge.navigate.connect(self.open_target)
        self.memory.navigate.connect(self.open_target)
        self.knowledge.on_stage.connect(lambda spec: self._show_record_visual(spec, "note-picture"))
        self.settings.navigate.connect(self.open_target)
        self.overview.open_model.connect(self._open_model_info)

        # wiring
        self.rail.selected.connect(self.show_page)
        self.rail.words.clicked.connect(self._toggle_rail_words)
        self.header.chat.clicked.connect(self.toggle_chat)
        self.header.web.setChecked(bool(getattr(services, "web_search", False)))
        self.header.web.toggled.connect(services.set_web_search)
        services.web_search_changed.connect(self._on_web_search)
        self.home.chat_visibility_changed.connect(self._on_chat_visibility)
        self.home.compact_changed.connect(self.chat.set_compact)
        self.chat.close_requested.connect(self.close_chat)
        self.chat.open_browser.connect(self._open_task)
        self.chat.open_models.connect(lambda: self.show_page("models"))
        self.chat.visual_requested.connect(self._show_visual)
        self.chat.thoughts_requested.connect(self.show_thoughts)
        self.chat.keep_requested.connect(self._keep_visual)
        self.chat.picture_requested.connect(lambda rel, words: self.knowledge.show_picture(rel, words))
        self.chat.updates_requested.connect(lambda: self.open_target({"page": "updates"}))
        self.chat.note_requested.connect(lambda path, heading: self.open_target({"page": "knowledge", "note": path, "heading": heading}))
        self.stage.graphic_failed.connect(lambda msg: self.header.activity.setText(f"Visual not shown: {msg}"))
        self.stage.graphic_shown.connect(self._on_visual_shown)
        self.stage.graphic_closed.connect(self._place_dial)
        self.stage.installEventFilter(self)
        self.models.use_in_chat.connect(lambda: self.show_page("chat"))
        if use_custom_frame:
            self.header.btn_min.clicked.connect(self.showMinimized)
            self.header.btn_max.clicked.connect(self._toggle_maximized)
            self.header.btn_close.clicked.connect(self.close)
        for signal in (services.runtime.state_changed, services.decision.state_changed,
                       services.browser.session_changed, services.voice.state_changed):
            signal.connect(lambda _s: self._refresh_status())
        services.downloads.job_changed.connect(lambda _j: self._refresh_status())
        services.config.subscribe(self._on_config)
        tuning.subscribe(self._on_tuning)

        QShortcut(QKeySequence("Ctrl+J"), self, activated=self.toggle_chat)
        QShortcut(QKeySequence("Ctrl+Space"), self, activated=self.activity.toggle_listening)
        QShortcut(QKeySequence("Ctrl+."), self, activated=self.activity.stop_all)
        QShortcut(QKeySequence("Ctrl+M"), self, activated=self.toggle_monitor)
        QShortcut(QKeySequence("Ctrl+T"), self, activated=self.toggle_thoughts)
        esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self._escape)
        esc.setContext(Qt.ShortcutContext.WindowShortcut)
        self._refresh_status()

        geometry = services.config.get("general.geometry", "")
        if services.config.get("general.remember_window") and geometry:
            self.restoreGeometry(QByteArray.fromBase64(geometry.encode()))
        else:
            self.resize(1280, 820)
        start = services.config.get("general.startup_page", "home")
        start = ALIASES.get(start, start)
        self.show_page(start if start in PAGES else "home", animated=False)
        if services.config.get("ui.thoughts_open", False):
            self.side.set_open(True, animated=False)
        if self.monitor.docked and services.config.get("ui.monitor_open", False):      # as it was left
            self.toggle_monitor()
        self._compositor = winframe.prepare_composition(root)
        if use_custom_frame:
            self._frame = winframe.NativeFrame(self, self._is_caption)
            if not self._frame.install():
                self.setWindowFlag(Qt.WindowType.FramelessWindowHint, False)
                self._frame = None

    # -- navigation ---------------------------------------------------------------------------
    def show_page(self, name: str, animated: bool = True) -> None:
        open_chat, asked = name == "chat", name
        name = ALIASES.get(name, name)
        page = self.pages[name]
        self.stack.switch_to(page, animated=animated)
        self.rail.select(name, animated=animated)
        self._place_floating()
        if open_chat:
            self.open_chat()
        elif asked == LOGS:
            self.updates.open_logs()

    def _on_web_search(self, on: bool) -> None:
        """The switch follows the session state (the chat's "Enable Web Search" turns it on too)."""
        if self.header.web.isChecked() != on:
            self.header.web.blockSignals(True)
            self.header.web.setChecked(on)
            self.header.web.blockSignals(False)
            self.header.web.anim.go("on", 1.0 if on else 0.0, 240)
            self.header.web._on_toggled(on)

    def open_target(self, target: dict) -> bool:
        """Follow a notice's target: open the page, then the section, with the setting highlighted."""
        page = ALIASES.get(target.get("page", ""), target.get("page", ""))
        if page not in self.pages:
            return False
        if target.get("page") == LOGS:
            page = LOGS
        if target.get("panel") == "performance":      # it lies over whatever page is open
            if not self.monitor.is_open:
                self.toggle_monitor()
            return True
        self.show_page(page)
        if target.get("visual"):
            conversation_id, message_id, visual_id = target["visual"]
            chat = self.s.chat
            if chat.conversation.id != conversation_id and not chat.open(conversation_id):
                return False                              # (deleted since)
            return self.visuals.open_message(message_id, visual_id)
        if target.get("panel") == "monitor":
            if not self.monitor.is_open:
                self.toggle_monitor()
        elif page == "settings":
            self.settings.highlight(target.get("setting", ""), target.get("section", ""))
        elif page == "models" and target.get("find") in FINDS:
            query, cats = FINDS[target["find"]]
            self.models.find(query, cats)
        elif page == "memory" and target.get("memory"):
            self.memory.reveal(target["memory"])
        elif page == "home" and target.get("chat"):
            self.open_chat()
            self.chat._open_earlier(*target["chat"])
        elif page == "knowledge" and target.get("section") == "review":
            self.knowledge.view.select("review")
        elif page == "knowledge" and target.get("note"):
            return self.knowledge.open_note(target["note"], target.get("heading", ""))
        elif page == "updates" and target.get("entry"):
            self.updates.open_entry(target["entry"])
        elif page == "models" and target.get("section"):
            self.models.show_tab(target["section"])
        return True

    def _maybe_toast(self, notice_id: str) -> None:
        notice = next((n for n in self.s.notices.items() if n.id == notice_id), None)
        if notice is not None and notice.target and (notice.level in ("warning", "error") or notice.target.get("asked")):
            self.toast.show_notice(notice)

    def _open_model_info(self, key: str) -> None:
        self.show_page("models")
        self.models.open_model(key)

    def _float_to_home(self) -> None:
        self.float_chat.close_popover()
        self.show_page("home")

    def _place_floating(self) -> None:
        """The chat bubble lives on every page but Home (Home has the chat pane)."""
        on_home = self.stack.currentWidget() is self.home
        self.bubble.place()
        self.bubble.setVisible(not on_home)
        self.bubble.raise_()
        if on_home and self.float_chat.is_open:
            self.float_chat.close_popover()
        if self.float_chat.isVisible():
            self.float_chat.place()
            self.float_chat.raise_()
        self.monitor.bottom = 16 if on_home else 92           # the chat button keeps its corner
        self._place_edge()
        if self.toast.isVisible():
            self.toast.place()
            self.toast.raise_()

    def _place_monitor(self) -> None:
        """The panel moved. Docked, it takes its room from the pages: on Home they follow it frame by frame (the stage and
        the chat are made for that), any other page moves over once, before the panel slides in or after it has left."""
        room, gliding = self.monitor.room(), self.monitor.anim.value("open") < 0.999
        if room and gliding and self.stack.currentWidget() is not self.home:
            room = self.monitor.drawer_w
        self.desk.setGeometry(0, 0, self.content.width() - room, self.content.height())
        self._place_edge()

    def _place_edge(self) -> None:
        """The tab sits at the page's right edge, or at the open panel's left one."""
        x = self.content.width()
        if self.monitor.isVisible():
            x = min(x, self.monitor.x() + 1)
        self.edge.move(x - self.edge.width(), round((self.content.height() - self.edge.height()) * 0.42))
        self.edge.raise_()

    def _place_dial(self) -> None:
        """The small dial stands in the stage's corner while the eye has the stage to itself."""
        self.dial.setVisible(not self.stage.graphic_visible and self.stage.width() >= 340 and self.stage.height() >= 260)
        self.dial.place()

    def _typed(self) -> None:
        self.s.placer.touch()               # somebody is writing a message: the model stays where it is
        self.s.keeper.touch()               # ... and is theirs alone

    def toggle_monitor(self) -> None:
        self.monitor.toggle()
        self.s.config.set("ui.monitor_open", self.monitor.is_open)
        self.edge.setChecked(self.monitor.is_open)
        if self.monitor.is_open and self.float_chat.is_open:
            self.float_chat.close_popover()
        self._place_edge()

    # -- the chain of thought ---------------------------------------------------------------------------
    def toggle_thoughts(self) -> None:
        if self.stack.currentWidget() is not self.home:
            self.show_page("home")
            self.side.set_open(True)
        else:
            self.side.toggle()
        self.think_tab.setChecked(self.side.is_open)

    def show_thoughts(self, message_id: str = "") -> None:
        """The panel with the way to this reply (or to the one being written)."""
        if message_id:
            self.thoughts.show_message(message_id)
        if self.stack.currentWidget() is not self.home:
            self.show_page("home")
        self.side.set_open(True)
        if self.home.compact and self.home.chat_open:
            self.close_chat()                      # compact: the panel lies where the chat was

    def _on_thoughts(self, on: bool) -> None:
        self.think_tab.setChecked(on)
        self.s.config.set("ui.thoughts_open", on)
        self._place_think_tab()

    def _place_think_tab(self) -> None:
        shown = round(self.side.spring.x)
        self.think_tab.move(max(0, shown - 1), round((self.side.height() - self.think_tab.height()) * 0.42))
        self.think_tab.setVisible(shown < self.side.width() - 40)
        self.think_tab.raise_()

    def _take_advice(self, what: str) -> None:
        if what == "reload":
            self.s.reload_local_model()
        elif what.startswith("load:"):
            self.s.load_local_model(what[5:])
        elif what in ("test", "levels"):
            ok, why = self.s.selftest.start(levels=what == "levels")
            if not ok:
                self.monitor.replies.say(why)
        elif what == "stop":
            self.s.selftest.stop()
        elif what == "history":
            from ..core import performance
            from ..visual.spec import checked_proposal

            spec = performance.visual(self.s.selfwatch.log.samples)
            if spec is not None:
                self.show_page("home")
                self.stage.show_visual(checked_proposal(spec), {"visual_id": "performance", "message_id": "performance", "rev": 1})

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Resize:
            if obj is self.content:
                self.monitor.relayout()
                self._place_monitor()
            elif obj is self.desk:
                self._place_floating()
            elif obj is self.stage:
                self._place_dial()
        return super().eventFilter(obj, event)

    def open_chat(self) -> None:
        if self.stack.currentWidget() is not self.home:
            self.show_page("home")
        self.home.set_chat_open(True)
        self.chat.input.setFocus()          # keyboard-opened chat: focus now, not after the reveal

    def close_chat(self) -> None:
        if self.home.chat_open:
            self.home.set_chat_open(False)
            self.stage.setFocus()

    def toggle_chat(self) -> None:
        if self.home.chat_open and self.stack.currentWidget() is self.home:
            self.close_chat()
        else:
            self.open_chat()

    def _on_chat_visibility(self, on: bool) -> None:
        self.header.chat.setChecked(on)

    def _escape(self) -> None:
        """Escape closes the innermost thing: the hardware panel, the graphic, then the chat (popups and dialogs close
        themselves)."""
        on_home = self.stack.currentWidget() is self.home
        if self.sheet.is_open:
            self.sheet.close_sheet()
        elif self.monitor.is_open and not self.monitor.beside:      # docked, it is a piece of the window
            self.monitor.close_drawer()
        elif on_home and self.side.is_open and (self.thoughts.wide or self.thoughts.isAncestorOf(self.focusWidget())):
            self.thoughts.set_wide(False) if self.thoughts.wide else self.side.set_open(False)
        elif self.stage.graphic_visible and self.stack.currentWidget() is self.home and not (
                self.home.chat_open and self.chat.isAncestorOf(self.focusWidget())):
            self.stage.close_graphic()
        elif self.home.chat_open and self.stack.currentWidget() is self.home:
            if self.s.chat.busy and self.chat.isAncestorOf(self.focusWidget()):
                self.activity.stop_all()
            else:
                self.close_chat()

    def _open_task(self, task_id: str) -> None:
        self.browser.show_task(task_id)
        self.show_page("browser")

    def _show_visual(self, message_id: str, visual_id: str = "", panel: int = -1) -> None:
        self.visuals.open_message(message_id, visual_id, panel)

    def _keep_visual(self, message_id: str, visual_id: str) -> None:
        """A picture or a visual of a reply goes into a note of the owner's choice."""
        from ..visual import records
        from .keep_picture import KeepInNote

        vault = self.s.knowledge
        record = records.find(self.s.chat.conversation.find(message_id), visual_id)
        if record is None:
            return
        if not vault.ready:
            self.s.notices.post("warning", "Knowledge", "There is no folder of notes yet", "Choose or make one on the Knowledge page.", target={"page": "knowledge", "action": "Open it"})
            return
        spec = record["spec"]
        if spec.get("kind") != "image":
            self._show_visual(message_id, visual_id)           # it is kept as it stands on the stage
        ask = KeepInNote(vault, str(spec.get("title") or "Picture"), self)
        ask.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        ask.chosen.connect(lambda path, new: self._keep_in(path, new, spec, message_id, visual_id))
        ask.open()

    def _keep_in(self, path: str, new: str, spec: dict, message_id: str, visual_id: str) -> None:
        from ..core.background import run_in_background
        from ..visual import images

        vault, title, source = self.s.knowledge, str(spec.get("title") or "Picture"), self.s.chat.conversation.id
        if spec.get("kind") == "image":
            found = [(images.raw_of(i["ref"]), i.get("caption") or title, i.get("caption", ""), i.get("credit", "")) for i in spec["images"]]
            found = [x for x in found if x[0]]
        else:
            seen = self.stage.picture_of(message_id, visual_id)
            found = [(seen, title, str(spec.get("summary") or title), "Drawn by Arnold")] if seen is not None else []

        def failed(why) -> None:
            self.s.notices.post("warning", "Knowledge", "The picture was not kept", str(why), target={"page": "knowledge", "action": "Open the notes"})

        if not found:
            failed("It is not on the stage yet, or its file is gone. Open it and try again.")
            return

        def work() -> str:
            where = path or vault.create(new)
            vault.add_pictures(where, found, source)
            return where

        def done(where: str) -> None:
            self.s.notices.post("info", "Knowledge", f"Kept in \u201c{where.rsplit('/', 1)[-1].removesuffix('.md')}\u201d", target={"page": "knowledge", "note": where, "action": "Open the note", "asked": True})

        run_in_background(work, done, failed)

    def _show_record_visual(self, spec: dict, entry: str) -> None:
        """A picture from the Updates page goes on the stage; no message owns it."""
        self.show_page("home")
        self.stage.show_visual(spec, {"visual_id": spec["title"], "message_id": f"record-{entry}", "rev": 1})

    def _show_example(self, item_id: str) -> None:
        """An example from the Library goes on the stage; no message owns it."""
        from ..visual import library
        from ..visual.spec import checked_proposal

        self.show_page("home")
        self.stage.show_visual(checked_proposal(library.spec(item_id)), {"visual_id": f"library-{item_id}", "message_id": "library", "rev": 1})

    def _start_question(self, start: str) -> None:
        """The beginning of a question waits in the box for its subject."""
        self.show_page("chat")
        self.chat.input.setPlainText(start)
        self.chat.input.moveCursor(QTextCursor.MoveOperation.End)
        self.chat.input.setFocus()

    def _ask_about_record(self, question: str) -> None:
        self.show_page("chat")
        if self.s.chat.busy:
            self.chat.input.setPlainText(question)          # it is still answering: the question waits in the box
        else:
            self.chat.submit(question)

    def _on_visual_shown(self, _owner: dict) -> None:
        self._place_dial()
        if self.home.compact and self.home.chat_open:
            self.close_chat()                      # compact: the stage takes the view
        if self.side.is_open and self.side.covers:  # and beside a chain of thought that filled the page there is room for it
            self.thoughts.set_wide(False) if self.thoughts.wide else self.side.set_open(False)

    def show_demo_visual(self, kind: str = "graph") -> bool:
        """Developer-only (``--visual-demo``): a Visualization Kit fixture from ``tests/fixtures/visual``.
        Never used in normal sessions; the fixtures are not part of the application."""
        import json
        from pathlib import Path

        from ..visual.spec import VisualError, checked_proposal

        path = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "visual" / f"{kind}.json"
        try:
            spec = checked_proposal(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, VisualError) as exc:
            self.header.activity.setText(f"Demo visual unavailable: {exc}")
            return False
        return self.stage.show_visual(spec, {"visual_id": "demo", "message_id": f"demo-{kind}", "rev": 1})

    def request_greeting(self) -> None:
        self.activity.request_greeting()

    # -- window chrome ------------------------------------------------------------------------------
    def _is_caption(self, x: float, y: float) -> bool:
        if y < 0 or y >= self.header.height():
            return False
        return not self.header.interactive_at(QPoint(int(x), int(y)))

    def nativeEvent(self, event_type, message):  # noqa: N802 - Qt API
        if self._frame is not None and bytes(event_type) == b"windows_generic_MSG":
            result = self._frame.handle(message)
            if result is not None:
                return True, result
        return super().nativeEvent(event_type, message)

    def _toggle_maximized(self) -> None:
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def event(self, event) -> bool:  # noqa: D401 - Qt API
        if event.type() == QEvent.Type.WinIdChange and self._frame is not None and self._frame.active:
            # The native window was recreated (Qt does that when a window changes how it is
            # composited): its frame styles belong to the old handle, so install them again.
            self._frame.install()
        return super().event(event)

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and not self.isMinimized():
            self.stage.kick()                       # restored: the stage paused while minimized
            self.monitor.kick()
            self.thoughts.view.kick()
        if event.type() == QEvent.Type.WindowStateChange and self._frame is not None:
            self.header.btn_max.set_icon("restore" if self.isMaximized() else "maximize")
            self.header.btn_max.setToolTip("Restore" if self.isMaximized() else "Maximize")
            # once the new state has settled, let Windows compute the frame again: a frame computed
            # mid-transition left the native frame and caption buttons showing under the header
            QTimer.singleShot(0, self._frame.refresh)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit_rail()
        self.sheet.relayout()

    def _fit_rail(self) -> None:
        """Icons alone when the window is too low for the words under them, or when the words are switched off."""
        low = self.height() < T.layout.rail_compact_below
        words = bool(self.s.config.get("ui.rail_labels", True))
        self.rail.set_compact(low or not words)
        self.rail.set_choice(words, possible=not low)
        self.rail.setFixedWidth(T.layout.rail_compact_w if self.rail.compact else T.layout.rail_w)

    def _toggle_rail_words(self) -> None:
        self.s.config.set("ui.rail_labels", not self.s.config.get("ui.rail_labels", True))
        self._fit_rail()

    # -- status -------------------------------------------------------------------------------------
    def _on_config(self, key: str) -> None:
        if key.startswith("reasoning.") or key.startswith("voice."):
            self._refresh_status()

    def _on_tuning(self) -> None:
        self.stage.tuning_changed()
        self.home.update()

    def _refresh_status(self) -> None:
        s = self.s
        mode = s.config.get("reasoning.mode", "disabled")
        if mode == "local":
            rt = s.runtime
            name = display_name(rt.model) if rt.model else "no model"
            text = f"Reasoning: local · {name} · {rt.state}"
        elif mode == "api":
            profile = s.config.active_api_profile()
            text = f"Reasoning: API · {profile['name'] if profile else 'no profile'}"
        else:
            text = "Reasoning: disabled"
        self.status_reasoning.setText(text)
        if hasattr(self, "bubble"):          # the floating chat's dot: can Arnold answer right now?
            can = (mode == "local" and s.runtime.state == "ready") or mode == "api"
            self.bubble.status = theme.GOOD if can else theme.WARN if mode == "local" else theme.MUTED
            self.bubble.update()
        self.status_decision.setText(f"Decision model: {s.decision.state.replace('_', ' ')}")
        self.status_browser.setText(f"Browser: {s.browser.session_state}")
        self.status_voice.setText(f"Voice: {s.voice.describe()}")
        active = [j for j in s.downloads.jobs() if j.active]
        if active:
            j = active[0]
            pct = f"{j.fraction * 100:.0f}%" if j.fraction is not None else ""
            self.status_download.setText(f"Downloading {j.filename} {pct}")
        else:
            self.status_download.setText("No downloads running")

    def _show_status_panel(self) -> None:
        self._refresh_status()
        stats = self.stage.paint_times[-120:]
        if stats:
            mean = 1000 * sum(stats) / len(stats)
            self.status_panel.perf.setText(f"Stage paint {mean:.1f} ms average over the last {len(stats)} frames")
        else:
            self.status_panel.perf.setText("")
        self.status_panel.adjustSize()
        anchor = self.header.status_button
        self.status_panel.move(anchor.mapToGlobal(QPoint(0, anchor.height() + 6)))
        self.status_panel.show()

    def _refresh_bell(self) -> None:
        n = self.s.notices
        self.header.bell.set_badge(n.worst_unread, n.unread)
        if self.notices_panel.isVisible():
            self.notices_panel.rebuild()

    def _show_notices(self) -> None:
        self.notices_panel.rebuild()
        anchor = self.header.bell
        pos = anchor.mapToGlobal(QPoint(anchor.width(), anchor.height() + 6))
        self.notices_panel.move(pos.x() - self.notices_panel.width(), pos.y())
        self.notices_panel.show()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt API
        if self.s.config.get("general.remember_window"):
            self.s.config.set("general.geometry", bytes(self.saveGeometry().toBase64()).decode())
        if not self._closing:
            self._closing = True
            tuning.unsubscribe(self._on_tuning)
            if self.stage.host is not None:
                self.stage.host.shutdown()          # the visual page goes before Qt tears down WebEngine
            self.knowledge.note.rescue()            # words still in the editor go to the note, or beside it
            self.vault.lock()                       # saves pending edits, then forgets the key
            self.s.shutdown()
        event.accept()
