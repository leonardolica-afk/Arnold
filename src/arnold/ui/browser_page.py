"""Browser page: the isolated automation browser, browser tasks and their live progress.

Shows session control (visible/headless), the current page, a task form,
which reasoning (System 2) and decision (System 1) models a task will use,
every step with its route (rules / System 1 / System 2), latency and result,
approval requests for consequential actions, the verified result, and past
tasks. Tasks proposed in Chat appear here too: both pages share one TaskStore.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHeaderView, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit, QSizePolicy, QSplitter, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..core import tasks as T
from ..llm.endpoints import EndpointUnavailable, resolve
from . import theme
from .browser_live import LiveView
from .lists import two_lines
from .widgets import Card, Choice, Pill, ScrollColumn, as_text, button, label, row

ROUTERS = [("hybrid", "Hybrid: rules → decision model → reasoning model"),
           ("reasoning", "Reasoning model only"),
           ("decision", "Rules + decision model only (no reasoning model)"),
           ("deterministic", "Rules only (no models)")]
MODES = [("read_only", "Read-only (follow links, read)"),
         ("interactive", "Interactive (may type and select; asks before submitting)")]
STATUS_PILL = {T.PROPOSED: ("Waiting for authorization", "warn"), T.AUTHORIZED: ("Authorized", "busy"),
               T.RUNNING: ("Running", "busy"), T.SUCCEEDED: ("Succeeded", "ok"), T.FAILED: ("Failed", "bad"),
               T.CANCELLED: ("Stopped", "idle"), T.REJECTED: ("Rejected", "idle")}
ROUTE_NAMES = {"deterministic": "rules", "decision": "System 1", "reasoning": "System 2", "stop": "stop",
               "user": "you"}


def _column(right: int, left: int) -> tuple[ScrollColumn, QVBoxLayout]:
    """A column that fills the page and scrolls when the window is too low for what stands in it."""
    column = ScrollColumn(spacing=theme.GAP_M)
    column.box.takeAt(0)                       # the lists take the spare room, not an empty end
    column.box.setContentsMargins(left, 0, right, 0)
    return column, column.box


class BrowserPage(QWidget):
    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s = services
        self.b = services.browser
        self.task_id = ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(*theme.PAGE)
        outer.setSpacing(10)

        # header: session control
        self.session_pill = Pill("Off", "idle")
        self.headless = QCheckBox("Headless (no window)")
        self.btn_session = button("Start browser", "primary", self._toggle_session)
        self.btn_live = button("Live view", None, self._toggle_live)
        self.btn_live.setCheckable(True)
        self.btn_live.setToolTip("Watch the automation browser inside Arnold: the links it sees and the element "
                                 "each step acts on are highlighted. It runs on its own; nothing you do here "
                                 "reaches the page.")
        outer.addLayout(row(label("Browser", "title", wrap=False), self.session_pill, None, self.headless,
                            self.btn_live, self.btn_session))
        self.session_detail = label("", "faint")
        outer.addWidget(self.session_detail)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.setObjectName("gapSplit")
        split.setHandleWidth(8)
        outer.addWidget(split, 1)

        # left column: task form + history
        left, lbox = _column(4, 0)
        form = Card()
        form.box.addWidget(label("New task", "heading"))
        self.goal = QPlainTextEdit()
        self.goal.setPlaceholderText("What should Arnold do in the browser? e.g. \"Open the 'Library reference' "
                                     "on docs.python.org and tell me what the json module is for.\"")
        self.goal.setMinimumHeight(70)
        self.goal.setMaximumHeight(130)
        form.box.addWidget(self.goal)
        self.start_url = QLineEdit()
        self.start_url.setPlaceholderText("Start page (optional), e.g. https://docs.python.org/3/")
        form.box.addWidget(self.start_url)
        self.mode = Choice()
        for key, text in MODES:
            self.mode.addItem(text, key)
        self.router = Choice()
        for key, text in ROUTERS:
            self.router.addItem(text, key)
        choices = QVBoxLayout()                              # the name above: the choices are long, the column is not
        choices.setSpacing(theme.GAP_XS)
        for name, combo in (("Mode", self.mode), ("Routing", self.router)):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(16)
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            combo.setAccessibleName(name)
            if choices.count():
                choices.addSpacing(theme.GAP_XS)
            choices.addWidget(label(name, "muted", wrap=False))
            choices.addWidget(combo)
        form.box.addLayout(choices)
        self.models_line = label("", "faint")
        form.box.addWidget(self.models_line)
        self.btn_run = button("Authorize and run", "accent", self._run)
        self.btn_stop = button("Stop task", "danger", self.b.cancel_task)
        form.box.addLayout(row(self.btn_run, self.btn_stop, None))
        lbox.addWidget(form)
        lbox.addWidget(label("Recent tasks", "heading"))
        self.history = two_lines(QListWidget())   # long goals wrap (full text in the tooltip)
        self.history.itemClicked.connect(lambda item: item.data(Qt.ItemDataRole.UserRole)
                                         and self.show_task(item.data(Qt.ItemDataRole.UserRole)))
        self.history.setMinimumHeight(132)
        lbox.addWidget(self.history, 1)
        left.setMinimumWidth(300)
        split.addWidget(left)

        # right column: page, task, steps, result, log (or the live view)
        self.right_stack = QStackedWidget()
        right, rbox = _column(0, 4)
        page = Card()
        self.page_title = label("No page", "heading")
        self.page_url = label("", "faint", selectable=True)
        self.nav_url = QLineEdit()
        self.nav_url.setPlaceholderText("Open a URL in the automation browser (allowed domains only)")
        self.nav_url.returnPressed.connect(self._navigate)
        page.box.addWidget(self.page_title)
        page.box.addWidget(self.page_url)
        page.box.addLayout(row(self.nav_url, button("Open", None, self._navigate)))
        rbox.addWidget(page)

        task = Card()
        self.task_pill = Pill("No task", "idle")
        self.task_goal = label("", selectable=True)
        self.task_meta = label("", "faint")
        task.box.addLayout(row(label("Task", "heading", wrap=False), self.task_pill, None))
        task.box.addWidget(self.task_goal)
        task.box.addWidget(self.task_meta)
        self.approval_box = Card()
        self.approval_box.setProperty("selected", "true")
        self.approval_text = label("")
        self.approval_box.box.addWidget(self.approval_text)
        self.approval_box.box.addLayout(row(button("Approve this action", "accent", lambda: self._answer(True)),
                                            button("Decline", "danger", lambda: self._answer(False)), None))
        self.approval_box.hide()
        task.box.addWidget(self.approval_box)
        rbox.addWidget(task)

        self.steps = QTableWidget(0, 5)
        self.steps.setHorizontalHeaderLabels(["#", "Route", "Action", "Result", "ms"])
        self.steps.verticalHeader().setVisible(False)
        self.steps.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.steps.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.steps.setWordWrap(True)
        header = self.steps.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.steps.setMinimumHeight(120)
        rbox.addWidget(self.steps, 2)

        result = Card()
        self.result_title = label("Result", "heading")
        self.result_text = label("", selectable=True)
        self.result_metrics = label("", "faint", selectable=True)
        result.box.addWidget(self.result_title)
        result.box.addWidget(self.result_text)
        result.box.addWidget(self.result_metrics)
        rbox.addWidget(result)

        self.log_toggle = QCheckBox("Show browser worker log")
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(800)
        self.log.setMinimumHeight(90)
        self.log.hide()
        self.log_toggle.toggled.connect(self.log.setVisible)
        rbox.addWidget(self.log_toggle)
        rbox.addWidget(self.log, 1)
        self.right_stack.addWidget(right)
        live = QWidget()
        lv = QVBoxLayout(live)
        lv.setContentsMargins(4, 0, 0, 0)
        lv.setSpacing(8)
        self.live_head = label("", "faint", wrap=False)
        self.live_view = LiveView()
        self.live_step = label("", "muted")
        lv.addLayout(row(label("Live view", "heading", wrap=False), self.live_head, None,
                         button("Details", None, lambda: self._show_live(False))))
        lv.addWidget(self.live_view, 1)
        lv.addWidget(self.live_step)
        self.right_stack.addWidget(live)
        split.addWidget(self.right_stack)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        split.setSizes([380, 620])

        # wiring
        self.b.session_changed.connect(lambda _s: self._refresh_session())
        self.b.page_changed.connect(self._on_page)
        self.b.approval_changed.connect(self._refresh_approval)
        self.b.log_line.connect(self.log.appendPlainText)
        self.b.frame.connect(self._on_frame)
        self.b.step.connect(self._on_live_step)
        self.b.task_started.connect(lambda _t: self._show_live(True) if self.isVisible() else None)
        self.s.tasks.changed.connect(self._on_task_changed)
        self.s.runtime.state_changed.connect(lambda _s: self._refresh_models())
        self.s.decision.state_changed.connect(lambda _s: self._refresh_models())
        self.s.config.subscribe(self._on_config)
        self.headless.toggled.connect(self._on_headless)
        self.mode.currentIndexChanged.connect(lambda _i: self.s.config.set("browser.mode", self.mode.currentData()))
        self.router.currentIndexChanged.connect(
            lambda _i: self.s.config.set("browser.router", self.router.currentData()))
        self._load_config()
        self._refresh_session()
        self._refresh_history()
        self._refresh_models()
        self.log.setPlainText(self.b.log_text())
        recent = self.s.tasks.recent(1)
        if recent:
            self.show_task(recent[0]["id"])
        else:
            self._render_task(None)

    # -- config / status ----------------------------------------------------------------
    def _load_config(self) -> None:
        for combo, key in ((self.mode, "browser.mode"), (self.router, "browser.router")):
            combo.blockSignals(True)
            index = combo.findData(self.s.config.get(key))
            combo.setCurrentIndex(max(0, index))
            combo.blockSignals(False)
        self.headless.blockSignals(True)
        self.headless.setChecked(self.b.headless)
        self.headless.blockSignals(False)

    # -- live view ------------------------------------------------------------------------------
    def _toggle_live(self) -> None:
        self._show_live(self.right_stack.currentIndex() != 1)

    def _show_live(self, on: bool) -> None:
        self.right_stack.setCurrentIndex(1 if on else 0)
        self.btn_live.setChecked(on)
        if on and self.b.session_state not in ("ready", "starting"):
            ok, why = self.b.availability()
            if ok:
                self.b.start_session(headless=True)    # inside Arnold: no separate window
            else:
                self.live_view.set_message(why)
        self.b.set_live(on and self.isVisible())
        self._refresh_live_head()

    def _refresh_live_head(self) -> None:
        page = self.b.page or {}
        state = self.b.session_state
        if state == "starting":
            self.live_view.set_message("Starting the browser…")
        elif state != "ready":
            self.live_view.clear()
            self.live_view.set_message("The browser is off. Start a task, or press Start browser.")
        self.live_head.setText(" · ".join(x for x in [page.get("title") or "", page.get("url") or ""] if x)[:140])

    def _on_frame(self, event: dict) -> None:
        if self.right_stack.currentIndex() == 1:
            self.live_view.set_frame(event)

    def _on_live_step(self, task_id: str, step: dict) -> None:
        route = ROUTE_NAMES.get(step.get("route", ""), step.get("route", ""))
        ok = "" if step.get("ok", True) else " (failed)"
        self.live_step.setText(f"Step {step.get('n', '?')} · {route}: {step.get('summary', '')}{ok}"[:220])

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if self.right_stack.currentIndex() == 1:
            self.b.set_live(True)

    def hideEvent(self, e) -> None:  # noqa: N802
        self.b.set_live(False)                         # no frames while nobody looks
        super().hideEvent(e)

    def _on_config(self, key: str) -> None:
        if key.startswith("browser."):
            self._load_config()
            self._refresh_models()
        elif key.startswith("reasoning.") or key.startswith("decision."):
            self._refresh_models()

    def _on_headless(self, checked: bool) -> None:
        if self.b.session_state == "ready" and checked != self.b.session_mode:
            ok, message = self.b.start_session(headless=checked)  # restarts the session in the new mode
            if not ok:
                QMessageBox.information(self, "Browser", as_text(message))
                self._load_config()  # back to the configured mode
        else:
            self.s.config.set("browser.headless", checked)

    def _refresh_models(self) -> None:
        router = self.router.currentData()
        parts = []
        if router in ("hybrid", "reasoning"):
            try:
                endpoint = resolve(self.s.config, self.s.credentials, self.s.runtime)
                remote = " (remote: page text is sent there)" if endpoint.is_remote else ""
                parts.append(f"System 2: {endpoint.label}{remote}")
            except EndpointUnavailable as exc:
                parts.append(f"System 2 unavailable: {exc.message}")
        if router in ("hybrid", "decision"):
            d = self.s.decision
            if d.state == "ready":
                parts.append(f"System 1: Laya ({d.info.get('device', '?')}) ready")
            else:
                parts.append(f"System 1: {d.state.replace('_', ' ')}"
                             + (" (hybrid tasks escalate to System 2)" if router == "hybrid" else ""))
        domains = ", ".join(self.s.config.get("browser.allowed_domains", [])) or "none"
        parts.append(f"Allowed sites: {domains} (+ sites named in the task)")
        self.models_line.setText("\n".join(parts))

    def _refresh_session(self) -> None:
        state = self.b.session_state
        if hasattr(self, "live_view"):
            self._refresh_live_head()
        ok, why = self.b.availability()
        labels = {"off": ("Off", "idle"), "starting": ("Starting…", "busy"), "stopping": ("Stopping…", "busy"),
                  "failed": ("Failed", "bad"),
                  "ready": ("Ready · headless" if self.b.session_mode else "Ready · visible window", "ok")}
        self.session_pill.set(*labels.get(state, (state, "idle")))
        self.btn_session.setText("Stop browser" if state in ("ready", "starting") else "Start browser")
        self.btn_session.setProperty("variant", "danger" if state in ("ready", "starting") else "primary")
        self.btn_session.style().unpolish(self.btn_session)
        self.btn_session.style().polish(self.btn_session)
        self.btn_session.setEnabled(ok and state != "stopping")
        if not ok:
            self.session_detail.setText(why)
        elif state == "failed":
            self.session_detail.setText(self.b.error)
        elif state == "ready":
            info = self.b.session_info
            self.session_detail.setText(f"Isolated Arnold-only profile (deleted when the session stops) · started in "
                                        f"{info.get('start_s')} s · typed actions only: "
                                        f"{', '.join(info.get('tools') or [])}")
        else:
            self.session_detail.setText("Uses Playwright's Chromium with a fresh, isolated profile. Your own browser, "
                                        "cookies and logins are never used.")
        if state != "ready":
            self.page_title.setText("No page" if state != "starting" else "Starting…")
            self.page_url.setText("")
        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        running = bool(self.b.running_task)
        self.btn_stop.setEnabled(running)
        self.btn_run.setEnabled(not running and self.b.availability()[0])

    def _toggle_session(self) -> None:
        if self.b.session_state in ("ready", "starting"):
            self.b.stop_session()
        else:
            ok, message = self.b.start_session(headless=self.headless.isChecked())
            if not ok:
                QMessageBox.warning(self, "Browser", as_text(message))

    def _on_page(self, page: dict) -> None:
        self.page_title.setText(page.get("title") or "(untitled)")
        self.page_url.setText(page.get("url") or "")
        self._refresh_live_head()

    def _navigate(self) -> None:
        ok, message = self.b.navigate(self.nav_url.text())
        if not ok:
            QMessageBox.information(self, "Open URL", as_text(message))

    # -- tasks ----------------------------------------------------------------------------
    def _run(self) -> None:
        goal = self.goal.toPlainText().strip()
        if not goal:
            QMessageBox.information(self, "Browser task", "Describe the task first.")
            return
        task = self.b.create_task(goal, self.start_url.text().strip())
        ok, message = self.b.authorize(task["id"])
        if not ok:
            self.s.tasks.update(task["id"], status=T.FAILED, error=message)
            QMessageBox.warning(self, "Browser task", as_text(message))
        else:
            self.goal.clear()
        self.show_task(task["id"])

    def show_task(self, task_id: str) -> None:
        self.task_id = task_id or ""
        self._render_task(self.s.tasks.get(self.task_id) if self.task_id else None)

    def _on_task_changed(self, task_id: str) -> None:
        if self.b.running_task == task_id and self.task_id != task_id:
            self.task_id = task_id
        if task_id == self.task_id:
            self._render_task(self.s.tasks.get(task_id))
        self._refresh_history()
        self._refresh_buttons()

    def _refresh_history(self) -> None:
        current = self.task_id
        self.history.clear()
        for task in self.s.tasks.recent(40):
            goal = task["goal"] if len(task["goal"]) <= 120 else task["goal"][:117] + "…"
            text = f"{goal}\n{STATUS_PILL.get(task['status'], (task['status'],))[0]}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, task["id"])
            item.setToolTip(as_text(task["goal"]))
            self.history.addItem(item)
            if task["id"] == current:
                item.setSelected(True)
        if not self.history.count():
            empty = QListWidgetItem("No tasks yet: the tasks you run here, or authorize in Chat, are listed here.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.history.addItem(empty)

    def _render_task(self, task: Optional[dict]) -> None:
        if task is None:
            self.task_pill.set("No task", "idle")
            self.task_goal.setText("Start a task here, or authorize one proposed in Chat.")
            self.task_meta.setText("")
            self.steps.setRowCount(0)
            self.result_text.setText("")
            self.result_metrics.setText("")
            return
        text, state = STATUS_PILL.get(task["status"], (task["status"], "idle"))
        self.task_pill.set(text, state)
        origin = "from Chat" if task.get("origin") == "chat" else "from the Browser page"
        self.task_goal.setText(task["goal"])
        meta = [origin]
        if task.get("router"):
            meta.append(f"routing {task['router']}")
        if task.get("mode"):
            meta.append(task["mode"].replace("_", "-"))
        if task.get("reasoning_label"):
            meta.append(f"System 2: {task['reasoning_label']}")
        if task.get("system1"):
            meta.append(f"System 1: {task['system1']}")
        if task.get("allowed_domains"):
            meta.append("sites: " + ", ".join(task["allowed_domains"][:6]))
        self.task_meta.setText(" · ".join(meta))
        steps = task.get("steps") or []
        self.steps.setRowCount(len(steps))
        for i, step in enumerate(steps):
            result = "ok" if step.get("ok") else (step.get("error") or "failed")
            if step.get("verify"):
                v = step["verify"]
                result = "verified complete" if v.get("satisfied") else f"not done: {v.get('missing', '')}"
            s1 = step.get("system1")
            route = ROUTE_NAMES.get(step.get("route"), step.get("route") or "")
            if s1 and step.get("route") != "decision":
                route += " (S1 abstained)"
            values = [str(step.get("n", "")), route, step.get("summary") or "", result,
                      str(step.get("latency_ms") or "")]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                tip = step.get("reason") or ""
                if s1:
                    tip += f"\nSystem 1: {s1.get('operation')} p={s1.get('operation_probability')} · {s1.get('why')}"
                if step.get("system1_error"):
                    tip += f"\nSystem 1 error: {step['system1_error']}"
                item.setToolTip(as_text(tip.strip()))
                self.steps.setItem(i, col, item)
        if steps:
            self.steps.scrollToBottom()
        if task["status"] == T.SUCCEEDED:
            self.result_title.setText("Result")
            self.result_text.setText(task.get("result") or "(no answer text)")
        elif task["status"] in (T.FAILED, T.CANCELLED, T.REJECTED):
            self.result_title.setText("Did not complete")
            self.result_text.setText(task.get("error") or "")
        else:
            self.result_title.setText("Result")
            self.result_text.setText("Waiting for the task to finish…" if task["status"] in (T.RUNNING, T.AUTHORIZED)
                                     else "")
        m = task.get("metrics") or {}
        if m:
            routes = m.get("routes") or {}
            self.result_metrics.setText(
                f"{m.get('steps')} steps in {m.get('total_s')} s · rules {routes.get('deterministic', 0)}, "
                f"System 1 {routes.get('decision', 0)}, System 2 {routes.get('reasoning', 0)} · "
                f"escalations {m.get('escalations', 0)} · failed actions {m.get('failed_actions', 0)} · "
                f"blocked {m.get('policy_blocks', 0)} · verification {m.get('verification_ms', 0)} ms")
        else:
            self.result_metrics.setText("")

    # -- approvals ---------------------------------------------------------------------------
    def _refresh_approval(self) -> None:
        a = self.b.approval
        if not a:
            self.approval_box.hide()
            return
        action = a.get("action") or {}
        self.approval_text.setText(f"Approval needed: {action.get('summary') or action.get('type')}\n"
                                   f"Why: {a.get('why')}\nNothing happens until you decide "
                                   f"(declined automatically after {int(a.get('expires_s') or 300)} s).")
        self.approval_box.show()
        if a.get("task_id"):
            self.show_task(a["task_id"])

    def _answer(self, approved: bool) -> None:
        if self.b.approval:
            self.b.respond_approval(self.b.approval["request_id"], approved)
