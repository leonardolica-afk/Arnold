"""Does Arnold know an order for a note or a drawing from talk about them? With the real model, in about a minute.

    .venv\\Scripts\\python.exe -X utf8 scripts\\orders_trial.py --model <gguf>      the big model
    .venv\\Scripts\\python.exe -X utf8 scripts\\orders_trial.py --rules             the rules alone, no model
    .venv\\Scripts\\python.exe -X utf8 scripts\\orders_trial.py --set seen --show   the sentences the code was written with, and every miss

Each sentence is taken as the first message of a chat with nothing on the stage. The table tells apart what was done rightly, what was
offered with a button, and the two kinds of mistakes: something done that nobody ordered, and an order not heard. USER-TRIGGERED: it
loads the model, so Arnold should be closed. Nothing of Arnold's data is written.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import orders_sentences  # noqa: E402
from arnold.core import orders  # noqa: E402
from arnold.cortex.route import is_small_talk  # noqa: E402
from arnold.knowledge import scribe  # noqa: E402
from arnold.knowledge import turn as knowledge_turn  # noqa: E402
from arnold.llm.thinking import no_thinking  # noqa: E402
from arnold.visual import planner  # noqa: E402

KEY = {orders.NOTE: "n", orders.DRAW: "d", orders.TALK: "-"}


class Model:
    def __init__(self, gguf: str) -> None:
        from arnold.models.runtime import build_server_args, find_free_port, resolve_server

        self.port = find_free_port()
        self.process = subprocess.Popen([str(resolve_server("")), *build_server_args(gguf, self.port, "m", 8192, -1)], stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        until = time.monotonic() + 120
        while time.monotonic() < until and self.process.poll() is None:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2) as answer:
                    if answer.status == 200:
                        self.ask("warm up")
                        return
            except OSError:
                time.sleep(0.3)
        self.close()
        raise SystemExit("the model did not start")

    def ask(self, text: str) -> tuple[orders.Order | None, float]:
        body = {"model": "m", "messages": orders.question(text), "temperature": 0, "max_tokens": 4, **no_thinking(), **orders.ASKED}
        began = time.monotonic()
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as answer:
            said = json.load(answer)["choices"][0]
        return orders.read((said.get("logprobs") or {}).get("content") or []), 1000 * (time.monotonic() - began)

    def close(self) -> None:
        self.process.terminate()
        self.process.wait(10)


def heard(text: str, model: Model | None) -> tuple[str, str, float, float]:
    """(what is done, what is offered, the trust, ms) with a message, the way ``chat.py`` goes about it."""
    if scribe.wish(text) is not None or any(p.match(text) for p in (*knowledge_turn._ADD, *knowledge_turn._MAKE)):
        return "n", "", 1.0, 0.0
    order, ms = orders.by_rules(text), 0.0
    if order is None and model is not None and orders.doubtful(text) and not is_small_talk(text):
        order, ms = model.ask(text)
    if order is not None and order.what == orders.NOTE:
        return "n", "", order.trust, ms
    plan = planner.plan(text, "auto", ordered=order)
    drawn = plan.action not in ("none", "maybe")
    return "d" if drawn else "-", KEY.get(order.offer, "") if order is not None and not drawn else "", order.trust if order else 1.0, ms


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="")
    ap.add_argument("--rules", action="store_true")
    ap.add_argument("--set", default="fresh", choices=("fresh", "seen", "both"))
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()
    if not args.rules and not args.model:
        ap.error("--model <gguf>, or --rules")
    model = None if args.rules else Model(args.model)
    try:
        for name in ("seen", "fresh") if args.set == "both" else (args.set,):
            report(name, orders_sentences.rows(getattr(orders_sentences, name.upper())), model, args.show)
    finally:
        if model is not None:
            model.close()
    return 0


def report(name: str, rows: list, model: Model | None, show: bool) -> None:
    got = [(want, *heard(text, model), text) for want, text in rows]
    right = sum(w == g for w, g, *_ in got)
    offered = [r for r in got if r[0] != r[1] and r[2] == r[0]]
    extra = [r for r in got if r[1] != "-" and r[1] != r[0]]
    missed = [r for r in got if r[0] != "-" and r[1] == "-" and r[2] != r[0]]
    needless = [r for r in got if r[0] == "-" and r[1] == "-" and r[2]]
    asked = sorted(r[4] for r in got if r[4])
    print(f"{name}: {right} of {len(got)} right, {len(offered)} more offered with a button; done without an order: {len(extra)}; not heard: {len(missed)}; a needless button: {len(needless)}")
    for kind, words in (("n", "notes"), ("d", "drawings"), ("-", "talk")):
        mine = [r for r in got if r[0] == kind]
        print(f"    {words}: {sum(r[1] == kind for r in mine)} of {len(mine)}")
    if asked:
        print(f"    the model was asked {len(asked)} times: {statistics.median(asked):.0f} ms, at most {asked[-1]:.0f}")
    if show:
        for want, did, offer, trust, _ms, text in got:
            if want != did or offer:
                print(f"    wanted {want}, did {did}{f', offers {offer}' if offer else ''} ({trust:.2f}): {text}")


if __name__ == "__main__":
    sys.exit(main())
