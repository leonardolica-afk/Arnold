"""How well does the search model find what was said? With invented conversations only, on the processor, without Arnold and without the big model.

    .venv\\Scripts\\python.exe -X utf8 scripts\\meaning_trial.py <the model, a .gguf file>

It prints, for the questions of ``tests/fixtures/past/chats.json``: how often the right exchange came first and among the first five, how near
the right one and the nearest one were, and how long a question took. The bars in ``past/meaning.py`` were set by it.
"""
from __future__ import annotations

import json
import math
import secrets
import socket
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from arnold.core import meant  # noqa: E402
from arnold.models.runtime import LOOPBACK_HOST, resolve_server  # noqa: E402
from arnold.past import search  # noqa: E402
from arnold.past import meaning as M  # noqa: E402


def serve(model: str) -> tuple[subprocess.Popen, int, str]:
    with socket.socket() as s:
        s.bind((LOOPBACK_HOST, 0))
        port = s.getsockname()[1]
    key = secrets.token_hex(16)
    process = subprocess.Popen([str(resolve_server("")), "--model", model, "--port", str(port), "--host", LOOPBACK_HOST, "--alias", M.ALIAS, "--ctx-size", "1024", "--parallel", "1", "--offline", "--no-webui",
                                "--embeddings", "--pooling", "mean", "--batch-size", "1024", "--ubatch-size", "1024", "--threads", "4", "--poll", "0", "--n-gpu-layers", "0", "--device", "none", "--api-key", key],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    began = time.monotonic()
    while True:
        try:
            M.ask(port, key, ["ready?"], 5)
            print(f"loaded in {time.monotonic() - began:.1f} s")
            return process, port, key
        except OSError:
            if process.poll() is not None or time.monotonic() - began > 90:
                process.kill()
                raise SystemExit("the server did not start with this model")
            time.sleep(0.2)


def spread(numbers: list[float]) -> str:
    return f"{min(numbers):.2f} to {max(numbers):.2f}, half above {statistics.median(numbers):.2f}" if numbers else "-"


def main() -> int:
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_file():
        print(__doc__)
        return 2
    data = json.loads((ROOT / "tests/fixtures/past/chats.json").read_text(encoding="utf-8"))
    process, port, key = serve(sys.argv[1])
    try:
        said = [(f"{n}.{i}", owner, reply) for n, chat in enumerate(data["chats"], 1) for i, (owner, reply) in enumerate(chat["said"])]
        texts = [t for _k, owner, reply in said for t in (owner, reply)]
        began, read = time.monotonic(), []
        for i in range(0, len(texts), M.BATCH):
            read += M.ask(port, key, [M._TEXT.format(t[:M.LONGEST]) for t in texts[i:i + M.BATCH]], M.SLOW_S)
        print(f"{len(texts)} texts read in {time.monotonic() - began:.1f} s")
        took: list[float] = []

        def nearest(text: str) -> list[tuple[str, float]]:
            start = time.perf_counter()
            v = M.ask(port, key, [M._ASKED.format(text)], 5)[0]
            took.append(1000 * (time.perf_counter() - start))
            scores = {k: max(math.sumprod(v, read[2 * n]), math.sumprod(v, read[2 * n + 1])) for n, (k, _o, _r) in enumerate(said)}
            return sorted(scores.items(), key=lambda x: -x[1])

        for kind, name in (("same", "asked in the same words"), ("other", "asked in other words or the other language"), ("none", "nothing about it was said")):
            questions = [q for q in data["questions"] if q["kind"] == kind]
            found = [nearest(q["text"]) for q in questions]
            line = f"{name}: {len(questions)} questions; the nearest had {spread([f[0][1] for f in found])}"
            if kind != "none":
                at = [[k for k, _s in f].index(f"{q['chat']}.{q['turn']}") for q, f in zip(questions, found)]
                line += f"; the right one came first {sum(p == 0 for p in at)} times, among five {sum(p < 5 for p in at)} times, and had {spread([f[p][1] for f, p in zip(found, at)])}"
            print(line)
        told = [(n, text) for n, (_k, owner, _r) in enumerate(said) for kind, text in M.heard("chat.user", owner) if kind == M.SAID]
        kept = [v for i in range(0, len(told), M.BATCH) for v in M.ask(port, key, [M._TEXT.format(t) for _n, t in told[i:i + M.BATCH]], M.SLOW_S)]
        brought = []
        for text in data["quiet"]:             # as a turn does it: only what the owner told, and only over the bar
            v = M.ask(port, key, [M._ASKED.format(text)], 5)[0]
            best = max((math.sumprod(v, w), t) for (_n, t), w in zip(told, kept))
            if meant.open_question(text) and (meant.about_owner(text) or search.subject(text)) and best[0] >= M.bar(text):
                brought.append(f"  {best[0]:.2f}  {text}  <-  {best[1][:90]}")
        print(f"where nothing should come up: {len(data['quiet'])} messages; something would be put beside {len(brought)}", *brought, sep="\n")
        print(f"one question took {statistics.median(took):.0f} ms (longest {max(took):.0f})")
    finally:
        process.kill()
        process.wait(10)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
