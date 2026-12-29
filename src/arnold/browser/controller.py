"""Owner of the browser worker process and of browser task execution (GUI side).

* starts ``browser/worker/main.py`` inside the isolated ``venv-browser``
  interpreter (browser-use 0.13.14 + Playwright's Chromium) and talks JSON
  lines to it; exactly one worker, one browser session, one running task;
* a task runs only after the user authorized it (Chat card or Browser page);
  authorization resolves the reasoning endpoint *now*, with the same rules as
  Chat (no silent fallback), and refuses to send page content to a remote API
  unless the user allowed that in Settings;
* step events, approvals and the final outcome are written to the shared
  :class:`~arnold.core.tasks.TaskStore`, which Chat observes.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, Signal

from ..core import tasks as T
from ..core.childproc import JsonLineProcess
from ..core.paths import browser_data_dir, playwright_chromium, venv_python
from ..core.qtlife import retire
from ..llm import remote
from ..llm.endpoints import EndpointUnavailable, resolve
from .policy import is_private_network, normalize_url, validate_navigation_target
from .worker.rules import goal_urls

log = logging.getLogger(__name__)

WORKER_MAIN = Path(__file__).resolve().parent / "worker" / "main.py"
WORKER_ENV = {
    "ANONYMIZED_TELEMETRY": "false", "BROWSER_USE_CLOUD_SYNC": "false", "BROWSER_USE_VERSION_CHECK": "false",
    "BROWSER_USE_CLOUD_HINTS": "false", "BROWSER_USE_SETUP_LOGGING": "false",
    "BROWSER_USE_LOGGING_LEVEL": "warning",
}
ROUTERS_NEEDING_REASONING = ("hybrid", "reasoning")


def task_allowed_domains(goal: str, start_url: str, configured: list[str]) -> list[str]:
    """The configured allowlist plus the public hosts the user named in this task."""
    hosts = {d.strip().lower() for d in configured if d.strip()}
    for url in [normalize_url(start_url)] + goal_urls(goal):
        try:
            host = (urlsplit(url).hostname or "").lower()
        except ValueError:
            host = ""
        if host and not is_private_network(host):
            hosts.add(host)
    return sorted(hosts)


class BrowserController(QObject):
    session_changed = Signal(str)       # off | starting | ready | stopping | failed
    page_changed = Signal(dict)
    step = Signal(str, dict)            # task id, step event
    approval_changed = Signal()         # self.approval set or cleared
    task_started = Signal(str)
    task_finished = Signal(str, dict)
    log_line = Signal(str)
    frame = Signal(dict)                # live view: {"jpeg" (base64), "width", "height", "boxes", "focus"}

    def __init__(self, services, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s = services
        self._proc: Optional[JsonLineProcess] = None
        self.session_state = "off"
        self.session_info: dict = {}
        self.error = ""
        self.session_mode: Optional[bool] = None   # headless flag of the running session (None: no session)
        self.page: dict = {}
        self.running_task = ""
        self._queued_task = ""
        self._payloads: dict[str, dict] = {}
        self.approval: Optional[dict] = None
        self._log: list[str] = []
        self._shutting_down = False
        self.live = False                   # the live view is open: the worker streams frames

    def set_live(self, on: bool) -> None:
        """Frames for the live view while it is open (about one a second); nothing otherwise."""
        self.live = bool(on)
        if self._proc is not None:
            self._send({"cmd": "live", "on": self.live, "interval": 0.9})

    @property
    def headless(self) -> bool:
        """Mode for the next session. The config is the only source of truth (Settings and the
        Browser page both edit it); a cached copy here once let a 'headless' setting open a window."""
        return bool(self.s.config.get("browser.headless", False))

    # -- availability -----------------------------------------------------------------
    def worker_python(self) -> Path:
        return venv_python("venv-browser")

    def chromium(self) -> Optional[Path]:
        configured = self.s.config.get("browser.executable_path", "")
        if configured:
            return Path(configured) if Path(configured).is_file() else None
        return playwright_chromium()

    def availability(self) -> tuple[bool, str]:
        if not self.worker_python().is_file():
            return False, "The browser runtime is not installed. Run: python scripts/setup_runtimes.py --browser"
        if self.chromium() is None:
            return False, ("Playwright's Chromium was not found. Run: python scripts/setup_runtimes.py --browser "
                           "(Arnold never drives your own browser profile).")
        return True, ""

    def log_text(self) -> str:
        return "\n".join(self._log[-300:])

    def _append_log(self, line: str) -> None:
        self._log.append(line)
        del self._log[:-600]
        self.log_line.emit(line)

    def _set_session(self, state: str, error: str = "") -> None:
        self.error = error
        self.session_state = state
        if state in ("off", "failed"):
            self.session_mode = None
        self.session_changed.emit(state)

    # -- worker process ---------------------------------------------------------------------
    def _ensure_worker(self) -> bool:
        if self._proc is not None and self._proc.is_running():
            return True
        ok, message = self.availability()
        if not ok:
            self._set_session("failed", message)
            return False
        env = dict(WORKER_ENV)
        env["BROWSER_USE_CONFIG_DIR"] = str(browser_data_dir() / "browser-use-config")
        proc = JsonLineProcess(str(self.worker_python()), ["-I", str(WORKER_MAIN)], extra_env=env, parent=self)
        proc.event.connect(self._on_event)
        proc.text.connect(self._append_log)
        proc.exited.connect(self._on_exit)
        self._proc = proc
        proc.start()
        return True

    def _send(self, payload: dict) -> bool:
        return self._proc is not None and self._proc.write(payload)

    # -- session ------------------------------------------------------------------------------
    def start_session(self, headless: Optional[bool] = None) -> tuple[bool, str]:
        """Start (or restart in the other mode) the session; ``None`` uses the configured mode."""
        wanted = self.headless if headless is None else bool(headless)
        if self.session_state in ("starting", "ready"):
            if self.session_mode == wanted:
                return True, "The browser session is already running."
            if self.running_task:
                return False, "Stop the running task before switching between visible and headless."
        if wanted != self.headless:
            self.s.config.set("browser.headless", wanted)
        if not self._ensure_worker():
            return False, self.error
        self.session_mode = wanted
        self._set_session("starting")
        self._send({"cmd": "start_session", "headless": wanted, "executable_path": str(self.chromium()),
                    "data_dir": str(browser_data_dir()),
                    "allowed_domains": self.s.config.get("browser.allowed_domains", []),
                    "allow_loopback": bool(self.s.config.get("browser.allow_loopback", False))})
        return True, "Starting the browser…"

    def stop_session(self) -> None:
        if self._proc is None:
            return
        self._queued_task = ""
        if self.running_task:
            self.cancel_task()
        self._set_session("stopping")
        self._send({"cmd": "stop_session"})

    def navigate(self, url: str) -> tuple[bool, str]:
        url = (url or "").strip()
        if url and "://" not in url:
            url = "https://" + url
        ok, why = validate_navigation_target(url, self.s.config.get("browser.allowed_domains", []),
                                             bool(self.s.config.get("browser.allow_loopback", False)))
        if not ok:
            return False, why
        if self.session_state != "ready":
            return False, "Start the browser session first."
        if self.running_task:
            return False, "A task is running."
        self._send({"cmd": "navigate", "url": url})
        return True, ""

    # -- tasks ------------------------------------------------------------------------------------
    def create_task(self, goal: str, start_url: str = "") -> Optional[dict]:
        goal = (goal or "").strip()
        if not goal:
            return None
        return self.s.tasks.create(goal, origin="browser", start_url=normalize_url(start_url))

    def build_payload(self, task: dict) -> dict:
        """Everything the worker needs for one task. Raises EndpointUnavailable."""
        cfg = self.s.config
        router = cfg.get("browser.router", "hybrid")
        reasoning = None
        if router in ROUTERS_NEEDING_REASONING:
            endpoint = resolve(cfg, self.s.credentials, self.s.runtime)
            if endpoint.is_remote and not cfg.get("browser.allow_remote_page_content", False):
                raise EndpointUnavailable(
                    f"Browser tasks send page content to the reasoning model, and {endpoint.label} is a remote "
                    "API. Allow that in Settings → Browser, or load a local model.", "remote_page_content")
            extra, room = ({}, 0) if endpoint.kind == "local" else remote.fields(endpoint.url, endpoint.model, "low", "", endpoint.context_tokens)
            reasoning = {"extra": extra, "room": room, "url": endpoint.url, "model": endpoint.model, "headers": dict(endpoint.headers),
                         "kind": endpoint.kind, "timeout_s": 120 if endpoint.kind == "local" else 90,
                         "label": endpoint.label}
        decision = self.s.decision.endpoint() if router in ("hybrid", "decision") else None
        if router == "decision" and decision is None:
            raise EndpointUnavailable("The 'decision' router needs the decision model (System 1) to be running. "
                                      "Start it in Settings → Decision model.", "decision_not_ready")
        goal = task["goal"]
        if task.get("context"):
            goal = f"{goal}\n(Context the user approved: {task['context'][:600]})"
        return {
            "id": task["id"], "goal": goal, "start_url": task.get("start_url", ""),
            "mode": cfg.get("browser.mode", "read_only"), "router": router,
            "allowed_domains": task_allowed_domains(task["goal"], task.get("start_url", ""),
                                                    cfg.get("browser.allowed_domains", [])),
            "allow_loopback": bool(cfg.get("browser.allow_loopback", False)),
            "max_steps": int(cfg.get("browser.max_steps", 20)),
            "timeout_s": int(cfg.get("browser.task_timeout_s", 300)),
            "action_timeout_s": int(cfg.get("browser.action_timeout_s", 20)),
            "reasoning": reasoning, "decision": decision,
        }

    def authorize(self, task_id: str) -> tuple[bool, str]:
        task = self.s.tasks.get(task_id)
        if task is None:
            return False, "Unknown task."
        if task["status"] != T.PROPOSED:
            return False, f"This task is already {task['status']}."
        if self.running_task or self._queued_task:
            return False, "Another browser task is running. Stop it or wait for it to finish."
        try:
            payload = self.build_payload(task)
        except EndpointUnavailable as exc:
            return False, exc.message
        self._payloads[task_id] = payload
        reasoning = payload["reasoning"]
        self.s.tasks.update(task_id, status=T.AUTHORIZED, router=payload["router"], mode=payload["mode"],
                            allowed_domains=payload["allowed_domains"],
                            reasoning_label=reasoning["label"] if reasoning else "none",
                            system1="running" if payload["decision"] else "not running")
        self._queued_task = task_id
        if self.session_state == "ready":
            self._run_queued()
        elif self.session_state not in ("starting",):
            ok, message = self.start_session()
            if not ok:
                self._queued_task = ""
                self._payloads.pop(task_id, None)
                self.s.tasks.update(task_id, status=T.FAILED, error=message)
                return False, message
        return True, "Authorized."

    def reject(self, task_id: str) -> None:
        task = self.s.tasks.get(task_id)
        if task and task["status"] == T.PROPOSED:
            self.s.tasks.update(task_id, status=T.REJECTED)

    def _run_queued(self) -> None:
        task_id, self._queued_task = self._queued_task, ""
        payload = self._payloads.pop(task_id, None)
        if not task_id or payload is None:
            return
        self.running_task = task_id
        self.s.tasks.update(task_id, status=T.RUNNING, started=time.time())
        self._send({"cmd": "run_task", "task": payload})

    def cancel_task(self) -> None:
        if self._queued_task:
            task_id, self._queued_task = self._queued_task, ""
            self._payloads.pop(task_id, None)
            self.s.tasks.update(task_id, status=T.CANCELLED, error="Stopped before it started.")
        if self.running_task:
            self._send({"cmd": "cancel", "task_id": self.running_task})

    def respond_approval(self, request_id: str, approved: bool) -> None:
        if self.approval and self.approval.get("request_id") == request_id:
            self._send({"cmd": "approve", "request_id": request_id, "approved": bool(approved)})
            task_id = self.approval.get("task_id", "")
            self.s.tasks.append_step(task_id, {"n": "-", "route": "user", "summary":
                                               ("approved: " if approved else "declined: ")
                                               + str(self.approval.get("action", {}).get("summary", "")),
                                               "ok": bool(approved)})
            self.approval = None
            self.approval_changed.emit()

    # -- events ----------------------------------------------------------------------------------
    def _on_event(self, event: dict) -> None:
        kind = event.get("event")
        if kind == "session":
            state = event.get("state")
            if state == "ready":
                self.session_info = {k: event.get(k) for k in ("start_s", "headless", "tools")}
                self.session_mode = bool(event.get("headless"))   # what the worker actually started
                self._set_session("ready")
                self._append_log(f"browser session ready in {event.get('start_s')} s "
                                 f"({'headless' if event.get('headless') else 'visible'})")
                if self._queued_task:
                    self._run_queued()
            elif state == "failed":
                self._set_session("failed", event.get("detail", "The browser could not start."))
                self._append_log(f"session failed: {self.error}")
                if self._queued_task:
                    task_id, self._queued_task = self._queued_task, ""
                    self._payloads.pop(task_id, None)
                    self.s.tasks.update(task_id, status=T.FAILED, error=f"Browser did not start: {self.error}")
            elif state == "stopped":
                self.page = {}
                self._set_session("off")
            elif state == "starting":
                self._set_session("starting")
        elif kind == "page":
            self.page = {k: event.get(k) for k in ("url", "title", "candidates")}
            self.page_changed.emit(dict(self.page))
        elif kind == "task_started":
            self.task_started.emit(event.get("task_id", ""))
        elif kind == "step":
            task_id = event.get("task_id", "")
            compact = {k: event.get(k) for k in ("n", "route", "summary", "ok", "error", "latency_ms", "url",
                                                  "reason", "page_changed", "verify")}
            info = event.get("info") or {}
            if info.get("system1"):
                compact["system1"] = {k: info["system1"].get(k) for k in ("operation", "operation_probability",
                                                                          "target_probability", "why", "rtt_ms")}
            if info.get("system1_error"):
                compact["system1_error"] = info["system1_error"]
            self.s.tasks.append_step(task_id, compact)
            self.step.emit(task_id, compact)
        elif kind == "approval_needed":
            self.approval = {k: event.get(k) for k in ("task_id", "request_id", "action", "why", "expires_s")}
            self.approval_changed.emit()
        elif kind == "approval_expired":
            if self.approval and self.approval.get("request_id") == event.get("request_id"):
                self.approval = None
                self.approval_changed.emit()
        elif kind == "task_finished":
            self._finish_task(event.get("task_id", ""), event)
        elif kind == "error":
            self._append_log(f"worker: {event.get('message')}")
            if event.get("trace"):
                self._append_log(event["trace"])
        elif kind == "log":
            self._append_log(f"[{event.get('level', 'info')}] {event.get('message', '')}")
        elif kind == "ready":
            self._append_log(f"browser worker started (pid {event.get('pid')})")
            if self.live:
                self._send({"cmd": "live", "on": True, "interval": 0.9})
        elif kind == "frame":
            if self.live:
                self.frame.emit({k: event.get(k) for k in ("jpeg", "width", "height", "boxes", "focus", "task_id")})

    def _finish_task(self, task_id: str, event: dict) -> None:
        status = {"succeeded": T.SUCCEEDED, "cancelled": T.CANCELLED}.get(event.get("status"), T.FAILED)
        if self.running_task == task_id:      # first: whoever hears of the new status sees no task running
            self.running_task = ""
        self.s.tasks.update(task_id, status=status, result=event.get("answer", "") or "",
                            error=event.get("error", "") or "", metrics=event.get("metrics") or {},
                            finished=time.time())
        if self.approval and self.approval.get("task_id") == task_id:
            self.approval = None
            self.approval_changed.emit()
        self.task_finished.emit(task_id, event)

    def _on_exit(self, code: int, tail: str) -> None:
        proc, self._proc = self._proc, None
        if proc is not None:
            retire(proc)
        for task_id in (self.running_task, self._queued_task):
            if task_id:
                self.s.tasks.update(task_id, status=T.FAILED,
                                    error=f"The browser worker stopped unexpectedly (exit {code}).")
        self.running_task = self._queued_task = ""
        self._payloads.clear()
        if self.approval:
            self.approval = None
            self.approval_changed.emit()
        self.page = {}
        if self._shutting_down or code == 0:
            self._set_session("off")
        else:
            detail = tail.strip().splitlines()[-1] if tail.strip() else f"exit code {code}"
            self._append_log(f"browser worker exited: {detail}")
            self._set_session("failed", f"The browser worker stopped: {detail}")

    def shutdown(self) -> None:
        self._shutting_down = True
        if self._proc is None:
            return
        self._send({"cmd": "shutdown"})
        self._proc.close_stdin()
        if not self._proc.wait(8000):
            self._proc.kill()
            self._proc.wait(3000)
