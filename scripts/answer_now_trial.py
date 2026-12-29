"""Does the big model answer well when Arnold writes the first letters of its reply? (llm/answer_now.py)

    .venv\\Scripts\\python.exe scripts\\answer_now_trial.py [model fragment] [--openings today line word "text=Sure!|Claro!"]
                                                          [--questions file.txt] [--limit 240] [--dry-run] [--anyway]

Five easy questions and one that needs some thinking, each asked in every way, in an order that favours none:

    today   as the chat asks it now: the model thinks first (to its end: the chat's own order to stop and its second request
            after 12 silent seconds are left out, so a long thought shows its whole length)
    line    the reply already begun with a line break
    word    the reply already begun with a word of the question's language ("Well," or "Bem,")
    text=   the same with letters of your own, English|Portuguese

At the end a table of medians, the answers beside each other for you to judge, and all of it as JSON in
benchmarks/runs/answer-now/ (Git-ignored). ``--dry-run`` prints what would be sent and loads nothing.

USER-TRIGGERED: it loads the real model (by default the one Settings names), so Arnold should be closed. It works on copies of the
settings and of the list of models and reads from them how a model is loaded and asked. Conversations, memories and the vault are
never opened, and nothing is written to Arnold's data folder. Its server is stopped at the end, also after Ctrl+C.
"""
from __future__ import annotations

import argparse
import json
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import textwrap
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QCoreApplication, QEventLoop  # noqa: E402

from arnold.core import paths  # noqa: E402
from arnold.core.about import VERSION  # noqa: E402
from arnold.core.config import ConfigStore  # noqa: E402
from arnold.core.governor import CORE, Governor  # noqa: E402
from arnold.llm import thinking  # noqa: E402
from arnold.llm.answer_now import applies, begin, joined  # noqa: E402
from arnold.llm.client import ChatClient  # noqa: E402
from arnold.llm.endpoints import resolve  # noqa: E402
from arnold.llm.protocol import build_chat_request  # noqa: E402
from arnold.models import compat  # noqa: E402
from arnold.models.gguf import template_thinks  # noqa: E402
from arnold.models.registry import ModelRegistry, display_name  # noqa: E402
from arnold.models.runtime import LlamaServer, resolve_server  # noqa: E402

OUT = ROOT / "benchmarks" / "runs" / "answer-now"
SYSTEM = "You are Arnold, a calm and helpful assistant. Answer in the language of the question, in at most five sentences."
LEARN_S = 25                                    # for llama-server to say what it counts as free on the graphics card
COLUMN = 38                                     # narrower columns are hard to read: the answers then stand below each other
TAIL_S = 2.0                                    # it wrote on this long after its last visible word: something was not shown


@dataclass(frozen=True)
class Question:
    text: str
    pt: bool = False
    hard: bool = False
    right: str = ""                             # what a right answer says, for the judge


QUESTIONS = (
    Question("Why is the sky blue?"),
    Question("O que é a fotossíntese?", pt=True),
    Question("How do I boil an egg so that the yolk stays soft?"),
    Question("Como se faz um bom café coado?", pt=True),
    Question("What is the difference between a frog and a toad?"),
    Question("Solve this: Anna is twice as old as Ben was when Anna was as old as Ben is now. Together they are 42. How old is each of them?",
             hard=True, right="Anna is 24, Ben is 18"),
)


@dataclass(frozen=True)
class Way:
    name: str
    english: str = ""                           # the opening; empty: the reply is not begun for the model
    portuguese: str = ""

    def opening(self, question: Question) -> str:
        return self.portuguese if question.pt else self.english


WAYS = {"today": Way("today"), "line": Way("line", "\n", "\n"), "word": Way("word", "Well,", "Bem,")}


class Refused(Exception):
    """The trial does not start, and why."""


class Stopped(Exception):
    """Ctrl+C was pressed."""


# -- what is asked ---------------------------------------------------------------------------------------------------------------
def way_of(text: str) -> Way:
    """A way by its name, or ``text=English|Portuguese``."""
    if text in WAYS:
        return WAYS[text]
    if text.startswith("text="):
        english, _, portuguese = text[5:].replace("\\n", "\n").partition("|")
        if english:
            return Way(text, english, portuguese or english)
    raise argparse.ArgumentTypeError(f"{text!r} is no opening: choose from {', '.join(WAYS)} or text=English|Portuguese")


def questions_of(path: str) -> list[Question]:
    """One question a line; empty lines and those that begin with # are left out."""
    from arnold.visual.data import looks_portuguese

    if not path:
        return list(QUESTIONS)
    try:
        lines = [line.strip() for line in Path(path).read_text(encoding="utf-8-sig").splitlines()]
    except (OSError, UnicodeDecodeError) as exc:
        raise Refused(f"The questions could not be read: {exc}") from exc
    found = [Question(line, looks_portuguese(line), not thinking.easy(line)) for line in lines if line and not line.startswith("#")]
    if not found:
        raise Refused(f"There is no question in {path}.")
    return found


def order(ways: list[Way], i: int) -> list[Way]:
    """The order for question ``i``: every way is first, in the middle and last equally often, and after three questions of three ways
    the direction turns too, so that none always follows the same one (the server keeps what it has read of the last request)."""
    at = i % len(ways)
    row = ways[at:] + ways[:at]
    return row[::-1] if (i // len(ways)) % 2 else row


@dataclass(frozen=True)
class Manner:
    """How the chat asks its local model now: numbers from the settings, and what is known about this one model."""
    effort: str = "medium"
    temperature: float = 0.7
    max_tokens: int = 1024
    think_limit_s: float = 45
    thinks: bool = True
    speed: Optional[float] = None
    runs_on: bool = False

    @classmethod
    def read(cls, config: ConfigStore, entry: dict) -> "Manner":
        key = entry.get("key", "")
        return cls(str(config.get("reasoning.effort", "") or ""), float(config.get("reasoning.temperature", 0.7)),
                   int(config.get("reasoning.max_tokens", 1024)), max(0.0, float(config.get("reasoning.think_limit_s", 45) or 0)),
                   template_thinks(entry.get("path", "")), config.measured_speed(key), applies(entry.get("filename", "")) or key in (config.get("models.runs_on", []) or []))


def asked(question: Question, way: Way, manner: Manner) -> dict:
    """What ``ChatClient.send`` is given. "today" is ``ChatSession._thinking`` for a turn that may think (tests/test_answer_now.py
    compares the two); the other ways are its request for "answer without thinking" with the reply begun."""
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question.text}]
    extra: dict = {"return_progress": True}
    most, opening = manner.max_tokens, way.opening(question)
    if opening:
        messages = begin(messages, opening)
        extra.update(thinking.no_thinking())
    elif manner.thinks and manner.effort == thinking.NONE:
        extra.update(thinking.no_thinking(), thinking_budget_tokens=thinking.LEAST, reasoning_control=True)
        most += thinking.LEAST
    elif manner.thinks:
        thoughts = thinking.budget(manner.effort, question.text, manner.speed, manner.think_limit_s)
        extra.update(thinking_budget_tokens=thoughts, reasoning_control=True)
        most += thoughts
        strength = thinking.strength(manner.effort, question.text, manner.runs_on)
        if strength:
            extra["chat_template_kwargs"] = {"reasoning_effort": strength}
    return {"messages": messages, "stream": True, "temperature": manner.temperature, "max_tokens": most, "extra": extra}


# -- one answer, measured ----------------------------------------------------------------------------------------------------------
class Watch:
    """The moments of one answer. Only the model's own words count as its first: the opening is Arnold's and costs no time."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock, self.t0 = clock, clock()
        self.thought: Optional[float] = None    # the first piece of a thought, the first and the last visible word
        self.word: Optional[float] = None
        self.last: Optional[float] = None

    def now(self) -> float:
        return self.clock() - self.t0

    def on_thought(self, _chunk: str) -> None:
        if self.thought is None:
            self.thought = self.now()

    def on_text(self, chunk: str) -> None:
        if chunk.strip():
            self.last = self.now()
            if self.word is None:
                self.word = self.last

    def row(self, opening: str, result: dict, cut: bool = False) -> dict:
        end = self.now()
        timings = result.get("timings") if isinstance(result.get("timings"), dict) else {}
        text = joined(opening, result.get("text", ""))
        think = 0.0 if self.thought is None else max(0.0, (end if self.word is None else self.word) - self.thought)
        speed = timings.get("predicted_per_second")
        return {"opening": opening, "first_s": None if self.word is None else round(self.word, 2), "think_s": round(think, 2),
                "tok_s": round(float(speed), 1) if speed else None, "tokens": timings.get("predicted_n"),
                "read_s": round(float(timings["prompt_ms"]) / 1000, 2) if timings.get("prompt_ms") else None,
                "words": len(text.split()), "characters": len(text), "thought_characters": len(result.get("reasoning") or ""),
                "tail_s": 0.0 if self.last is None else round(end - self.last, 2), "seconds": round(end, 2),
                "finish": "time limit" if cut else str(result.get("finish_reason") or ("error" if not result.get("ok") else "unknown")),
                "error": "" if cut or result.get("ok") else str(result.get("error") or ""), "text": text}


def ask(client: ChatClient, endpoint, request: dict, opening: str, pump: Callable[[float], None], limit: float) -> dict:
    """Send one request and wait for its end, or for the limit."""
    watch, done, cut = Watch(), [], False
    call = client.send(endpoint, **request)
    call.reasoning.connect(watch.on_thought)
    call.delta.connect(watch.on_text)
    call.finished.connect(done.append)
    try:
        while not done:
            pump(0.02)
            if not done and watch.now() > limit:
                cut = True
                call.cancel()                   # ends the server's work too
        return watch.row(opening, done[0], cut)
    finally:
        call.cancel()                           # nothing happens when it is over
        call.release()


def trial(client: ChatClient, endpoint, questions: list[Question], ways: list[Way], manner: Manner, pump: Callable[[float], None],
          limit: float, rows: list[dict], alive: Callable[[], bool] = lambda: True) -> None:
    """Every question in every way. Answers go to ``rows`` one by one: what was measured before a stop is kept."""
    total = len(questions) * len(ways)
    for i, question in enumerate(questions):
        print(f"\n{i + 1}. {question.text}", flush=True)
        for place, way in enumerate(order(ways, i)):
            row = ask(client, endpoint, asked(question, way, manner), way.opening(question), pump, limit)
            rows.append({"question": i, "way": way.name, "place": place, "hard": question.hard, **row})
            print(f"   [{len(rows)}/{total}] {way.name:<8} {line(rows[-1])}", flush=True)
            if not alive():
                raise Refused("The model's server ended during the trial.")


# -- what came out -----------------------------------------------------------------------------------------------------------------
def shown(value, unit: str = "") -> str:
    return "-" if value is None else f"{value:g}{unit}"


def line(row: dict) -> str:
    first = "no visible word" if row["first_s"] is None else f"first word {row['first_s']:.1f} s"
    said = f"{first}, thinking {row['think_s']:.1f} s, {shown(row['tok_s'])} tokens/s, {row['words']} words, {row['finish']}"
    if row["tail_s"] > TAIL_S and row["finish"] != "time limit":
        said += f", wrote {row['tail_s']:.0f} s more that is not shown"
    return said + (f" ({row['error']})" if row["error"] else "")


def middle(values: list) -> Optional[float]:
    """The median, where an answer that never came is the slowest of all (left out, it would make a bad way look quick)."""
    if not values:
        return None
    found = statistics.median_high([float("inf") if v is None else v for v in values])
    return None if found == float("inf") else round(found, 2)


def summary(rows: list[dict], ways: list[Way]) -> list[dict]:
    """The medians of each way, easy questions and those that need thought apart."""
    out = []
    for hard in (False, True):
        for way in ways:
            of = [r for r in rows if r["way"] == way.name and r["hard"] == hard]
            if of:
                speeds = [r["tok_s"] for r in of if r["tok_s"] is not None]
                out.append({"questions": "thinking" if hard else "easy", "way": way.name, "asked": len(of),
                            "answered": sum(r["first_s"] is not None for r in of), "ended": sum(r["finish"] == "stop" for r in of),
                            "first_s": middle([r["first_s"] for r in of]), "think_s": middle([r["think_s"] for r in of]),
                            "tok_s": middle(speeds), "words": middle([r["words"] for r in of]), "seconds": middle([r["seconds"] for r in of])})
    return out


def table(rows: list[dict]) -> str:
    heads = ("questions", "way", "first word", "thinking", "tokens/s", "words", "whole reply", "answered", "ended by itself")
    cells = [(r["questions"], r["way"], shown(r["first_s"], " s"), shown(r["think_s"], " s"), shown(r["tok_s"]), shown(r["words"]),
              shown(r["seconds"], " s"), f"{r['answered']}/{r['asked']}", f"{r['ended']}/{r['asked']}") for r in rows]
    wide = [max(len(str(row[i])) for row in (heads, *cells)) for i in range(len(heads))]
    return "\n".join("  ".join(str(c).ljust(w) for c, w in zip(row, wide)).rstrip() for row in (heads, tuple("-" * w for w in wide), *cells))


def beside(columns: list[tuple[str, str]], width: int) -> str:
    """Texts with their titles beside each other, or below each other where there is no room."""
    each = (width - 3 * (len(columns) - 1)) // max(1, len(columns))
    if each < COLUMN:
        return "\n\n".join(f"[{title}]\n" + "\n".join(textwrap.fill(p, max(COLUMN, width)) for p in text.splitlines())
                           for title, text in columns)
    blocks = [[*textwrap.wrap(title, each), "-" * each, *(w for p in text.splitlines() for w in textwrap.wrap(p, each) or [""])]
              for title, text in columns]
    height = max(len(b) for b in blocks)
    return "\n".join(" | ".join((b[i] if i < len(b) else "").ljust(each) for b in blocks).rstrip() for i in range(height))


def report(rows: list[dict], questions: list[Question], ways: list[Way], width: int) -> str:
    parts = []
    for i, question in enumerate(questions):
        of = {r["way"]: r for r in rows if r["question"] == i}
        columns = [(f"{w.name}: {shown(of[w.name]['first_s'], ' s')} to the first word", of[w.name]["text"] or "(no answer)")
                   for w in ways if w.name in of]
        if columns:
            right = f"\n(right: {question.right})" if question.right else ""
            parts.append(f"{'=' * width}\n{i + 1}. {question.text}{right}\n\n{beside(columns, width)}")
    return "\n\n".join([*parts, "=" * width, "Medians (- : not measured, or no visible word in half of them or more)", table(summary(rows, ways))])


# -- the model -------------------------------------------------------------------------------------------------------------------------
def programs() -> Optional[list[dict]]:
    """The running llama-servers and Python programs, or None when Windows does not say."""
    if sys.platform != "win32":
        return None
    look = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process -Filter \"Name='llama-server.exe' OR "
            "Name LIKE 'python%'\" | Select-Object ProcessId,Name,ExecutablePath,CommandLine | ConvertTo-Json -Compress")
    try:
        said = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", look], capture_output=True, timeout=30,
                              stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        found = json.loads(said.stdout.decode("utf-8-sig", "replace") or "[]") if said.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return [found] if isinstance(found, dict) else found


def in_the_way(running: list[dict]) -> list[str]:
    """Which of these programs hold a model, or are Arnold: this folder's Python with main.py."""
    out, home = [], str(ROOT).casefold()
    for p in running:
        name, told = str(p.get("Name") or "").casefold(), str(p.get("CommandLine") or "").casefold()
        if name == "llama-server.exe":
            out.append(f"llama-server (process {p.get('ProcessId')})")
        elif home in f"{p.get('ExecutablePath') or ''} {told}".casefold() and any(
                word.strip("\"'").replace("\\", "/").rsplit("/", 1)[-1] == "main.py" for word in told.split()):
            out.append(f"Arnold (process {p.get('ProcessId')})")
    return out


def choose(registry: ModelRegistry, config: ConfigStore, fragment: str) -> dict:
    """The model by a part of its file name, or the one Settings names."""
    if fragment:
        entry = next((e for e in registry.entries() if fragment.lower() in (e.get("filename") or "").lower() and not e.get("missing")), None)
        why = f"No model of the library has {fragment!r} in its file name (nothing is downloaded)."
    else:
        entry = registry.get(config.get("reasoning.local.model_key", ""))
        why = "Settings name no local model: give a part of a file name."
    if entry is None:
        raise Refused(why)
    if entry.get("missing"):
        raise Refused(f"The file of {display_name(entry)} is missing on disk.")
    if not compat.runs_alone(entry):
        raise Refused(compat.assess(str(entry.get("architecture")), None)[1])
    return entry


def load(server: LlamaServer, config: ConfigStore, entry: dict, wait: Callable[[Callable[[], bool], float], bool]) -> None:
    """As ``Services._start_runtime`` does it: the owner's settings, and the level of the performance dial."""
    local = config.get("reasoning.local", {})
    exe, layers, threads = resolve_server(local.get("runtime_path", "")), int(local.get("gpu_layers", -1)), int(local.get("threads", 0))
    governor = Governor(config, parent=server)
    if exe is not None and governor.graphics() is not None:
        governor.learn(exe)                     # decides with the free memory how many layers go on the card
        wait(lambda: str(exe) in governor._believed, LEARN_S)
    server.state_changed.connect(lambda state: governor.adopt(server.pid, CORE) if state in ("starting", "ready") else None)
    ok = server.start(entry, exe, ctx_size=int(local.get("ctx_size", 8192)), gpu_layers=layers, threads=threads,
                      extra=governor.server_args(CORE, exe or "", layers, threads))
    if ok:
        wait(lambda: server.state in ("ready", "failed"), 600)
    if server.state != "ready":
        raise Refused(f"The model did not load: {server.error or server.state}")


def arguments(argv: Optional[list[str]]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Compares the big model's answers as today with replies whose first letters Arnold writes.")
    ap.add_argument("model", nargs="?", default="", help="a part of the model's file name (default: the model Settings names)")
    ap.add_argument("--openings", nargs="+", type=way_of, default=list(WAYS.values()), metavar="WAY",
                    help="today, line, word, or text=English|Portuguese (default: today line word)")
    ap.add_argument("--questions", default="", help="a text file with one question a line, instead of the six built in")
    ap.add_argument("--limit", type=float, default=240.0, help="the most seconds one answer may take (default 240)")
    ap.add_argument("--dry-run", action="store_true", help="print what would be sent; load nothing")
    ap.add_argument("--anyway", action="store_true", help="start although Arnold or another llama-server is running")
    return ap.parse_args(argv)


def rehearse(entry: dict, questions: list[Question], ways: list[Way], manner: Manner) -> None:
    print(f"Nothing is loaded. {display_name(entry)} would be asked {len(questions) * len(ways)} times, in this order:")
    for i, question in enumerate(questions):
        for way in order(ways, i):
            request = asked(question, way, manner)
            payload = build_chat_request("arnold-local", request.pop("messages"), request.pop("stream"), **request)
            print(f"\n{i + 1}. {way.name}\n{json.dumps(payload, ensure_ascii=False)}")


def save(entry: dict, server, questions: list[Question], ways: list[Way], manner: Manner, rows: list[dict], ended: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"answer-now-{time.strftime('%Y%m%d-%H%M%S')}.json"
    data = {"version": VERSION, "at": time.strftime("%Y-%m-%d %H:%M"), "model": display_name(entry), "ended": ended, "system": SYSTEM,
            "load_s": server.load_seconds, "load_info": server.load_info, "n_ctx": server.n_ctx, "manner": vars(manner),
            "ways": [vars(w) for w in ways], "questions": [vars(q) for q in questions], "summary": summary(rows, ways), "answers": rows}
    path.write_text(json.dumps(data, indent=2, ensure_ascii=True), encoding="utf-8")
    return path


def run(args: argparse.Namespace, copies: Path, pump: Callable[[float], None]) -> int:
    for name in ("config.json", "models.json"):
        if (paths.data_dir() / name).is_file():
            shutil.copyfile(paths.data_dir() / name, copies / name)
    config, registry = ConfigStore(copies / "config.json"), ModelRegistry(copies / "models.json")
    entry, questions = choose(registry, config, args.model), questions_of(args.questions)
    ways, manner = list(dict.fromkeys(args.openings)), Manner.read(config, entry)
    if not applies(entry.get("filename", "")):
        print(f"Note: this was found for Muse Glimmer. How {display_name(entry)} takes it is not known.")
    if args.dry_run:
        rehearse(entry, questions, ways, manner)
        return 0
    running = programs()
    busy = in_the_way(running or [])
    if running is None:
        print("Note: which programs are running could not be seen. Please make sure that Arnold is closed.")
    if busy and not args.anyway:
        raise Refused(f"Running already: {', '.join(busy)}. Close Arnold first: two models do not fit beside each other, and the times would "
                      "be wrong. (--anyway starts all the same.)")
    print(f"This loads the big model, {display_name(entry)}, and asks it {len(questions) * len(ways)} questions. Arnold should be closed.\n"
          "It takes several minutes; Ctrl+C stops it, keeps what was measured and ends the model.", flush=True)

    def wait(ready: Callable[[], bool], timeout: float) -> bool:
        end = time.monotonic() + timeout
        while not ready() and time.monotonic() < end:
            pump(0.05)
        return ready()

    server, rows, ended, problem = LlamaServer(), [], "complete", ""
    try:
        load(server, config, entry, wait)
        print(f"Ready in {server.load_seconds} s. {server.load_info}", flush=True)
        config.set("reasoning.mode", "local", save=False)
        trial(ChatClient(server), resolve(config, None, server), questions, ways, manner, pump, args.limit, rows, server.is_ready)
    except (Stopped, KeyboardInterrupt):
        ended = "stopped"
    except Refused as exc:
        ended, problem = "failed", str(exc)
    finally:
        server.shutdown(10_000)
    print("\nThe model's server is stopped." if not server.pid else "\nThe model's server is slow to end; Windows ends it with this script.",
          flush=True)
    if rows:
        path = save(entry, server, questions, ways, manner, rows, ended)
        width = max(60, min(200, shutil.get_terminal_size((160, 40)).columns - 1))
        print("\n" + report(rows, questions, ways, width))
        print(f"\nEverything, for later: {path}")
    if problem:
        print(problem)
    return {"complete": 0, "stopped": 130}.get(ended, 1)


def main(argv: Optional[list[str]] = None) -> int:
    args = arguments(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")           # answers may hold characters the console cannot show
    app = QCoreApplication.instance() or QCoreApplication(sys.argv[:1])
    pressed: list = []

    def pump(seconds: float) -> None:
        end = time.monotonic() + seconds
        while True:
            app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
            if pressed:
                pressed.clear()
                raise Stopped
            if time.monotonic() >= end:
                return
            time.sleep(0.005)

    # Ctrl+C only leaves a note: raised inside a Qt slot, an exception is printed and lost, and the trial would go on.
    keys = [getattr(signal, name) for name in ("SIGINT", "SIGBREAK") if hasattr(signal, name)]
    before = [(key, signal.signal(key, lambda *_: pressed.append(True))) for key in keys]
    try:
        with tempfile.TemporaryDirectory(prefix="arnold-answer-now-", ignore_cleanup_errors=True) as copies:
            return run(args, Path(copies), pump)
    except Refused as exc:
        print(exc)
        return 2
    except Stopped:
        return 130
    finally:
        for key, handler in before:
            signal.signal(key, handler)


if __name__ == "__main__":
    sys.exit(main())
