"""Real-window check of the Conversational Cortex beside a big reasoning model (Arnold's own window).

    python scripts/cortex_window.py [--model Underdog-Saluki] [--offscreen] [--no-web]

Loads the reasoning model from the chat selector exactly as a user does, lets the Cortex start by itself
(automatic model and device), then sends small talk, slow turns (a thinking reply, a visual drawn first, one
live web search) and an A/B of the same thinking questions with openers on and off, to see whether the
Cortex's line arrives before the big model's first word and whether it slows the big model down.

USER-TRIGGERED: real inference with GGUF models already in the Hugging Face cache (found by file name;
nothing is downloaded), one live web search (skip it with --no-web). A temporary data dir and a fake
credential store; widget grabs only (never the screen). Results and grabs go to benchmarks/runs/cortex/
(Git-ignored).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--model", default="Underdog-Saluki", help="file-name fragment of the reasoning model")
ap.add_argument("--offscreen", action="store_true", help="no window on screen (the stage is then not real)")
ap.add_argument("--no-web", action="store_true", help="skip the live web search turn")
ap.add_argument("--ab", type=int, default=2, help="A/B rounds (each: every question with openers on and off)")
ARGS = ap.parse_args()
OUT = ROOT / "benchmarks" / "runs" / "cortex"
SHOTS = OUT / "shots"
SHOTS.mkdir(parents=True, exist_ok=True)
DATA = Path(tempfile.gettempdir()) / "arnold-cortex-window-data"
if DATA.exists():
    shutil.rmtree(DATA)
os.environ["ARNOLD_DATA_DIR"] = str(DATA)
os.environ.setdefault("ARNOLD_AUDIO_OUTPUT", "fake")      # replies may be voiced; never play them here
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
if ARGS.offscreen:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QEventLoop  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
from arnold.core.credentials import CredentialStore  # noqa: E402
from arnold.services import Services  # noqa: E402
from arnold.ui import theme  # noqa: E402
from arnold.ui.main_window import MainWindow  # noqa: E402

SMALL_TALK = ["hi Arnold", "valeu!", "thanks, that helps", "boa noite Arnold"]
AB = ["In two sentences, why is the sky blue?", "Explain in three sentences how a refrigerator keeps food cold.",
      "Why do onions make people cry? Two sentences."]
report: dict = {"checks": [], "turns": [], "ab": []}


class FakeKeyring:  # no API keys are involved; keeps the real credential store untouched
    def __init__(self):
        self.d = {}

    def get_password(self, s, n):
        return self.d.get((s, n))

    def set_password(self, s, n, v):
        self.d[(s, n)] = v

    def delete_password(self, s, n):
        self.d.pop((s, n), None)


def check(name, ok, detail=""):
    report["checks"].append({"check": name, "ok": bool(ok), "detail": str(detail)[:600]})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {str(detail)[:300]}" if detail else ""), flush=True)


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
        time.sleep(0.01)


def wait_until(pred, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
        if pred():
            return True
        time.sleep(0.02)
    return False


def vram_used_mib():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout
        return int(out.strip().splitlines()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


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


def select_model(fragment):
    key = next((e["key"] for e in services.registry.entries()
                if fragment.lower() in (e.get("filename") or "").lower() and not e.get("missing")), None)
    sel = win.chat.selector
    for i in range(sel.count()):
        if key and sel.itemData(i) == ("local", key):
            sel.setCurrentIndex(i)
            sel.activated.emit(i)  # exactly what a user's pick in the combo emits
            return key
    return None


def chat_turn(text, label, timeout=420, grab_opener=False):
    """Send like a user; record when the opener and the reply's first word appear on the bubble."""
    win.chat.input.setPlainText(text)
    t0 = time.monotonic()
    win.chat.btn_send.click()
    conv = services.chat.conversation
    if not wait_until(lambda: services.chat.busy, 10):
        return {}
    aid = services.chat._assistant_id
    seen = {}
    while services.chat.busy and time.monotonic() - t0 < timeout:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 30)
        m = conv.find(aid) or {}
        bubble = win.chat._bubbles.get(aid)
        said = len(m.get("opener_lines") or [])
        if said > len(seen.setdefault("lines", [])):
            seen["lines"] += [round(time.monotonic() - t0, 2)] * (said - len(seen["lines"]))
        if "opener" not in seen and m.get("opener"):
            seen["opener"] = round(time.monotonic() - t0, 2)
            if grab_opener:
                pump(0.15)
                win.chat.grab().save(str(SHOTS / f"window-{label}-opener.png"))
                seen["opener_on_bubble"] = bool(bubble and bubble.opener.isVisible() and bubble.opener.text())
        if "word" not in seen and (m.get("content") or "").strip():
            seen["word"] = round(time.monotonic() - t0, 2)
        time.sleep(0.01)
    pump(0.4)
    m = dict(conv.find(aid) or {})
    bubble = win.chat._bubbles.get(aid)
    row = {"label": label, "text": text, "by": m.get("by", "model"), "route": m.get("route"),
           "opener": m.get("opener"), "status": m.get("status"), "backend": m.get("backend"),
           "first_token_s": m.get("first_token_s"), "elapsed_s": m.get("elapsed_s"),
           "tokens_per_s": m.get("tokens_per_s"), "completion_tokens": m.get("completion_tokens"),
           "wall_opener_s": seen.get("opener"), "wall_first_word_s": seen.get("word"),
           "opener_on_bubble": seen.get("opener_on_bubble"),
           "lines": list(m.get("opener_lines") or []), "line_times": seen.get("lines", []),
           "footer": bubble.footer.text() if bubble else "", "reply": (m.get("content") or "")[:400],
           "visual": (m.get("visual") or {}).get("spec", {}).get("kind") if isinstance(m.get("visual"), dict)
           else None}
    for i, (line, at) in enumerate(zip(row["lines"], row["line_times"])):
        print(f"    Cortex line {i + 1} @{at}s: {line!r}", flush=True)
    print(f"[{label}] {text!r} by={row['by']} opener={row['opener']!r} @{row['wall_opener_s']}s "
          f"first word @{row['wall_first_word_s']}s tok/s={row['tokens_per_s']} footer={row['footer']!r}\n"
          f"    reply={row['reply'][:160]!r}", flush=True)
    return row


theme.apply(app)
services = Services(credentials=CredentialStore(backend=FakeKeyring()))
scan_done = []
services.library_scan_finished.connect(lambda n: scan_done.append(n))
services.start(scan_cache=True)
win = MainWindow(services)
win.resize(1280, 820)
win.show()
win.show_page("chat")
wait_until(lambda: scan_done, 60)
pump(1.0)
cfg = services.config
check("the Cortex is enabled by default, automatic model and device",
      cfg.get("cortex.enabled", True) and not cfg.get("cortex.model", "") and
      cfg.get("cortex.device", "auto") == "auto")
report["vram_idle_mib"] = vram_used_mib()

# 1. the reasoning model, loaded from the chat selector; the Cortex follows by itself
t0 = time.monotonic()
key = select_model(ARGS.model)
check(f"the selector offers {ARGS.model}", key, key)
ok = wait_until(lambda: services.runtime.state in ("ready", "failed"), 300) and services.runtime.state == "ready"
report["reasoning"] = {"model": (services.runtime.model or {}).get("filename"), "load_s": services.runtime.load_seconds,
                       "info": services.runtime.load_info, "n_ctx": services.runtime.n_ctx}
check("the reasoning model is ready", ok, report["reasoning"])
t_core = time.monotonic()
ok = wait_until(lambda: services.cortex.state in ("ready", "failed", "no_model"), 120) and services.cortex.ready()
cx = services.cortex
report["cortex"] = {"model": (cx.model or {}).get("filename"), "device": cx.device_note, "on_gpu": cx.on_gpu,
                    "ready_after_core_s": round(time.monotonic() - t_core, 2), "state": cx.state, "error": cx.error}
report["vram_both_mib"] = vram_used_mib()
check("the Cortex started by itself once the reasoning model was ready", ok, report["cortex"])
check("the Cortex chose the smallest chat model on disk", "1.5b" in (report["cortex"]["model"] or "").lower(),
      report["cortex"]["model"])
check("with the GPU nearly full the Cortex runs on the CPU", not cx.on_gpu,
      f"{cx.device_note}; VRAM used {report['vram_both_mib']} MiB")
pump(0.5)
win.chat.grab().save(str(SHOTS / "window-ready.png"))

# 2. small talk: the Cortex alone
for i, line in enumerate(SMALL_TALK):
    row = chat_turn(line, f"small-{i}")
    report["turns"].append(row)
    check(f"small talk {line!r} answered by the Cortex alone", row.get("by") == "cortex" and row.get("status") == "ok"
          and row.get("reply"), {k: row.get(k) for k in ("by", "status", "reply", "footer")})
from arnold.chat import looks_portuguese_text  # noqa: E402
from arnold.cortex.route import portuguese  # noqa: E402

pt_rows = [r for r in report["turns"] if portuguese(r["text"])]
check("Portuguese small talk is answered in Portuguese", pt_rows and all(looks_portuguese_text(r["reply"])
                                                                         for r in pt_rows),
      [(r["text"], r["reply"]) for r in pt_rows])
check("no small-talk reply calls the user by Arnold's own name",
      not any("arnold" in r["reply"].lower() for r in report["turns"]), [r["reply"] for r in report["turns"]])
check("the footer names the Cortex", all("Conversational Cortex" in r["footer"] for r in report["turns"]),
      [r["footer"] for r in report["turns"]])
win.chat.grab().save(str(SHOTS / "window-small-talk.png"))

# 3. slow turns: a thinking reply, a visual drawn first, a live search
services.chat.new_conversation()
pump(0.3)
slow = [("how tall is the Eiffel Tower?", "thinking"), ("draw me a 3d globe with asia highlighted.", "visual"),
        ("why is the sky blue but sunsets are red? explain the physics.", "thinking")]
if not ARGS.no_web:
    slow.append(("who is the current president of Brazil?", "search"))
for text, kind in slow:
    if kind == "search":
        services.set_web_search(True)
        cfg.set("search.mode", "auto")
    row = chat_turn(text, f"slow-{kind}", grab_opener=True)
    report["turns"].append(row)
    if kind == "search":
        services.set_web_search(False)
    check(f"{kind} turn: an opener shown on the bubble before the big model's first word",
          row.get("opener") and row.get("opener_on_bubble") and row.get("wall_opener_s") is not None and
          (row.get("wall_first_word_s") is None or row["wall_opener_s"] < row["wall_first_word_s"]),
          {k: row.get(k) for k in ("opener", "wall_opener_s", "wall_first_word_s", "route")})
    check(f"{kind} turn: the reasoning model answered", row.get("by") == "model" and row.get("status") == "ok"
          and row.get("reply"), {k: row.get(k) for k in ("status", "reply")})
    word = row.get("wall_first_word_s")
    check(f"{kind} turn: every Cortex line came before the big model's first word ({len(row.get('lines') or [])})",
          word is None or all(at < word for at in row.get("line_times") or []),
          {"line_times": row.get("line_times"), "first_word": word})
    if kind == "thinking" and word is not None and word > 7.0:
        check(f"{kind} turn: a wait of {word:.1f} s gets more than the opener", len(row.get("lines") or []) > 1,
              row.get("lines"))

# 4. the opener stays out of the model's context, the event log and the memory
openers = [r["opener"] for r in report["turns"] if r.get("opener")]
context = json.dumps(services.chat.conversation.context_messages(), ensure_ascii=False)
events = json.dumps(services.memory.events(limit=5000), ensure_ascii=False, default=str)
memories = json.dumps(services.memory.memories(statuses=("accepted", "proposed", "pending", "rejected")),
                      ensure_ascii=False, default=str)
check("no opener reaches the context, the event log or the memory",
      openers and not any(o in context or o in events or o in memories for o in openers), openers)

# 5. A/B: does the opener slow the big model? the same questions, each in a fresh conversation
for rnd in range(ARGS.ab):
    for q in AB:
        for openers_on in ((True, False) if rnd % 2 == 0 else (False, True)):
            cfg.set("cortex.openers", openers_on)
            services.chat.new_conversation()
            pump(0.3)
            row = chat_turn(q, f"ab-{'on' if openers_on else 'off'}")
            row["openers_on"] = openers_on
            report["ab"].append(row)
cfg.set("cortex.openers", True)


def med(rows, k):
    vals = [r[k] for r in rows if isinstance(r.get(k), (int, float))]
    return round(statistics.median(vals), 2) if vals else None


on = [r for r in report["ab"] if r["openers_on"]]
off = [r for r in report["ab"] if not r["openers_on"]]
report["ab_summary"] = {
    "on": {"first_token_s": med(on, "first_token_s"), "tokens_per_s": med(on, "tokens_per_s"),
           "elapsed_s": med(on, "elapsed_s"), "opener_s": med(on, "wall_opener_s"), "n": len(on)},
    "off": {"first_token_s": med(off, "first_token_s"), "tokens_per_s": med(off, "tokens_per_s"),
            "elapsed_s": med(off, "elapsed_s"), "n": len(off)}}
print("A/B", json.dumps(report["ab_summary"]), flush=True)
s_on, s_off = report["ab_summary"]["on"]["tokens_per_s"], report["ab_summary"]["off"]["tokens_per_s"]
check("openers do not slow the big model by more than 5 %", s_on and s_off and s_on >= 0.95 * s_off,
      report["ab_summary"])

# 6. the Overview's node
win.show_page("overview", animated=False)
pump(0.8)
win.overview.inspect("cortex", animate=False)
pump(0.8)
win.grab().save(str(SHOTS / "window-overview-cortex.png"))
check("the Overview's Cortex node reports Ready and the last turn", services.cortex.last_route.get("by"),
      services.cortex.last_route)

# 7. close: every child process stops
kids = descendants()
report["children_before_close"] = kids
win.close()
pump(3.0)
left = [k for k in descendants() if k[0] in {p for p, _ in kids}]
check("closing the window stops every child process", not left, {"before": kids, "left": left})
stamp = time.strftime("%Y%m%d-%H%M%S")
(OUT / f"cortex-window-{stamp}.json").write_text(json.dumps(report, indent=2, ensure_ascii=True, default=str),
                                                  encoding="utf-8")
print("SUMMARY", sum(c["ok"] for c in report["checks"]), "/", len(report["checks"]), f"(cortex-window-{stamp}.json)")
