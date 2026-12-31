"""Does Arnold still find the right thing when it knows a lot? Months of an invented life, no big model, about a minute.

    .venv\\Scripts\\python.exe -X utf8 scripts\\memory_scale.py --search-model <gguf>          20, 100 and 400 facts, with the search by meaning
    .venv\\Scripts\\python.exe -X utf8 scripts\\memory_scale.py                                 ... with words alone
    .venv\\Scripts\\python.exe -X utf8 scripts\\memory_scale.py --set fresh                      the questions the code was never tuned on
    .venv\\Scripts\\python.exe -X utf8 scripts\\memory_scale.py --show                           every miss and everything that came up wrongly

What ``scripts/memory_trial.py`` tells is some thirty sentences; there every fact fits into the prompt and nothing competes. Here the same life
stands among people with pets, boats and instruments of their own. It looks at what a model WOULD be given (the facts and the earlier
talks), so it says where the code fails, not how the model puts it. In a temporary folder; Arnold's own data is not opened.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import statistics
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

# (what was said, what is known since)
LIFE = [
    ("well, i like playing guitar, draughts and collecting old coins, and i like to draw", "The user likes playing guitar, draughts and collecting old coins, and likes to draw."),
    ("My sister Nora stays with me every August.", "The user's sister Nora stays with the user every August."),
    ("My sister Nora can't eat shellfish.", "The user's sister Nora cannot eat shellfish."),
    ("I sold the car last month, so I go everywhere by bike now.", "The user sold the car last month and now goes everywhere by bike."),
    ("I'm building a small wooden boat in the garage. I named it Patience.", "The user is building a small wooden boat in the garage and named it Patience."),
    ("We have two cats, Pixel and Byte. Pixel is the troublemaker.", "The user has two cats, Pixel and Byte, and Pixel is the troublemaker."),
    ("my back hurts when I sit for long so I bought a standing desk", "The user's back hurts when they sit for long, so the user bought a standing desk."),
    ("For the boat I decided on larch for the planks, because oak was too heavy.", "The user decided to use larch for the planks of the boat Patience because oak was too heavy."),
    ("faz uns três meses que comecei a estudar violoncelo", "O usuário começou a estudar violoncelo há uns três meses."),
    ("não como carne desde 2020, mas peixe eu ainda como", "O usuário não come carne desde 2020, mas ainda come peixe."),
    ("minha filha Clara começa na escola nova em fevereiro", "O usuário tem uma filha chamada Clara que começa numa escola nova em fevereiro."),
    ("The paint for the boat is Harbour Blue, two coats, with a day between them.", "The user plans to paint the boat Patience with Harbour Blue in two coats, with a day between the coats."),
    ("I water the tomatoes on Mondays and Thursdays.", "The user waters the tomatoes on Mondays and Thursdays."),
    ("Meu dentista é na rua das Laranjeiras e só atende de manhã.", "O usuário tem um dentista na rua das Laranjeiras que só atende de manhã."),
    ("o seguro da casa vence em março", "O seguro da casa do usuário vence em março."),
    ("the ladder is at my neighbour's", "The user's ladder is at the neighbour's."),
    ("remember that I park the bike behind the shed", "The user parks the bike behind the shed."),
    ("I am a carpenter and restore old furniture.", "The user is a carpenter and restores old furniture."),
    ("my handwriting is awful, nobody can read the notes I make", "The user has awful handwriting that nobody can read in the notes they make."),
]
PEOPLE = "Martin Ines Oskar Paula Henrik Livia Tomas Greta Bruno Sofia Walter Alma Diego Ruth Felix Marta Anton Julia Kaspar Helena".split()
WHO = ["colleague", "cousin", "neighbour", "old friend", "uncle", "aunt", "climbing partner", "former teacher", "landlord", "godson"]
THEIRS = [("has a dog called {pet}", "Rex Luna Bolt Momo Figo Nala Otto Kira Balu Tilly".split()), ("plays the {x}", "trumpet harp clarinet accordion banjo oboe drums flute tuba piano".split()),
          ("lives in {x}", "Turin Bergen Porto Ghent Graz Lyon Vigo Malmo Cork Basel".split()), ("works as a {x}", "nurse pilot baker lawyer welder florist translator judge plumber tailor".split()),
          ("cannot eat {x}", "gluten peanuts lactose strawberries eggs soy celery sesame mustard lupin".split()), ("has a sailing boat called {pet}", "Aurora Zephyr Marlin Juno Saga Comet Skua Orion Vega Ondine".split()),
          ("collects {x}", "stamps clocks postcards minerals thimbles vinyl beetles spoons maps coins".split())]
THINGS = "kayak telescope lawnmower violin printer teapot compass lantern suitcase microscope skateboard aquarium backpack thermostat wheelbarrow camera tent sledge bookcase radio".split()
PLACES = ["in the cellar", "in the attic", "under the stairs", "at the office", "in the hall cupboard", "at the summer house", "in the van", "beside the boiler", "on the balcony", "at the repair shop"]
COLOURS = "green red grey yellow orange white black brown silver purple".split()
HABITS = [("goes swimming on {d}", "I go swimming on {d}."), ("calls the accountant on {d}", "I call the accountant on {d}."), ("bakes pizza on {d}", "I bake pizza on {d}."), ("cleans the windows on {d}", "I clean the windows on {d}.")]


def others(n: int) -> list[tuple[str, str]]:
    """``n`` more things that were said and are known: people of the owner's life with what is theirs, and the owner's other things."""
    out = []
    for i in range(max(n, 1) * 2):
        k, r = i % 5, i // 5
        if k < 3:
            person, who = PEOPLE[r % 20], WHO[(r % 20) % 10]
            how, values = THEIRS[(r * 3 + k) % 7]
            said = how.format(pet=values[(r + k) % 10], x=values[(r + k) % 10])
            out.append((f"My {who} {person} {said}.", f"The user's {who} {person} {said}."))
        elif k == 3:
            thing, place, colour = THINGS[r % 20], PLACES[(r * 7 + r // 20) % 10], COLOURS[(r * 3 + r // 20) % 10]
            out.append((f"I keep the {colour} {thing} {place}.", f"The user keeps the {colour} {thing} {place}."))
        else:
            theirs, mine = HABITS[r % 4]
            month = "January February March April May June July August September October November December".split()[(r // 4) % 12]
            out.append((mine.format(d=f"Wednesdays in {month}"), f"The user {theirs.format(d=f'Wednesdays in {month}')}."))
    return list(dict.fromkeys(out))[:n]


def asked(which: str) -> tuple[list[dict], list[str]]:
    """(questions with what must be found, remarks and questions about the world beside which nothing may stand)."""
    import memory_scenarios as M

    if which == "fresh":
        return M.SCALE_FRESH, M.SCALE_FRESH_AWAY
    known = "\n".join(s + "\n" + f for s, f in LIFE)
    cases = [c for g in M.ASK[:2] + M.AGAIN[:2] for c in g["cases"] if all(re.search(w, known, re.I) for w in c["says"])]
    return cases, [c["text"] for g in (*M.BY_ITSELF, *M.BY_ITSELF_AGAIN) if g["name"] in ("stays-away", "away-again") for c in g["cases"]]


def world(app, folder: Path, facts: int, model: str):
    """A memory of so many facts, each told in a chat of its own, and the search by meaning over it."""
    from arnold.core.config import ConfigStore
    from arnold.core.memory import MemoryStore
    from arnold.past.meaning import Meaning

    store, life = MemoryStore(folder / f"{facts}.db"), [(said, fact, "life") for said, fact in LIFE]
    more = [(said, fact, "other") for said, fact in others(facts - len(LIFE))]
    step = max(1, len(more) // len(life))                 # the life stands spread among the rest
    for i, one in enumerate(life):
        more.insert(min(len(more), i * (step + 1)), one)
    first = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=120)
    for i, (said, fact, whose) in enumerate(more):
        stamp, chat = (first + dt.timedelta(days=100 * i / len(more))).replace(microsecond=0).isoformat(), f"{whose}{i}"
        event = store.append_event("chat.user", said, conversation_id=chat, ref=f"{chat}-u", ts=stamp)
        store.append_event("chat.assistant", "Got it.", conversation_id=chat, ref=f"{chat}-a", ts=stamp)
        store.add_memory(fact, "semantic", status="accepted", sources=[event])
    cfg = ConfigStore()
    cfg.set("memory.meaning_model", model)
    s = SimpleNamespace(memory=store, config=cfg, registry=SimpleNamespace(entries=lambda: []), knowledge=None)
    s.chat = SimpleNamespace(busy=False, s=s, memory=store, _subject="", conversation=SimpleNamespace(id="now", messages=[]))
    s.meaning = Meaning(s)
    if model:
        s.meaning.start()
        wait(app, lambda: s.meaning.server.state in ("ready", "failed"), 60)
        s.meaning._timer.start(0)
        wait(app, lambda: False, 0.3)
        wait(app, lambda: not s.meaning.waiting and not s.meaning._working and not s.meaning._timer.isActive(), 240)
    return s


def wait(app, done, seconds: float) -> None:
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)


def given(s, text: str) -> tuple[list[str], str, list[str], float]:
    """(the facts, the words beside the message, the chats those are from, the milliseconds it took) for a message in a new chat."""
    from arnold import turn_prompt
    from arnold.past import turn

    began = time.perf_counter()
    facts = turn_prompt.facts_for(s.chat, text)[1]
    look = turn.look(s.chat, text, "local")
    return facts, look.words if look else "", [r["conversation_id"] for r in look.refs] if look else [], (time.perf_counter() - began) * 1000


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--search-model", default="")
    ap.add_argument("--sizes", nargs="+", type=int, default=[20, 100, 400])
    ap.add_argument("--set", choices=("known", "fresh"), default="known")
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cases, quiet = asked(args.set)
    with tempfile.TemporaryDirectory(prefix="arnold-scale-", ignore_cleanup_errors=True) as tmp:
        os.environ["ARNOLD_DATA_DIR"] = tmp
        from PySide6.QtCore import QCoreApplication

        app = QCoreApplication([])
        print(f"{len(cases)} questions, {len(quiet)} remarks; search by meaning {'on' if args.search_model else 'off'}")
        for size in args.sizes:
            s, began = world(app, Path(tmp), size, args.search_model), time.monotonic()
            life = {fact for _said, fact in LIFE}
            right, letters, took, missed, wrong, theirs = 0, [], [], [], [], 0
            for c in cases:
                facts, words, chats, ms = given(s, c["text"])
                own = [f for f in facts if f in life] + [f for f in life if f"- {f}" in words] + [LIFE_SAID[x] for x in _said(s, chats) if x in LIFE_SAID]
                ok = all(re.search(w, "\n".join(own), re.I) for w in c["says"])
                right += ok
                missed += [] if ok else [c["text"]]
                letters.append(sum(map(len, facts)) + len(words))
                took.append(ms)
            for text in quiet:
                facts, words, _chats, _ms = given(s, text)
                if facts or words:
                    wrong.append((text, facts[:3], re.findall(r"The user: (.*)", words)[:2]))
            print(f"{size:>4} facts: the right thing is there for {right:>2} of {len(cases)}; something beside {len(wrong):>2} of {len(quiet)} remarks; {statistics.median(letters):.0f} letters (at most {max(letters)}), {statistics.median(took):.0f} ms (at most {max(took):.0f})")
            if args.show:
                print("     missed: " + "; ".join(missed), *(f"     beside {t!r}: {f} {q}" for t, f, q in wrong), sep="\n")
            s.meaning.shutdown()
            wait(app, lambda: s.meaning.server.state in ("stopped", "failed"), 10)
            s.memory.close()
    return 0


LIFE_SAID = {said: said + " " + fact for said, fact in LIFE}


def _said(s, chats: list[str]) -> list[str]:
    return [e["text"] for c in chats for e in s.memory.events(conversation_id=c, kinds=("chat.user",))]


if __name__ == "__main__":
    raise SystemExit(main())
