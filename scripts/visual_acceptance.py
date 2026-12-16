"""Visual answers with a REAL reasoning model, through the real window and the real visual page.

    .venv\\Scripts\\python.exe -I scripts\\visual_acceptance.py                       # local GGUF (default Qwen3-4B)
    .venv\\Scripts\\python.exe -I scripts\\visual_acceptance.py --model <file-name fragment>
    $env:ARNOLD_TEST_API_KEY = "..."; .venv\\Scripts\\python.exe -I scripts\\visual_acceptance.py `
        --api-base https://provider.example/v1 --api-model <model id>               # an OpenAI-compatible API

USER-TRIGGERED: real inference (an API run is billed by its provider). Uses a temporary data dir,
a session-only credential store (the key is read from ARNOLD_TEST_API_KEY and never written) and
the Hugging Face cache read-only. Results and screenshots go to benchmarks/runs/visual/ (Git-ignored).

Turns (the acceptance cases of the Visualization Kit instructions):
  1. "hi Arnold, explane me how you work"         -> a diagram, and no imaginary "[Screen shows …]"
  2. select a node on the page, "What happens at this step?"  -> answer about it, node highlighted
  3. "Plot these render times in seconds. A 84, B 91, C 126, D 145."  -> exact values, then "as bars"
  4. "Show me an orbit." then "keep gravity the same and change speed to 1.15"  -> no model calls
  5. "Show me how voice input becomes an answer."  -> a diagram on explicit request
"""
import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--model", default="Qwen3-4B-Instruct-2507-Q4_K_M", help="file-name fragment of a cached GGUF")
ap.add_argument("--api-base", default="", help="OpenAI-compatible base URL (uses an API profile instead)")
ap.add_argument("--api-model", default="", help="model id for --api-base")
ap.add_argument("--mode", default="request", choices=["request", "auto"], help="visual.mode to test")
ap.add_argument("--suite", default="v1", choices=["v1", "v2"], help="v1: the original 5 turns; v2: auto-mode scenarios")
ap.add_argument("--out", default="", help="sub-folder of benchmarks/runs/visual for this run")
ARGS = ap.parse_args()
sys.stdout.reconfigure(errors="backslashreplace")       # model text may hold characters the console lacks
OUT = ROOT / "benchmarks" / "runs" / "visual" / ARGS.out if ARGS.out else ROOT / "benchmarks" / "runs" / "visual"
OUT.mkdir(parents=True, exist_ok=True)
TMP = Path(tempfile.mkdtemp(prefix="arnold-visual-acceptance-"))
os.environ["ARNOLD_DATA_DIR"] = str(TMP / "data")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("ARNOLD_AUDIO_OUTPUT", "fake")
if os.environ["QT_QPA_PLATFORM"] == "offscreen":
    os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")   # the page only; llama-server keeps the GPU
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QCoreApplication, QEventLoop, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
app = QApplication(sys.argv)
from arnold.core.credentials import CredentialStore  # noqa: E402
from arnold.services import Services  # noqa: E402
from arnold.ui import theme  # noqa: E402
from arnold.ui.main_window import MainWindow  # noqa: E402
from arnold.visual import claims  # noqa: E402
from arnold.visual.spec import checked_proposal  # noqa: E402


class SessionKeyring:
    def __init__(self):
        self.d = {}

    def get_password(self, s, n):
        return self.d.get((s, n))

    def set_password(self, s, n, v):
        self.d[(s, n)] = v

    def delete_password(self, s, n):
        self.d.pop((s, n), None)


report = {"backend": None, "mode": ARGS.mode, "suite": ARGS.suite, "checks": [], "turns": []}


def check(name, ok, detail=""):
    report["checks"].append({"check": name, "ok": bool(ok), "detail": str(detail)[:800]})
    print(("PASS " if ok else "FAIL ") + name + (f" :: {str(detail)[:300]}" if detail else ""), flush=True)


def wait_until(pred, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 30)
        if pred():
            return True
        time.sleep(0.01)
    return bool(pred())


def pump(seconds):
    wait_until(lambda: False, seconds)


def shot(name):
    pump(0.9)
    win.grab().save(str(OUT / f"{name}.png"))


theme.apply(app)
services = Services(credentials=CredentialStore(backend=SessionKeyring()))
scan = []
services.library_scan_finished.connect(lambda n: scan.append(n))
services.start(scan_cache=not ARGS.api_base)
cfg = services.config
cfg.set("visual.mode", ARGS.mode)
win = MainWindow(services)
win.resize(1440, 900)
win.show()
win.show_page("chat")
chat, stage, ctl = services.chat, win.stage, win.visuals
posts = {"n": 0}
_orig_send = chat.client.send


def _counting_send(*a, **k):
    posts["n"] += 1
    return _orig_send(*a, **k)


chat.client.send = _counting_send                     # counts every model request (answers and visual passes)

if ARGS.api_base:
    key = os.environ.get("ARNOLD_TEST_API_KEY", "")
    if not key or not ARGS.api_model:
        raise SystemExit("--api-base needs --api-model and the key in ARNOLD_TEST_API_KEY")
    profile = cfg.upsert_api_profile({"name": "Acceptance", "base_url": ARGS.api_base, "model": ARGS.api_model})
    cfg.set("reasoning.active_api_profile", profile["id"])
    services.credentials.remember(profile["id"], ARGS.api_base, key)
    cfg.set("reasoning.mode", "api")
    report["backend"] = f"api {ARGS.api_base} {ARGS.api_model}"
else:
    wait_until(lambda: scan, 90)
    entry = next((e for e in services.registry.entries()
                  if ARGS.model.lower() in (e.get("filename") or "").lower() and not e.get("missing")), None)
    if entry is None:
        raise SystemExit(f"no cached GGUF matches {ARGS.model!r}")
    sel = win.chat.selector
    idx = next(i for i in range(sel.count()) if sel.itemData(i) == ("local", entry["key"]))
    sel.setCurrentIndex(idx)
    sel.activated.emit(idx)
    ok = wait_until(lambda: services.runtime.state in ("ready", "failed"), 240) and services.runtime.state == "ready"
    check(f"local model ready ({entry['filename']})", ok, services.runtime.load_info)
    if not ok:
        raise SystemExit(1)
    report["backend"] = f"local {entry['filename']}"


def turn(text, use_controller=False, settle_visual=True):
    """Send like the user does; wait for the answer and for any visual pass to finish."""
    before = posts["n"]
    n_messages = len(chat.conversation.messages)
    t0 = time.monotonic()
    if use_controller:
        ctl.submit(text)
    else:
        win.chat.input.setPlainText(text)
        win.chat.btn_send.click()
    wait_until(lambda: len(chat.conversation.messages) > n_messages, 5)
    wait_until(lambda: not chat.busy and ctl._waiting is None, 240)
    answered = time.monotonic() - t0
    if settle_visual:
        wait_until(lambda: chat._visual_job is None, 240)
    wait_until(lambda: not stage.preparing, 30)
    pump(0.6)
    answer = next((m for m in reversed(chat.conversation.messages) if m.get("role") == "assistant"), {})
    notices = [m for m in chat.conversation.messages[n_messages:] if m.get("role") == "notice"]
    bubble = win.chat._bubbles.get(answer.get("id"))
    shown_text = bubble.body.text() if bubble is not None else ""
    record = {"text": text, "answer": answer.get("content", ""), "answer_s": round(answer.get("elapsed_s") or answered, 2),
              "total_s": round(time.monotonic() - t0, 2), "model_requests": posts["n"] - before,
              "visual": (answer.get("visual") or {}).get("spec"), "notices": [m["content"] for m in notices],
              "fake_screen_claim_written": bool(claims.claim_spans(answer.get("content", ""))),
              "fake_screen_claim_shown": any(s in shown_text for s in ("Screen shows", "[Diagram", "Screen note",
                                                                         "Arnold will draw", "[Screen"))}
    report["turns"].append(record)
    print(f"--- {text!r}: {record['model_requests']} request(s), answer {record['answer_s']}s, "
          f"total {record['total_s']}s, visual={'yes' if record['visual'] else 'no'}", flush=True)
    print("    " + record["answer"][:400].replace("\n", " "), flush=True)
    return answer, record


def page_select(item_id):
    js = ("window.dispatchEvent(new CustomEvent('arnold-viz', {detail: {type: 'select', id: %s}})); "
          "window.ArnoldViz.focus(%s); true") % (json.dumps(item_id), json.dumps(item_id))
    stage.host.page.runJavaScript(js, 0, lambda _v: None)
    pump(0.5)


def run():
    # 1. the reported case
    a, r = turn("hi Arnold, explane me how you work")
    check("1 a diagram was drawn for 'explain how you work'", r["visual"] is not None, r["notices"])
    check("1 the diagram is valid and on screen", r["visual"] is not None and checked_proposal(r["visual"]) == r["visual"]
          and stage.graphic_visible and (stage.owner or {}).get("message_id") == a.get("id"), stage.owner)
    check("1 no imaginary screen description shown or spoken", not r["fake_screen_claim_shown"],
          f"written by the model: {r['fake_screen_claim_written']}")
    shot("1-explain-how-you-work")

    # 2. a follow-up about a selected node
    if r["visual"]:
        node = r["visual"]["nodes"][min(1, len(r["visual"]["nodes"]) - 1)]
        page_select(node["id"])
        check("2 the page reported the selection", (ctl.context or {}).get("selected") == node["id"], ctl.context)
        a2, r2 = turn("What happens at this step?", use_controller=True)
        focus = a2.get("visual_focus") or {}
        check("2 the follow-up carried the selected node", focus.get("item") == node["id"], focus)
        check("2 the answer is about that node", node["label"].split()[0].lower() in r2["answer"].lower()
              or any(w.lower() in r2["answer"].lower() for w in node["detail"].split()[:6] if len(w) > 4),
              f"node {node['label']!r}")
        shot("2-follow-up")

    # 3. a chart of the user's own numbers, then bars without inference
    a3, r3 = turn("Plot these render times in seconds. A 84, B 91, C 126, D 145.")
    pts = [(p["label"], p["value"]) for p in (r3["visual"] or {}).get("points", [])]
    check("3 exact values and unit", pts == [("A", 84), ("B", 91), ("C", 126), ("D", 145)]
          and (r3["visual"] or {}).get("unit") == "s", r3["visual"])
    shot("3-chart")
    a4, r4 = turn("as bars")
    check("3 bars, same values, no model request", r4["model_requests"] == 0 and (r4["visual"] or {}).get("style") == "bar"
          and [(p["label"], p["value"]) for p in r4["visual"]["points"]] == pts, r4)
    shot("3-bars")

    # 4. the orbit and a direct edit
    a5, r5 = turn("Show me an orbit.")
    check("4 orbit shown", (r5["visual"] or {}).get("kind") == "orbit" and stage.graphic_visible)
    stage.host.page.runJavaScript(
        "(function(){var r=document.querySelectorAll('input.av-orbit-range');"
        "r[1].value='1.3';r[1].dispatchEvent(new Event('input'));r[1].dispatchEvent(new Event('change'));})()", 0,
        lambda _v: None)
    pump(0.5)
    a6, r6 = turn("keep gravity the same and change speed to 1.15", use_controller=True)
    check("4 speed changed, live gravity kept, no model request", r6["model_requests"] == 0
          and (r6["visual"] or {}).get("speed") == 1.15 and (r6["visual"] or {}).get("gravity") == 1.3, r6["visual"])
    shot("4-orbit")

    # 5. an explicit diagram request
    a7, r7 = turn("Show me how voice input becomes an answer.")
    check("5 diagram on explicit request", (r7["visual"] or {}).get("kind") == "graph" and stage.graphic_visible,
          r7["notices"])
    check("5 no imaginary screen description shown", not r7["fake_screen_claim_shown"])
    shot("5-show-me")


def shape(spec):
    """A short description of a spec: kind, chart / sim / scene, and panel shapes for a board."""
    if not spec:
        return "none"
    k = spec.get("kind")
    if k == "board":
        return "board[" + ", ".join(shape(p) for p in spec.get("panels", [])) + "]"
    sub = spec.get("chart") or spec.get("sim") or spec.get("scene") or spec.get("layout") or ""
    return f"{k}:{sub}" if sub else str(k)


def valid_on_screen(r):
    v = r["visual"]
    return v is not None and checked_proposal(v) == v and stage.graphic_visible


def panels(spec):
    return (spec or {}).get("panels") or ([spec] if spec else [])


def run_v2():
    # The model-free and the model-dependent cases are reported separately (template / model).
    cases = []

    def case(name, text, expect, origin="any", settle=True, controller=False):
        a, r = turn(text, use_controller=controller, settle_visual=settle)
        got = shape(r["visual"])
        ok_kind = expect(r["visual"])
        ok_valid = r["visual"] is None or (checked_proposal(r["visual"]) == r["visual"])
        r["shape"] = got
        cases.append({"case": name, "origin": origin, "shape": got, "requests": r["model_requests"], "ok": bool(ok_kind and ok_valid)})
        check(f"{name}: {got}", ok_kind and ok_valid, r["notices"])
        check(f"{name}: no imaginary screen description shown", not r["fake_screen_claim_shown"])
        if r["visual"]:
            check(f"{name}: valid and on screen", valid_on_screen(r), stage.owner)
            shot(name)
        return a, r

    any_kind = lambda kinds: (lambda v: any(p.get("kind") in kinds for p in panels(v)))
    has_country = lambda iso: (lambda v: any(c.get("id") == iso for p in panels(v) if p.get("kind") in ("globe", "map")
                                             for c in p.get("countries", [])))
    case("italy-globe", "Where is Italy located?", has_country("380"), origin="template")
    case("solar-system", "Show me the solar system.", lambda v: (v or {}).get("scene") == "solar_system", "template")
    case("double-slit", "Explain the double slit experiment.", lambda v: (v or {}).get("sim") == "double_slit", "template")
    case("carbon-atom", "What does a carbon atom look like?", lambda v: (v or {}).get("scene") == "atom", "template")
    a, r = case("function", "Plot y = x^2 - 3x from -2 to 5", lambda v: (v or {}).get("chart") == "xy", "template")
    case("price-no-visual", "how much costs a lamburgini?", lambda v: v is None, "gate")
    case("arithmetic-no-visual", "What's 7 times 8?", lambda v: v is None, "gate")
    a, r = case("user-pie", "My expenses this month: rent 1200, food 450, transport 180, fun 120. Show them as a pie chart.",
                lambda v: (v or {}).get("chart") in ("pie", "donut")
                and [(i["label"].lower(), i["value"]) for i in v.get("items", [])]
                == [("rent", 1200), ("food", 450), ("transport", 180), ("fun", 120)], "user values")
    a, r = case("user-bars", "as a bar chart", lambda v: (v or {}).get("chart") in ("bar", "bar_horizontal"),
                "local edit", controller=True)
    check("user-bars: no model request", r["model_requests"] == 0, r["model_requests"])
    case("algorithm-flowchart", "How does binary search work?", any_kind({"graph"}), "model")
    a, r = case("wages-chart", "How did worker productivity and wages change in the US since the 1970s?",
                lambda v: any(p.get("kind") == "plot" for p in panels(v)), "model")
    if r["visual"]:
        srcs = [p.get("source", "") for p in panels(r["visual"]) if p.get("kind") == "plot"]
        check("wages-chart: model figures labelled approximate", all("pprox" in s or "llustrative" in s for s in srcs), srcs)
    case("compare-countries", "Compare the population and GDP of Brazil and Mexico.",
         any_kind({"plot", "map", "globe", "compare"}), "model")
    case("process-coffee", "How is coffee processed from the farm to the cup?", any_kind({"graph", "timeline"}), "model")
    case("roman-empire", "Tell me about the rise and fall of the Roman Empire.", lambda v: True, "model (any outcome)")
    case("photosynthesis", "Explain photosynthesis.", lambda v: True, "model (any outcome)")
    report["cases"] = cases


try:
    run_v2() if ARGS.suite == "v2" else run()
except Exception as exc:  # noqa: BLE001 - report and close cleanly
    check("script completed", False, f"{type(exc).__name__}: {exc}")
finally:
    passed = sum(c["ok"] for c in report["checks"])
    report["summary"] = f"{passed}/{len(report['checks'])} checks passed"
    (OUT / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
    print(report["summary"], "->", OUT / "report.json", flush=True)
    win.close()
    pump(1.0)
