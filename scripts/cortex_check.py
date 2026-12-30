"""Real check of the Conversational Cortex: a small chat model, timed on small talk and on openers.

    python scripts/cortex_check.py [--model qwen2.5-1.5b-instruct-q4_k_m] [--device cpu]

USER-TRIGGERED: real inference with a GGUF model already in the Hugging Face cache (found by file name;
nothing is downloaded), started through CortexRuntime exactly as Arnold starts it. A temporary data dir, no
credentials. The slow-turn lines are the owner's own (replayed in tests/test_bughunt_*.py); the small talk
mixes the owner's "Hello Arnold" with common greetings. Results go to benchmarks/runs/cortex/ (Git-ignored).
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--model", default="qwen2.5-1.5b-instruct-q4_k_m", help="file-name fragment of the GGUF")
ap.add_argument("--device", default="cpu", choices=["cpu", "gpu", "auto"])
ARGS = ap.parse_args()
os.environ["ARNOLD_DATA_DIR"] = tempfile.mkdtemp(prefix="arnold-cortex-check-")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QCoreApplication, QEventLoop  # noqa: E402

app = QCoreApplication(sys.argv)
from arnold.chat import looks_portuguese_text  # noqa: E402
from arnold.core.config import ConfigStore  # noqa: E402
from arnold.cortex import guard, prompts, route  # noqa: E402
from arnold.cortex.runtime import CortexRuntime  # noqa: E402
from arnold.models.registry import ModelRegistry, default_hf_cache  # noqa: E402

SMALL_TALK = ["Hello Arnold", "hi", "thanks!", "good morning Arnold", "how are you?", "ok perfect",
              "oi Arnold, tudo bem?", "valeu!", "obrigado", "boa noite"]
# (the owner's line, what the reasoning model does meanwhile, the search query, the visual's kind)
SLOW = [("who is the current president of Brazil?", "search", "current president of Brazil", ""),
        ("tell me about the newest updates on the war in Sudan", "search", "war in Sudan latest news", ""),
        ("show me who's the CEO of Nvidia", "search", "Nvidia CEO", ""),
        ("quem é o presidente do Brasil?", "search", "presidente do Brasil", ""),
        ("qual é a capital da Hungria?", "search", "capital da Hungria", ""),
        ("draw me a 3d globe with asia highlighted.", "visual", "", "globe"),
        ("show me a graph of the population of Brazil", "visual", "", "chart"),
        ("hello Arnold, can you show me wages vs the productivity since the 60s", "visual", "", "chart"),
        ("how tall is the Eiffel Tower", "thinking", "", ""),
        ("show me who was the president of the USSR in 1960", "search", "president of the USSR in 1960", "")]


def pump(seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
        time.sleep(0.01)


def find_model(fragment: str) -> Path:
    for path in sorted(default_hf_cache().glob("models--*/snapshots/*/**/*.gguf")):
        if fragment.lower() in path.name.lower():
            return path
    sys.exit(f"No GGUF matching {fragment!r} in the Hugging Face cache; nothing is downloaded by this check.")


def post(ep, messages: list[dict], max_tokens: int, stream: bool) -> tuple[str, float, float]:
    """(text, seconds to the first word, total seconds) for one request to the Cortex's server."""
    body = {"model": ep.model, "messages": messages, "max_tokens": max_tokens, "temperature": 0.7,
            "stream": stream, "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(ep.url, json.dumps(body).encode(), {"Content-Type": "application/json",
                                                                     **ep.headers})
    t0 = time.monotonic()
    first = None
    text = ""
    with urllib.request.urlopen(req, timeout=120) as resp:   # noqa: S310 - the local llama-server only
        if not stream:
            text = json.loads(resp.read())["choices"][0]["message"].get("content") or ""
            first = time.monotonic() - t0
        else:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                delta = (json.loads(line[5:])["choices"][0].get("delta") or {}).get("content") or ""
                if delta and first is None and delta.strip():
                    first = time.monotonic() - t0
                text += delta
    return text.strip(), round(first if first is not None else time.monotonic() - t0, 2), \
        round(time.monotonic() - t0, 2)


def main() -> int:
    path = find_model(ARGS.model)
    rel = path.relative_to(default_hf_cache())
    repo = rel.parts[0].removeprefix("models--").replace("--", "/", 1)
    config = ConfigStore()
    registry = ModelRegistry()
    entry = registry.add(path=str(path), repo_id=repo, revision=rel.parts[2], filename=path.name, source="cache")
    config.set("cortex.model", entry["key"])
    config.set("cortex.device", ARGS.device)
    cx = CortexRuntime(config, registry)
    t0 = time.monotonic()
    ok, message = cx.start()
    if not ok:
        print("start failed:", message)
        return 1
    while not cx.ready() and cx.state not in ("failed", "stopped") and time.monotonic() - t0 < 240:
        pump(0.1)
    if not cx.ready():
        print("the Cortex did not become ready:", cx.state, cx.error)
        return 1
    load_s = round(time.monotonic() - t0, 1)
    ep = cx.endpoint()
    system = prompts.system("Arnold", 50, "", "", [])
    print(f"ready in {load_s} s: {path.name} on {cx.device_note}", flush=True)
    warm = post(ep, prompts.small_talk_messages(system, [], "hi"), 32, True)
    report = {"model": path.name, "device": cx.device_note, "load_s": load_s, "warm_up": warm,
              "small_talk": [], "openers": []}
    for line in SMALL_TALK:
        pt = route.portuguese(line) or looks_portuguese_text(line)
        text, first, total = post(ep, prompts.small_talk_messages(system, [], line, portuguese=pt), 120, True)
        row = {"line": line, "routed_to_cortex": route.is_small_talk(line), "first_word_s": first, "total_s": total,
               "reply": text, "guard_would_refuse": not guard.clean(text, line)}
        report["small_talk"].append(row)
        print(f"[small talk] {line!r} -> {first:.2f}s/{total:.2f}s {text!r}", flush=True)
    for line, slow, query, kind in SLOW:
        pt = looks_portuguese_text(line)
        action = prompts.action_line(slow, query, kind, pt)
        raw, first, total = post(ep, prompts.opener_messages(system, line, action), 48, False)
        kept = guard.clean(raw, f"{line} {query} {action}")
        row = {"line": line, "slow": slow, "portuguese": pt, "opener_s": total, "raw": raw, "kept": kept,
               "refused": not kept, "shown": kept or guard.fallback(slow, pt)}
        report["openers"].append(row)
        print(f"[opener {slow}] {line!r} -> {total:.2f}s raw={raw!r} shown={row['shown']!r}"
              + ("  (refused: fallback)" if not kept else ""), flush=True)
    firsts = [r["first_word_s"] for r in report["small_talk"]]
    openers = [r["opener_s"] for r in report["openers"]]
    report["summary"] = {
        "small_talk_first_word_median_s": statistics.median(firsts), "small_talk_first_word_max_s": max(firsts),
        "small_talk_routed": sum(r["routed_to_cortex"] for r in report["small_talk"]),
        "small_talk_guard_flags": sum(r["guard_would_refuse"] for r in report["small_talk"]),
        "opener_median_s": statistics.median(openers), "opener_max_s": max(openers),
        "openers_refused": sum(r["refused"] for r in report["openers"])}
    out = ROOT / "benchmarks" / "runs" / "cortex"
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (out / f"cortex-check-{stamp}.json").write_text(json.dumps(report, indent=2, ensure_ascii=True), "utf-8")
    print(json.dumps(report["summary"], indent=2), flush=True)
    cx.shutdown()
    pump(1.0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
