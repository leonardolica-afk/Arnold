"""Five months with Arnold in ten minutes: does it still know a person when much was said, in two languages, and things changed?

    .venv\\Scripts\\python.exe scripts\\memory_months.py --search-model <gguf>        the months, the keeper, a restart, the questions
    .venv\\Scripts\\python.exe scripts\\memory_months.py --keep <folder>              only the questions again, on an earlier run

An invented person and 25 chats with them, spread over 150 days, among 150 chats about people, things and habits of theirs. After each month
the real keeper reads the new ones, as it does while nobody is there: what was said later has to end what was so before. The program is started
anew, and then come questions in other words and often in the other language, about what changed since, about what was never said, orders, and
remarks beside which nothing may stand. Every case is judged by code (``memory_trial.judge``), and code is kind: read the replies as well.

``memory_lives.py`` has four lives. What the first showed was mended, then the second was written and run, mended, then the third; after that
the fourth, for a number nobody had worked towards (43 of 50; what it showed was mended as well). When a
fault it shows is mended, its sentences are known too: write a new life before you trust the number again.

USER-TRIGGERED: it loads the real models, so Arnold should be closed. It works in a folder of its own, like ``memory_trial.py``.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parent)]

import memory_trial as trial  # noqa: E402
from memory_lives import LIVES  # noqa: E402


def live(folder: Path, which: int) -> list[dict]:
    """The months, as they stand in the memory afterwards, and then nobody is there for a while."""
    from memory_scale import others

    from arnold.core.conversations import Conversation
    from arnold.core.memory import holds_now

    life, _asks, facts, gone, never, still, closed = LIVES[which]
    world = trial.World()
    try:
        store, now = world.s.memory, dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        month, chats = 1, [(ago, [(said, "Got it.")], fact) for ago, (said, fact) in zip((150 - i * 0.98 for i in range(150)), others(150))] + [(ago, rounds, "") for ago, rounds in life]
        for n, (ago, rounds, fact) in enumerate(sorted(chats, key=lambda c: -c[0])):
            if n and ago <= 150 - 30 * month:            # a month is over: what was said in it is read, and what comes then is newer than that
                month += 1
                world.read_all()
                world.s.keeper.work_now()
                world.wait(lambda: not world.s.keeper.working, 600)
                print(f"month {month - 1}: {len(store.memories(('accepted',), 2000))} facts known, {len(store.threads())} things open", flush=True)
            messages, events = [], []
            for k, (said, replied) in enumerate(rounds):
                stamp = (now - dt.timedelta(days=ago) + dt.timedelta(minutes=2 * k)).isoformat()
                messages += [{"id": f"m{n}.{k}u", "role": "user", "content": said, "ts": stamp, "status": "ok"}, {"id": f"m{n}.{k}a", "role": "assistant", "content": replied, "ts": stamp, "status": "ok"}]
            chat = Conversation({"id": f"month{n:03d}", "title": rounds[0][0][:60], "created": messages[0]["ts"], "updated": messages[-1]["ts"], "messages": messages})
            world.s.conversations.save(chat)
            for m in messages:
                events.append(store.record_message(m, chat.id))
            if fact:                                     # known already, as if the keeper had read it
                store.add_memory(fact, "semantic", status="accepted", sources=[events[0]])
                store.keep_card(chat.id, events[-1])
        world.read_all()
        row = world.leave_alone("months", {"facts": facts, "never": never, "open": still, "closed": closed})
        if left := len(store.unread_chats(1000)):
            row["bad"].append(f"{left} chats were not read")
        row["bad"] += [f"still believes {w}" for w in gone if any(re.search(w, holds_now(m["text"]), re.I) for m in store.memories(("accepted",), 2000))]
        print("    " + "; ".join(row["bad"]), flush=True)
        world.read_all()
        (folder / "live.json").write_text(json.dumps([row], ensure_ascii=False, indent=1), encoding="utf-8")
        return [row]
    finally:
        world.s.shutdown()
        world.wait(lambda: world.s.runtime.state in ("stopped", "failed"), 15)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--search-model", default="")
    ap.add_argument("--keep", default="")
    ap.add_argument("--life", type=int, default=max(LIVES), choices=sorted(LIVES), help="the newest was written last")
    ap.add_argument("--phase", default="", help=argparse.SUPPRESS)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    folder = Path(args.keep).resolve() if args.keep else trial.OUT / f"months-{time.strftime('%Y%m%d-%H%M%S')}"
    if args.phase:
        live(folder, args.life) if args.phase == "live" else trial.run(LIVES[args.life][1], folder, folder / "months.json")
        return 0
    if not args.keep:
        trial.prepare(folder, args.search_model)
        (folder / "notes" / "About me.md").unlink()                                  # (another person's)
    env = {**os.environ, "ARNOLD_DATA_DIR": str(folder), "QT_QPA_PLATFORM": "offscreen", "ARNOLD_AUDIO_OUTPUT": "fake", "PYTHONIOENCODING": "utf-8"}
    for phase in ("ask",) if args.keep else ("live", "ask"):
        print(f"\n######## {phase} (a process of its own)", flush=True)
        subprocess.run([sys.executable, __file__, "--life", str(args.life), "--phase", phase, "--keep", str(folder)], env=env, stdin=subprocess.DEVNULL)
    rows = [r for name in ("live", "months") if (folder / f"{name}.json").is_file() for r in json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))]
    print(f"\n{'group':<14} right     first word (median)")
    for name in dict.fromkeys(r["group"] for r in rows):
        of = [r for r in rows if r["group"] == name]
        print(f"{name:<14} {sum(not r['bad'] for r in of):>2} of {len(of):<3} {statistics.median(r['first_s'] for r in of):>5} s")
    print(f"{'all':<14} {sum(not r['bad'] for r in rows):>2} of {len(rows)}\ndata: {folder}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
