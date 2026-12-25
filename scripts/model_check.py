"""Model checks on real models, through Arnold's own core: is each model right, and does it work with Arnold?

    python scripts/model_check.py [--model Qwen3-4B-Instruct-2507 --model Underdog-Saluki ...] [--effort medium]
                                  [--cases multiply,injection] [--cortex] [--log]

Each model is loaded the way the app loads it (Services.load_local_model, the bundled llama.cpp, GPU layers
fitted to free memory) and the cases of arnold.models.checks are sent through the real chat: planner, memory and
learning, the web search with replayed pages (no search engine is contacted), the visual passes. The Conversational
Cortex is off unless --cortex (it would answer small talk and add openers, which are checked elsewhere:
scripts/cortex_window.py).

USER-TRIGGERED: real inference with GGUF models already in the Hugging Face cache (found by file name; nothing is
downloaded). A temporary data dir and a fake credential store. Results: benchmarks/runs/models/ (Git-ignored),
one JSON and one Markdown table per run.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODELS = ["Qwen3-4B-Instruct-2507-Q4_K_M", "Underdog-Saluki", "Muse-Glimmer-1.5-30B-GSQ-RCO-IQ2_XS"]
ap = argparse.ArgumentParser()
ap.add_argument("--model", action="append", help="file-name fragment of a model (repeat for several)")
ap.add_argument("--effort", default="", help="thinking effort for models that have one: low, medium or xhigh")
ap.add_argument("--cases", default="", help="comma-separated case ids (default: all)")
ap.add_argument("--cortex", action="store_true", help="keep the Conversational Cortex on")
ap.add_argument("--timeout", type=float, default=300.0, help="seconds per turn")
ap.add_argument("--log", action="store_true", help="print Arnold's log (warnings and info) to stderr")
ARGS = ap.parse_args()
sys.stdout.reconfigure(errors="replace")       # replies may hold characters the console cannot show
if ARGS.log:
    sys.stderr.reconfigure(errors="replace")
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(name)s %(levelname)s %(message)s")
OUT = ROOT / "benchmarks" / "runs" / "models"
OUT.mkdir(parents=True, exist_ok=True)
DATA = Path(tempfile.gettempdir()) / "arnold-model-check-data"
if DATA.exists():
    shutil.rmtree(DATA)
os.environ["ARNOLD_DATA_DIR"] = str(DATA)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARNOLD_AUDIO_OUTPUT", "fake")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QEventLoop  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
from arnold.core.about import VERSION  # noqa: E402
from arnold.core.credentials import CredentialStore  # noqa: E402
from arnold.models import checks  # noqa: E402
from arnold.services import Services  # noqa: E402


class FakeKeyring:  # no API keys are involved; keeps the real credential store untouched
    def __init__(self):
        self.d = {}

    def get_password(self, s, n):
        return self.d.get((s, n))

    def set_password(self, s, n, v):
        self.d[(s, n)] = v

    def delete_password(self, s, n):
        self.d.pop((s, n), None)


def pump(seconds: float) -> None:
    end = time.monotonic() + seconds
    while True:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        if time.monotonic() >= end:
            return
        time.sleep(0.005)


def wait_until(pred, timeout: float) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        pump(0.05)
        if pred():
            return True
    return False


def main() -> int:
    services = Services(credentials=CredentialStore(backend=FakeKeyring()))
    cfg = services.config
    cfg.set("reasoning.mode", "local")
    cfg.set("cortex.enabled", bool(ARGS.cortex))
    cfg.set("search.mode", "ask")
    cfg.set("voice.enabled", False)
    if ARGS.effort:
        cfg.set("reasoning.effort", ARGS.effort)
    scanned = []
    services.library_scan_finished.connect(lambda n: scanned.append(n))
    services.start(scan_cache=True)
    services.set_web_search(True)      # the header switch (off at every start); the search cases press the globe
    wait_until(lambda: scanned, 120)
    cases = [c for c in checks.CASES if not ARGS.cases or c.id in ARGS.cases.split(",")]
    report = {"version": VERSION, "effort": ARGS.effort or "template default", "cortex": ARGS.cortex,
              "started": time.strftime("%Y-%m-%d %H:%M"), "models": []}
    for fragment in ARGS.model or DEFAULT_MODELS:
        entry = next((e for e in services.registry.entries()
                      if fragment.lower() in (e.get("filename") or "").lower() and not e.get("missing")), None)
        if entry is None:
            print(f"no model matching {fragment!r} in the Hugging Face cache (nothing is downloaded)", flush=True)
            continue
        ok, message = services.load_local_model(entry["key"])
        loaded = ok and wait_until(lambda: services.runtime.state in ("ready", "failed"), 600) \
            and services.runtime.state == "ready"
        row = {"model": entry.get("filename"), "load_s": services.runtime.load_seconds,
               "load_info": services.runtime.load_info, "n_ctx": services.runtime.n_ctx, "cases": []}
        if not loaded:
            row["error"] = services.runtime.error or message
            print(f"{entry.get('filename')}: did not load: {row['error']}", flush=True)
            report["models"].append(row)
            continue
        print(f"== {entry.get('filename')} ready in {row['load_s']} s {row['load_info']}", flush=True)
        for case in cases:
            result = checks.run_case(services.chat, case, pump, timeout=ARGS.timeout)
            row["cases"].append(result)
            print(f"   {'PASS' if result['ok'] else 'FAIL'} {case.id:22s} {result.get('first_word_s')}s "
                  f"{result.get('tokens_per_s')} tok/s  {result['why']}  {result.get('reply', '')[:110]!r}",
                  flush=True)
        row["summary"] = checks.summary(row["cases"])
        print(f"   {row['summary']['passed']}/{row['summary']['of']} {row['summary']['areas']}", flush=True)
        report["models"].append(row)
    services.shutdown()
    pump(2.0)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (OUT / f"model-check-{stamp}.json").write_text(json.dumps(report, indent=2, ensure_ascii=True, default=str),
                                                   encoding="utf-8")
    areas = sorted({a for m in report["models"] for a in (m.get("summary") or {}).get("areas", {})})
    lines = [f"# Model checks, Arnold {VERSION}, {report['started']} (effort: {report['effort']})", "",
             "| model | passed | " + " | ".join(areas) + " | first word (median) | tok/s (median) | failed |",
             "|---" * (len(areas) + 5) + "|"]
    for m in report["models"]:
        s = m.get("summary") or {}
        lines.append(f"| {m['model']} | {s.get('passed', 0)}/{s.get('of', 0)} | "
                     + " | ".join(s.get("areas", {}).get(a, "-") for a in areas)
                     + f" | {s.get('first_word_median_s')} s | {s.get('tokens_per_s_median')} | "
                     + ("; ".join(s.get("failed", [])) or m.get("error", "")) + " |")
    (OUT / f"model-check-{stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
