"""Scripted GUI acceptance: drives the real widgets/handlers of Arnold's main window (offscreen).

    python scripts/gui_acceptance.py main      then      python scripts/gui_acceptance.py reopen

phase "main":   load model A from the chat selector -> 2 turns (memory) -> Stop -> switch to model B
                -> turn (history kept) -> switch back -> Settings: decision Start + Test ->
                Chat "Run as browser task" -> Authorize -> result back in Chat -> close (children gone)
phase "reopen": same data dir, Hugging Face unreachable (HF_ENDPOINT -> closed port): history restored,
                library present, Load -> chat works locally, Discover search fails honestly (no samples).

USER-TRIGGERED: real inference with two GGUF models already in the Hugging Face cache (found by
file name, see --model-a/--model-b), the real decision model and the real browser worker. Uses a
temporary data dir (the HF cache is only read) and a fake credential store; results and screenshots
go to benchmarks/runs/acceptance/ (Git-ignored).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("phase", choices=["main", "reopen"])
ap.add_argument("--model-a", default="Qwen3-4B-Instruct-2507-Q4_K_M", help="file-name fragment of model A")
ap.add_argument("--model-b", default="qwen2-7b-instruct-q3_k_m", help="file-name fragment of model B")
ARGS = ap.parse_args()
PHASE = ARGS.phase
SCR = ROOT / "benchmarks" / "runs" / "acceptance"
DATA = Path(tempfile.gettempdir()) / "arnold-acceptance-data"
SHOTS = SCR / "shots"
if PHASE == "main" and DATA.exists():
    shutil.rmtree(DATA)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["ARNOLD_DATA_DIR"] = str(DATA)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARNOLD_AUDIO_OUTPUT", "fake")      # replies may be voiced; never play them here
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
if PHASE == "reopen":
    os.environ["HF_ENDPOINT"] = "http://127.0.0.1:9"   # nothing listens there: Hugging Face is "down"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

from PySide6.QtCore import QEventLoop  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

app = QApplication(sys.argv)
from arnold.core.credentials import CredentialStore  # noqa: E402
from arnold.services import Services  # noqa: E402
from arnold.ui import theme  # noqa: E402
from arnold.ui.main_window import MainWindow  # noqa: E402


class FakeKeyring:  # no API keys are involved; keeps the real credential store untouched
    def __init__(self):
        self.d = {}

    def get_password(self, s, n):
        return self.d.get((s, n))

    def set_password(self, s, n, v):
        self.d[(s, n)] = v

    def delete_password(self, s, n):
        self.d.pop((s, n), None)


report = {"phase": PHASE, "checks": [], "timings": {}}


def check(name, ok, detail=""):
    report["checks"].append({"check": name, "ok": bool(ok), "detail": str(detail)[:600]})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {str(detail)[:300]}" if detail else ""), flush=True)


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents(QEventLoop.AllEvents, 50)
        time.sleep(0.01)


def wait_until(pred, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents(QEventLoop.AllEvents, 50)
        if pred():
            return True
        time.sleep(0.02)
    return False


def shot(name):
    win.grab().save(str(SHOTS / f"{PHASE}-{name}.png"))


def descendants():
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name | "
                          "ConvertTo-Json -Compress"], capture_output=True, text=True).stdout
    procs = json.loads(out)
    kids, frontier = [], {os.getpid()}
    while frontier:
        nxt = {p["ProcessId"] for p in procs if p["ParentProcessId"] in frontier} - {k["ProcessId"] for k in kids}
        kids += [p for p in procs if p["ProcessId"] in nxt]
        frontier = nxt
    return [(k["ProcessId"], k["Name"]) for k in kids if k["Name"].lower() not in ("conhost.exe", "powershell.exe")]


def entry_key(fragment):
    for e in services.registry.entries():
        if fragment.lower() in (e.get("filename") or "").lower() and not e.get("missing"):
            return e["key"]
    return None


def select_model(key):
    sel = win.chat.selector
    for i in range(sel.count()):
        if sel.itemData(i) == ("local", key):
            sel.setCurrentIndex(i)
            sel.activated.emit(i)  # exactly what a user's pick in the combo emits
            return True
    return False


def wait_ready(timeout=180):
    t0 = time.monotonic()
    ok = wait_until(lambda: services.runtime.state in ("ready", "failed"), timeout) and services.runtime.state == "ready"
    return ok, round(time.monotonic() - t0, 2)


def chat_turn(text, timeout=240, stop_after_chars=None):
    win.chat.input.setPlainText(text)
    win.chat.btn_send.click()
    conv = services.chat.conversation
    if not wait_until(lambda: services.chat.busy, 10):
        return conv.messages[-1] if conv.messages else {}
    assistant_id = services.chat._assistant_id
    if stop_after_chars:
        wait_until(lambda: len((conv.find(assistant_id) or {}).get("content", "")) >= stop_after_chars, timeout)
        win.chat.btn_stop.click()
    wait_until(lambda: not services.chat.busy, timeout)
    pump(0.3)
    return conv.find(assistant_id) or {}


theme.apply(app)
services = Services(credentials=CredentialStore(backend=FakeKeyring()))
scan_done = []
services.library_scan_finished.connect(lambda n: scan_done.append(n))
services.start(scan_cache=True)
win = MainWindow(services)
win.resize(1280, 820)
win.show()
win.show_page("chat")          # the chat pane opens beside Arnold's stage
wait_until(lambda: scan_done, 60)
pump(1.0)

if PHASE == "main":
    cfg = services.config
    cfg.set("browser.allow_loopback", True)   # the fixture site runs on 127.0.0.1
    cfg.set("browser.headless", True)
    cfg.set("browser.router", "hybrid")
    q3, q2 = entry_key(ARGS.model_a), entry_key(ARGS.model_b)
    check("HF cache scan registered both chat models", q3 and q2, f"entries={len(services.registry.entries())}")

    # 1. load from the chat selector
    check("selector offers Qwen3-4B", select_model(q3))
    ok, secs = wait_ready()
    report["timings"]["qwen3_4b_load_s"] = services.runtime.load_seconds
    check("Qwen3-4B ready", ok, f"wall {secs}s, server {services.runtime.load_seconds}s, n_ctx {services.runtime.n_ctx}, "
                                f"{services.runtime.load_info}")
    pump(0.3)
    check("chat status shows where the model runs", "layers on GPU" in win.chat.status_detail.text(),
          win.chat.status_detail.text())
    shot("chat-ready")

    # 2. multi-turn chat with real local inference
    m1 = chat_turn("My favourite colour is teal. Acknowledge that in one short sentence.")
    check("turn 1 answered", m1.get("status") == "ok" and m1.get("content"), m1)
    m2 = chat_turn("What is my favourite colour? Answer with one word.")
    check("turn 2 uses the conversation (teal)", m2.get("status") == "ok" and "teal" in m2.get("content", "").lower(), m2)
    report["timings"]["turn2"] = {k: m2.get(k) for k in ("first_token_s", "elapsed_s", "tokens_per_s", "backend")}

    # 3. stop mid-stream
    m3 = chat_turn("Write a long story (at least 800 words) about a lighthouse keeper.", stop_after_chars=40)
    check("Stop ends the stream with a partial answer", m3.get("status") == "stopped" and m3.get("content"),
          {k: m3.get(k) for k in ("status", "elapsed_s")} | {"chars": len(m3.get("content", ""))})
    check("Send is usable again after Stop", win.chat.btn_send.isVisible() or not win.chat.btn_stop.isVisible())
    shot("chat-stopped")

    # 4. switch model; history must survive the switch
    check("selector offers Qwen2-7B", select_model(q2))
    ok, secs = wait_ready()
    report["timings"]["qwen2_7b_load_s"] = services.runtime.load_seconds
    check("switched to Qwen2-7B", ok and ARGS.model_b.lower() in (services.runtime.model or {}).get("filename", "").lower(),
          f"wall {secs}s, server {services.runtime.load_seconds}s")
    m4 = chat_turn("Remind me: what is my favourite colour? One word.")
    check("history kept across the model switch (teal)", m4.get("status") == "ok" and
          "teal" in m4.get("content", "").lower(), m4)
    check("answer is labelled with the new backend", ARGS.model_b.lower() in (m4.get("backend") or "").lower(), m4.get("backend"))

    # 5. back to Qwen3-4B for the browser task
    select_model(q3)
    ok, secs = wait_ready()
    check("switched back to Qwen3-4B", ok, f"wall {secs}s")

    # 6. decision model from Settings: Start, then Test decision
    win.show_page("settings")
    win.settings.show_section("Decision model")
    tested = []
    services.decision.test_finished.connect(lambda r: tested.append(r))
    win.settings.d_start.click()
    t0 = time.monotonic()
    ok = wait_until(lambda: services.decision.state in ("ready", "failed"), 240) and services.decision.state == "ready"
    report["timings"]["decision_start_s"] = round(time.monotonic() - t0, 2)
    check("decision model ready", ok, f"{services.decision.info} {services.decision.error}")
    from PySide6.QtWidgets import QCheckBox
    enable = next(b for b in win.settings.findChildren(QCheckBox) if b.text() == "Enable the decision model")
    check("Settings checkbox follows the config (enabled by Start)", enable.isChecked())
    win.settings.d_test.click()
    wait_until(lambda: tested, 30)
    res = tested[0] if tested else {}
    check("Test decision picks 'API reference'", res.get("ok") and res.get("matches_expected"),
          {k: res.get(k) for k in ("operation", "operation_probability", "target_probability", "latency_ms", "rtt_ms")}
          | {"label": (res.get("action") or {}).get("label")})
    pump(0.5)
    shot("settings-decision")

    # 7. browser task proposed in Chat, authorized in Chat, result back in Chat
    from site_server import serve
    server, base = serve()
    win.show_page("chat")
    goal = (f"Open {base}/index.html and find out which port the server listens on by default "
            "(it is on the Configuration page).")
    win.chat.input.setPlainText(goal)
    win.chat.btn_browse.click()
    pump(0.5)
    conv = services.chat.conversation
    card = next((m for m in reversed(conv.messages) if m.get("role") == "task"), None)
    check("Chat created a proposed task card with a plan", card and card.get("status") == "proposed" and card.get("plan"),
          card and card.get("plan"))
    shot("chat-task-proposed")
    task_id = card["task_id"]
    bubble = win.chat._bubbles[card["id"]]
    auth = next(b for b in bubble.findChildren(QPushButton) if b.text() == "Authorize and run")
    auth.click()
    pump(0.5)
    check("authorizing switches to the Browser page", win.stack.currentWidget() is win.browser)
    t0 = time.monotonic()
    done = wait_until(lambda: (services.tasks.get(task_id) or {}).get("status") in
                      ("succeeded", "failed", "cancelled"), 300)
    task = services.tasks.get(task_id) or {}
    report["timings"]["browser_task_s"] = round(time.monotonic() - t0, 2)
    report["browser_task"] = {k: task.get(k) for k in ("status", "result", "error", "router", "allowed_domains",
                                                       "reasoning_label", "system1", "metrics")}
    report["browser_steps"] = [{k: s.get(k) for k in ("n", "route", "summary", "ok", "latency_ms", "error")}
                               for s in task.get("steps", [])]
    check("browser task succeeded with the port", done and task.get("status") == "succeeded" and
          "8765" in (task.get("result") or ""), {k: task.get(k) for k in ("status", "result", "error")})
    pump(1.0)
    check("session honoured the headless setting made after start-up",
          services.browser.session_mode is True and "headless" in win.browser.session_pill.text(),
          f"mode={services.browser.session_mode} pill={win.browser.session_pill.text()}")
    shot("browser-task-done")
    win.show_page("chat")
    pump(0.5)
    back = [m for m in conv.messages if m.get("role") == "assistant" and m.get("task_id") == task_id]
    check("the result came back into the Chat", back and "8765" in back[0].get("content", ""), back and back[0]["content"])
    shot("chat-task-result")
    server.shutdown()
else:
    conv = services.chat.conversation
    check("previous conversation restored after restart",
          any("teal" in m.get("content", "").lower() for m in conv.messages), f"{len(conv.messages)} messages")
    check("library restored without network", entry_key(ARGS.model_a) is not None,
          [e.get("filename") for e in services.registry.entries()])
    check("the last local model starts loading by itself (general.autoload_model)",
          services.runtime.state in ("starting", "loading", "ready"), services.runtime.state)
    shot("reopen-start")
    ok, secs = wait_ready()
    check("model loads with Hugging Face unreachable", ok, f"wall {secs}s, {services.runtime.load_seconds}s")
    m = chat_turn("Without any preamble: what is my favourite colour? One word.")
    check("local chat works offline and remembers the earlier conversation",
          m.get("status") == "ok" and "teal" in m.get("content", "").lower(), m)
    win.show_page("models")
    results = []
    services.hub.search_finished.connect(lambda seq, p: results.append(p))
    win.models.search()
    wait_until(lambda: results, 60)
    pump(0.5)
    payload = results[0] if results else {}
    check("Discover reports the outage instead of showing sample models",
          not payload.get("ok") and win.models.results.count() == 0,
          {"kind": payload.get("kind") or payload.get("error"), "status": win.models.search_status.text(),
           "rows": win.models.results.count()})
    shot("reopen-discover-offline")

kids = descendants()
report["children_before_close"] = kids
win.close()
pump(3.0)
left = [k for k in descendants() if k[0] in {p for p, _ in kids}]
check("closing the window stops every child process", not left, {"before": kids, "left": left})
(SCR / f"accept-{PHASE}.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
print("SUMMARY", sum(c["ok"] for c in report["checks"]), "/", len(report["checks"]))
