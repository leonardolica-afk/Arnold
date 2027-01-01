"""Does Arnold remember, note and find things about a person, however it is said? With the real models and an invented person.

    .venv\\Scripts\\python.exe scripts\\memory_trial.py                       everything: tell, note, wait, restart, ask (several minutes)
    .venv\\Scripts\\python.exe scripts\\memory_trial.py --only note ask-en    some groups (see scripts/memory_scenarios.py)
    .venv\\Scripts\\python.exe scripts\\memory_trial.py --keep <folder>       go on with the data of an earlier run (asks only, by default)
    .venv\\Scripts\\python.exe scripts\\memory_trial.py --again               ... and the second set of questions, which the code was never tuned on

One process tells and orders, a second one asks: what is answered then was really kept on the disk. Each case is judged by code: words the
reply must or must not have, facts in the memory, notes in the vault, no drawing where none was asked for. For every case that
failed, the rule that took it, the thought and the prompt stand in the evidence of the run (scripts/read_evidence.py).

USER-TRIGGERED: it loads the real models, so Arnold should be closed. It works in a folder of its own (settings and the list of
models are copied, the notes are invented); Arnold's data folder, its conversations, the vault and the credential store are not
opened. Results go to arnold-trials/memory in the temporary folder.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
OUT = Path(tempfile.gettempdir()) / "arnold-trials" / "memory"      # not in the project: it may lie in a synced folder, and a sync put an old arnold.db-wal back beside a newer database (2026-12-30)
KEPT = {"reasoning": ("mode", "local", "effort", "think_limit_s", "max_tokens", "temperature"), "performance": ("level",), "cortex": None, "models": None}


THOUGHT = re.compile(r"(?i)\b(?:we|i) need (?:to )?(?:answer|respond|reply)\b|\bneed (?:to )?(?:answer|respond) (?:plainly|briefly)|(?<!the )(?<!a )(?<!an )\buser (?:moved|asks?|asked|has|is|wants?|said|says)\b|\bwe have memories\b")


class NoKeyring:
    """In place of Windows' credential store: nothing is read from it or written to it."""

    def get_password(self, *_a):
        return None

    def set_password(self, *_a):
        raise RuntimeError("not in a trial")

    def delete_password(self, *_a):
        return None


def prepare(folder: Path, search_model: str = "") -> None:
    """The settings that say how the models are loaded and asked, the list of models, and the invented notes."""
    from memory_scenarios import NOTES

    real = Path(os.environ["LOCALAPPDATA"]) / "Arnold"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(real / "models.json", folder / "models.json")
    whole = json.loads((real / "config.json").read_text(encoding="utf-8"))
    config = {part: {k: v for k, v in whole.get(part, {}).items() if keys is None or k in keys} for part, keys in KEPT.items()}
    config["reasoning"].update(mode="local", effort="medium")
    config.update(schema=whole.get("schema", 1), general={"greet_on_start": False, "autoload_model": False}, voice={"output": False, "input": False},
                  search={"mode": "off"}, knowledge={"path": str(folder / "notes")})
    config["memory"] = {"meaning_model": search_model}
    config["performance"].update(sleep=False, step_back=False)
    (folder / "config.json").write_text(json.dumps(config), encoding="utf-8")
    for name, text in NOTES.items():
        path = folder / "notes" / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def lines_of(folder: Path) -> dict[str, set]:
    """What stands in every note, line by line."""
    return {p.relative_to(folder).as_posix(): set(p.read_text(encoding="utf-8").splitlines()) for p in folder.rglob("*.md") if not any(part.startswith(".") for part in p.relative_to(folder).parts)}


class World:
    """Arnold's services without a window, on the trial's own folder."""

    def __init__(self) -> None:
        from PySide6.QtWidgets import QApplication

        from arnold.core import logsetup
        from arnold.core.credentials import CredentialStore
        from arnold.models.runtime import resolve_server
        from arnold.services import Services

        self.app = QApplication.instance() or QApplication([])
        logsetup.configure()
        self.s = s = Services(credentials=CredentialStore(backend=NoKeyring()))
        exe = resolve_server(s.config.get("reasoning.local.runtime_path", ""))
        s.governor.learn(exe)                            # as in the real app: how many layers go on the card
        self.wait(lambda: str(exe) in s.governor._believed, 25)
        s.start(scan_cache=False, migrate_legacy=False)
        ok, why = s.load_local_model(s.config.get("reasoning.local.model_key", ""))
        if not ok or not self.wait(lambda: s.runtime.state in ("ready", "failed"), 400) or s.runtime.state != "ready":
            raise SystemExit(f"The model did not load: {why} {s.runtime.error}")
        if s.config.get("cortex.enabled", True):
            self.wait(s.cortex.ready, 90)
        self.wait(lambda: s.knowledge.ready, 20)
        self.read_all()
        print(f"models ready: {s.runtime.load_info.get('gpu_layers')} layers on the card, small model {'ready' if s.cortex.ready() else 'NOT ready'}, search by meaning {'on' if s.meaning.ready() else 'off'}", flush=True)

    def read_all(self) -> None:
        """Until the search by meaning has read everything: in the app that happens in the pauses."""
        m = getattr(self.s, "meaning", None)
        if m is None or m.no_model:
            return
        self.wait(lambda: m.server.state in ("ready", "failed"), 60)
        m._timer.start(0)
        self.wait(lambda: False, 0.3)
        self.wait(lambda: not m.waiting and not m._working and not m._timer.isActive(), 60)

    def wait(self, done, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while not done() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        return bool(done())

    def say(self, text: str) -> dict:
        """One message and what became of it."""
        chat, vault = self.s.chat, Path(self.s.config.get("knowledge.path"))
        before = lines_of(vault)
        facts = {m["text"] for m in self.s.memory.memories(("accepted", "proposed"), 1000)}
        t0, first = time.monotonic(), []
        seen = chat.message_updated.connect(lambda _i: first.append(time.monotonic()) if not first and (chat.conversation.messages[-1].get("content") or "").strip() else None)
        chat.send(text)
        self.wait(lambda: not chat.busy, 180)
        self.wait(lambda: False, 0.4)                    # (the watcher of the notes, late signals)
        chat.message_updated.disconnect(seen)
        reply = chat.conversation.messages[-1]
        from arnold.visual import records

        if chat._no_opening or chat._plain_begin:
            print("!! the server refused begun replies: every message is thought about now, the times below are not Arnold's usual ones", flush=True)
        return {"reply": reply.get("content") or "", "first_s": round((first[0] if first else time.monotonic()) - t0, 1), "took_s": round(time.monotonic() - t0, 1),
                "visual": bool(records.of(reply)), "by": reply.get("backend"), "past": bool(reply.get("past")), "knowledge": [k["name"] for k in reply.get("knowledge") or []],
                "notes": {name: sorted(lines - before.get(name, set())) for name, lines in lines_of(vault).items() if lines - before.get(name, set())}, "learned": sorted({m["text"] for m in self.s.memory.memories(("accepted", "proposed"), 1000)} - facts),
                "chat": chat.conversation.id, "beside": chat._past.words if chat._past is not None and any(r.get("unasked") for r in chat._past.refs) else ""}


    def leave_alone(self, name: str, want: dict) -> dict:
        """What the keeper makes of the chats until now, and what is wrong with it."""
        keeper, store = self.s.keeper, self.s.memory
        chats = len(store.unread_chats(1000))
        self.s.chat.new_conversation()
        t0 = time.monotonic()
        if "diary" in want:                              # as if it were tomorrow: the page of a day is written when it is over
            from arnold.core import clock

            real = clock.local_now
            clock.local_now = lambda: real() + dt.timedelta(days=1)
        keeper.work_now()
        self.wait(lambda: not keeper.working, 600)
        if "diary" in want:
            clock.local_now = real
        took, now = time.monotonic() - t0, {state: [m["text"] for m in store.memories((state,), 1000)] for state in ("accepted", "proposed")}
        now["open"] = [t["text"] for t in store.threads()]
        cards = [store.card(c["id"]) for c in self.s.conversations.list()]
        bad = [f"does not know {w}" for w in want.get("facts", ()) if not any(re.search(w, f, re.I) for f in now["accepted"])]
        bad += [f"keeps {w}" for w in want.get("never", ()) for f in now["accepted"] + now["proposed"] if re.search(w, f, re.I)]
        bad += [f"{w} does not wait" for w in want.get("waits", ()) if any(re.search(w, f, re.I) for f in now["accepted"])]
        bad += [f"{w} is not open" for w in want.get("open", ()) if not any(re.search(w, t, re.I) for t in now["open"])]
        bad += [f"{w} is still open" for w in want.get("closed", ()) if any(re.search(w, t, re.I) for t in now["open"])]
        pages = [p["text"] + "".join(f"\n          I held: {t}" for t, _e in p["opinions"]) for p in store.diary()]
        bad += [f"the diary lacks {w}" for w in want.get("diary", ()) if not any(re.search(w, p, re.I) for p in pages)]
        bad += [f"the diary has {w}" for w in want.get("never", ()) if any(re.search(w, p, re.I) for p in pages)]
        print(f"\n{'FAIL' if bad else 'ok  '} away for {took:.0f} s with {chats} chats; {'; '.join(bad)}\n  knows   " + "\n          ".join(now["accepted"]) + "\n  waits   " + "\n          ".join(now["proposed"]) + "\n  open    " + "\n          ".join(now["open"])
              + "\n  cards   " + "\n          ".join(c["summary"] + (f" DECIDED {c['decisions']}" if c["decisions"] else "") for c in cards if c and c["summary"]) + "\n  diary   " + "\n          ".join(pages), flush=True)
        return {"group": name + "-away", "text": "(nobody is there)", "bad": bad, "reply": json.dumps(now, ensure_ascii=False), "first_s": round(took / max(1, chats), 1), "notes": {}, "learned": [], "visual": False}


def judge(case: dict, got: dict) -> list[str]:
    """What is wrong with it, in words."""
    bad, reply = [], got["reply"]
    if case.get("visual", False) is not None and got["visual"] != bool(case.get("visual", False)):
        bad.append("drew something" if got["visual"] else "drew nothing")
    for words in case.get("says", ()):
        if not re.search(words, reply, re.I):
            bad.append(f"does not say {words}")
    for words in case.get("never", ()):
        if re.search(words, reply, re.I):
            bad.append(f"says {words}")
    if THOUGHT.search(reply):
        bad.append("thinks aloud")
    if len(reply.split()) >= 4 and re.findall(r"\w+", reply.lower()) == re.findall(r"\w+", case["text"].lower()):
        bad.append("says the message back")
    if case.get("beside") == () and got["beside"]:
        bad.append("something came up by itself")
    bad += [f"{w} did not come up" for w in case.get("beside", ()) if not re.search(w, got["beside"], re.I)]
    if "note" in case:
        text = "\n".join([*got["notes"], *(line for lines in got["notes"].values() for line in lines)])
        if bool(got["notes"]) != bool(case["note"]):
            bad.append("wrote no note" if case["note"] else "wrote a note")
        elif case["note"]:
            bad += [f"the note lacks {w}" for w in case["note"] if not re.search(w, text, re.I)]
    for words in case.get("learned", ()):
        if not any(re.search(words, f, re.I) for f in got["learned"]):
            bad.append(f"did not learn {words}")
    if case.get("learned") == () and got["learned"]:
        bad.append(f"learned {got['learned']}")
    return bad


def run(groups: list[dict], folder: Path, out: Path) -> list[dict]:
    world, rows = World(), []
    try:
        for group in groups:
            print(f"\n== {group['name']}", flush=True)
            world.s.chat.new_conversation()
            for case in group["cases"]:
                if case.get("new"):
                    world.s.chat.new_conversation()
                got = world.say(case["text"])
                bad = judge(case, got)
                rows.append({"group": group["name"], "text": case["text"], "bad": bad, **got})
                print(f"{'FAIL' if bad else 'ok  '} {got['first_s']:>5} s  {case['text'][:90]}\n            -> {' '.join(got['reply'].split())[:200]}" + (f"\n            !! {'; '.join(bad)}" if bad else "") +
                      (f"\n            learned {got['learned']}" if got["learned"] else "") + (f"\n            notes {json.dumps(got['notes'], ensure_ascii=False)[:600]}" if got["notes"] else ""), flush=True)
            if group.get("away"):                        # nobody is there: what Arnold does then, now
                rows.append(world.leave_alone(group["name"], group["away"]))
                world.read_all()
    finally:
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        world.s.shutdown()
        world.wait(lambda: world.s.runtime.state in ("stopped", "failed"), 15)
    return rows


def main() -> int:
    from memory_scenarios import AGAIN, ASK, BY_ITSELF, BY_ITSELF_AGAIN, KEEP_ASK, KEEP_TELL, TELL

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", nargs="+", default=[], help="groups by their names")
    ap.add_argument("--keep", default="", help="the folder of an earlier run: its memory is asked")
    ap.add_argument("--again", action="store_true", help="the second set of questions instead of the first")
    ap.add_argument("--keeper", action="store_true", help="what is made of finished chats while nobody is there")
    ap.add_argument("--by-itself", action="store_true", help="what comes up though nobody asked, and the diary; with --keep")
    ap.add_argument("--search-model", default="", help="the file of the model that finds by meaning; without it the one in the library, if there is one")
    ap.add_argument("--phase", default="", help=argparse.SUPPRESS)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    tells, asks = (KEEP_TELL, KEEP_ASK) if args.keeper else (TELL, (BY_ITSELF_AGAIN if args.again else BY_ITSELF) if args.by_itself else AGAIN if args.again else ASK)
    which = ("-by-itself" if args.by_itself else "") + ("-again" if args.again else "")
    folder = Path(args.keep).resolve() if args.keep else OUT / time.strftime("%Y%m%d-%H%M%S")
    if args.phase:
        groups = [g for g in (tells if args.phase == "tell" else asks) if not args.only or g["name"] in args.only]
        run(groups, folder, folder / f"{args.phase}{which if args.phase == 'ask' else ''}.json")
        return 0
    known = [g["name"] for g in tells + asks]
    if any(n not in known for n in args.only):
        ap.error(f"groups: {', '.join(known)}")
    if not args.keep:
        prepare(folder, args.search_model)
    env = {**os.environ, "ARNOLD_DATA_DIR": str(folder), "QT_QPA_PLATFORM": "offscreen", "ARNOLD_AUDIO_OUTPUT": "fake", "PYTHONIOENCODING": "utf-8"}
    rows = []
    for phase, groups in (("tell", tells), ("ask", asks)):
        if args.only and not any(g["name"] in args.only for g in groups) or args.keep and phase == "tell" and not args.only:
            continue
        print(f"\n######## {phase} (a process of its own)", flush=True)
        subprocess.run([sys.executable, __file__, "--phase", phase, "--keep", str(folder), *(["--again"] if args.again else []), *(["--keeper"] if args.keeper else []), *(["--by-itself"] if args.by_itself else []), *(["--only", *args.only] if args.only else [])], env=env, stdin=subprocess.DEVNULL)
        done = folder / f"{phase}{which if phase == 'ask' else ''}.json"
        rows += json.loads(done.read_text(encoding="utf-8")) if done.is_file() else []
    print(f"\n{'group':<14} right     first word (median)")
    for name in dict.fromkeys(r["group"] for r in rows):
        of = [r for r in rows if r["group"] == name]
        print(f"{name:<14} {sum(not r['bad'] for r in of):>2} of {len(of):<3} {statistics.median(r['first_s'] for r in of):>5} s")
    print(f"{'all':<14} {sum(not r['bad'] for r in rows):>2} of {len(rows)}\ndata: {folder}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
