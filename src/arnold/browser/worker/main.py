"""Browser worker entry point: JSON lines on stdin (commands) / stdout (events).

Commands
  {"cmd": "start_session", "headless", "executable_path", "data_dir", "allowed_domains", "allow_loopback"}
  {"cmd": "run_task", "task": {...}}          one task at a time
  {"cmd": "cancel", "task_id"}
  {"cmd": "approve", "request_id", "approved"}
  {"cmd": "navigate", "url"}                  manual navigation (policy-checked)
  {"cmd": "observe"}
  {"cmd": "stop_session"} / {"cmd": "shutdown"}
Events
  ready, session, page, task_started, step, approval_needed, task_finished, log, error
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
import traceback
import uuid
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

for _name, _value in {"ANONYMIZED_TELEMETRY": "false", "BROWSER_USE_CLOUD_SYNC": "false",
                      "BROWSER_USE_VERSION_CHECK": "false", "BROWSER_USE_CLOUD_HINTS": "false",
                      "BROWSER_USE_SETUP_LOGGING": "false", "BROWSER_USE_LOGGING_LEVEL": "warning"}.items():
    os.environ.setdefault(_name, _value)

from arnold.browser.policy import validate_navigation_target  # noqa: E402
from arnold.browser.worker.agent import TaskRunner  # noqa: E402
from arnold.browser.worker.session import BrowserWorkerSession  # noqa: E402

_out_lock = threading.Lock()
APPROVAL_TIMEOUT_S = 300.0


def emit(payload: dict) -> None:
    # ASCII-only JSON: correct whatever encoding stdout has (``-I`` ignores PYTHONIOENCODING).
    line = json.dumps(payload, ensure_ascii=True, default=str)
    with _out_lock:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


def log(message: str, level: str = "info") -> None:
    emit({"event": "log", "level": level, "message": message[:1000]})


class Worker:
    def __init__(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.queue: asyncio.Queue = asyncio.Queue()
        self.session = BrowserWorkerSession(log)
        self.task: asyncio.Task | None = None
        self.task_id = ""
        self.approvals: dict[str, asyncio.Future] = {}
        self.session_cfg: dict = {}
        self.live: asyncio.Task | None = None       # the live view's frame loop (on while the view is open)

    async def _live_loop(self, interval: float) -> None:
        """Frames for Arnold's live view, about one a second, while the view is open. A frame that fails
        (page navigating) is skipped; the loop never touches the page."""
        while True:
            if self.session.running:
                try:
                    frame = await asyncio.wait_for(self.session.frame(), timeout=5)
                    if frame:
                        emit({"event": "frame", "task_id": self.task_id if self.task and not self.task.done()
                              else "", **frame})
                except asyncio.CancelledError:
                    raise
                except Exception:  # noqa: BLE001 - the next frame will do
                    pass
            await asyncio.sleep(interval)

    def _reader(self) -> None:
        for raw in sys.stdin.buffer:
            try:
                message = json.loads(raw.decode("utf-8"))
            except ValueError:
                continue
            self.loop.call_soon_threadsafe(self.queue.put_nowait, message)
        self.loop.call_soon_threadsafe(self.queue.put_nowait, {"cmd": "shutdown"})

    async def approve(self, action: dict, why: str) -> bool:
        """Ask the GUI to approve one consequential action; unanswered requests expire (declined)."""
        request_id = uuid.uuid4().hex[:10]
        future = self.loop.create_future()
        self.approvals[request_id] = future
        emit({"event": "approval_needed", "task_id": self.task_id, "request_id": request_id,
              "action": {k: v for k, v in action.items() if not k.startswith("_")}, "why": why,
              "expires_s": APPROVAL_TIMEOUT_S})
        try:
            return bool(await asyncio.wait_for(future, timeout=APPROVAL_TIMEOUT_S))
        except asyncio.TimeoutError:
            emit({"event": "approval_expired", "task_id": self.task_id, "request_id": request_id})
            return False
        finally:
            self.approvals.pop(request_id, None)

    async def _start_session(self, message: dict) -> str:
        """Start (or start again) the browser; "" when it is ready, else what went wrong."""
        if self.session.running:
            await self.session.stop()
        self.session_cfg = message
        emit({"event": "session", "state": "starting", "headless": bool(message.get("headless", True))})
        try:
            info = await self.session.start(bool(message.get("headless", True)), message.get("executable_path", ""),
                                            message.get("data_dir", ""), message.get("allowed_domains") or [],
                                            bool(message.get("allow_loopback")))
        except Exception as exc:  # noqa: BLE001
            await self.session.stop()
            detail = f"{type(exc).__name__}: {exc}"[:600]
            emit({"event": "session", "state": "failed", "detail": detail})
            return detail
        emit({"event": "session", "state": "ready", "headless": self.session.headless, **info})
        return ""

    async def _run_task(self, task: dict) -> None:
        self.task_id = task["id"]
        if not await self.session.alive():
            # its window was closed or it crashed since the last task: the task used to fail at once with
            # browser-use's "Expected at least one handler to return a non-None result"
            log("the browser had stopped (window closed or crashed); starting it again", "warning")
            problem = await self._start_session(dict(self.session_cfg))
            if problem:
                emit({"event": "task_finished", "task_id": task["id"], "status": "failed", "answer": "", "metrics": {},
                      "error": f"The browser had stopped and could not be started again: {problem}"[:500]})
                self.task_id = ""
                return
        session_allowed = (list(self.session.allowed), self.session.allow_loopback)
        self.session.set_allowed(task.get("allowed_domains") or [], bool(task.get("allow_loopback")))
        emit({"event": "task_started", "task_id": task["id"]})
        runner = TaskRunner(self.session, task, emit, self.approve)
        try:
            result = await runner.run()
        except asyncio.CancelledError:
            result = runner.result("cancelled", "", "Stopped by the user.")
        except Exception as exc:  # noqa: BLE001
            result = runner.result("failed", "", f"{type(exc).__name__}: {exc}"[:500])
        finally:
            if self.session.running:
                self.session.set_allowed(*session_allowed)
        emit({"event": "task_finished", "task_id": task["id"], **result})
        self.task_id = ""

    async def handle(self, message: dict) -> bool:
        cmd = message.get("cmd")
        if cmd == "start_session":
            await self._start_session(message)
        elif cmd == "stop_session":
            await self._cancel_task()
            await self.session.stop()
            emit({"event": "session", "state": "stopped"})
        elif cmd == "run_task":
            task = message.get("task") or {}
            if not self.session.running:
                emit({"event": "task_finished", "task_id": task.get("id"), "status": "failed",
                      "error": "The browser session is not running.", "answer": "", "metrics": {}})
            elif self.task is not None and not self.task.done():
                emit({"event": "task_finished", "task_id": task.get("id"), "status": "failed",
                      "error": "Another browser task is already running.", "answer": "", "metrics": {}})
            else:
                self.task = asyncio.create_task(self._run_task(task))
        elif cmd == "live":
            on = bool(message.get("on"))
            if self.live is not None:
                self.live.cancel()
                self.live = None
            if on:
                interval = max(0.4, min(3.0, float(message.get("interval") or 0.9)))
                self.live = asyncio.create_task(self._live_loop(interval))
        elif cmd == "cancel":
            await self._cancel_task()
        elif cmd == "approve":
            future = self.approvals.get(message.get("request_id", ""))
            if future is not None and not future.done():
                future.set_result(bool(message.get("approved")))
        elif cmd == "navigate":
            ok, why = validate_navigation_target(message.get("url", ""), self.session.allowed,
                                                 self.session.allow_loopback)
            if not ok:
                emit({"event": "error", "message": f"Navigation blocked: {why}"})
            elif not self.session.running or (self.task is not None and not self.task.done()):
                emit({"event": "error", "message": "Start the session (and wait for running tasks) first."})
            else:
                result = await self.session.execute({"type": "navigate", "url": message["url"]}, 30)
                obs = await self.session.observe()
                emit({"event": "page", "url": obs["url"], "title": obs["title"],
                      "candidates": len(obs["candidates"]), "ok": result["ok"], "error": result["error"]})
        elif cmd == "observe":
            if self.session.running and (self.task is None or self.task.done()):
                obs = await self.session.observe()
                emit({"event": "page", "url": obs["url"], "title": obs["title"], "candidates": len(obs["candidates"]),
                      "observation": {k: obs[k] for k in ("url", "title", "candidates", "observe_ms")}})
        elif cmd == "shutdown":
            if self.live is not None:
                self.live.cancel()
            await self._cancel_task()
            await self.session.stop()
            emit({"event": "session", "state": "stopped"})
            return False
        return True

    async def _cancel_task(self) -> None:
        if self.task is not None and not self.task.done():
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass

    async def run(self) -> None:
        threading.Thread(target=self._reader, daemon=True).start()
        emit({"event": "ready", "pid": os.getpid()})
        while True:
            message = await self.queue.get()
            try:
                if not await self.handle(message):
                    break
            except Exception as exc:  # noqa: BLE001
                emit({"event": "error", "message": f"{type(exc).__name__}: {exc}"[:600],
                      "trace": traceback.format_exc()[-1500:]})


async def _main() -> None:
    await Worker().run()


if __name__ == "__main__":
    import logging

    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    code = 0
    try:
        asyncio.run(_main())
    except BaseException:  # noqa: BLE001 - reported on stderr, exit code says it failed
        traceback.print_exc()
        code = 1
    sys.stdout.flush()
    sys.stderr.flush()
    # The stdin reader thread is blocked in a read; skip interpreter finalization, which
    # would otherwise abort on the locked stdin buffer. The browser is already closed.
    os._exit(code)
