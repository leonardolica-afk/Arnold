"""Arnold's own notes (0.116): its memory as notes in the Library, and the owner's changes to them as memory. Everything told here is invented."""
from __future__ import annotations

import pytest

from arnold.core import learn
from arnold.core.memory import MemoryStore
from arnold.knowledge import gate, graph, own, recall
from arnold.knowledge.review import review
from test_knowledge_mind import known, vault  # noqa: F401 - an invented vault, open


@pytest.fixture
def store(tmp_path):
    s = MemoryStore(tmp_path / "brain.db")
    yield s
    s.close()


@pytest.fixture
def notes(qapp, store, known):  # noqa: F811
    known.index.sync()
    n = own.OwnNotes(known.config, store, known)
    yield n
    n.stop()


def text(vault, name):  # noqa: F811
    return (vault / "Arnold" / f"{name}.md").read_text(encoding="utf-8")


def change(known, name, old, new):  # noqa: F811
    path = f"Arnold/{name}.md"
    was = known.read(path)
    assert old in was.text
    known.write(path, was.text.replace(old, new), was.digest)


def facts(store):
    return [m["text"] for m in store.memories()]


TOLD = ["My favorite drink is cocoa.", "I like rowing.", "I live in Porto.", "I work as a carpenter.", "Always answer in short sentences."]


def tell(store, *said):
    for s in said:
        learn.learn(store, s, store.append_event("chat.user", s, conversation_id="c1"))


# -- a fact as a line ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("fact, kind, subject, words", [
    ("The user's favorite drink is cocoa. (Before: The user's favorite drink is tea.)", "semantic", own.FAVORITES, "Favorite drink: cocoa"),
    ("A bebida favorita do usu\u00e1rio \u00e9 guaran\u00e1.", "semantic", own.FAVORITES, "Bebida favorita: guaran\u00e1"), ("The user likes rowing and chess.", "semantic", own.TASTES, "Likes rowing and chess."),
    ("The user lives in Porto.", "semantic", own.PEOPLE, "Lives in Porto."), ("The user's sister is called Ana.", "semantic", own.PEOPLE, "The user's sister is called Ana."),
    ("The user works as a carpenter.", "semantic", own.WORK, "Works as a carpenter."), ("The user is building a boat in the garage.", "semantic", own.WORK, "Is building a boat in the garage."),
    ("The user wants Arnold's core to ask two models at once.", "semantic", own.WORK, "Wants Arnold's core to ask two models at once."), ("The user is interested in old maps.", "semantic", own.TASTES, "Is interested in old maps."),
    ("Never use emojis.", "procedural", own.WAYS, "Never use emojis."), ("The user wants Arnold to keep answers short.", "semantic", own.WAYS, "Wants Arnold to keep answers short."),
    ("The user's hobbies: rowing and chess.", "semantic", own.TASTES, "Hobbies: rowing and chess"), ("The server is in Lisbon.", "semantic", own.OTHER, "The server is in Lisbon.")])
def test_a_fact_has_its_note_and_its_words(fact, kind, subject, words):
    assert own.subject(kind, fact) == subject
    if words != "The user's sister is called Ana.":
        assert own.shown(fact) == words
    assert gate.plain(own.Known("m3", fact, subject, "2027-01-01").line.removeprefix("- ")) == own.shown(fact)


@pytest.mark.parametrize("words, before, fact", [
    ("Favorite drink: tea", "The user's favorite drink is cocoa.", "The user's favorite drink is tea."), ("Bebida favorita: ch\u00e1", "A bebida favorita do usu\u00e1rio \u00e9 guaran\u00e1.", "A bebida favorita do usu\u00e1rio \u00e9 ch\u00e1."),
    ("Likes rowing at night.", "The user likes rowing.", "The user likes rowing at night."), ("Favorite color: green", "", "The user's favorite color is green."), ("Plays the cello", "", "The user plays the cello."),
    ("The shop closes at six", "", "The shop closes at six."), ("Gosta de remar", "O usu\u00e1rio gosta de xadrez.", "O usu\u00e1rio gosta de remar.")])
def test_a_line_of_the_owner_is_a_fact_again(words, before, fact):
    assert own.meant(words, before) == fact


# -- from the memory into the notes ----------------------------------------------------------------------------------------
def test_what_arnold_learns_stands_in_notes_of_its_own(notes, store, vault, known):  # noqa: F811
    before = {p: p.read_bytes() for p in vault.rglob("*.md")}
    tell(store, *TOLD)
    notes.sync()
    assert "- Favorite drink: cocoa *(told, 20" in text(vault, "Favorites") and "- Likes rowing." in text(vault, "Hobbies and tastes")
    assert "Lives in Porto." in text(vault, "People and home") and "carpenter" in text(vault, "Work and projects") and "short sentences" in text(vault, "How things should be done")
    front = text(vault, "What Arnold knows")
    assert "[[Arnold/Favorites|Favorites]]: 1 line" in front and "[[Home]]" in front and "Other things" not in front
    assert all(p.read_bytes() == old for p, old in before.items())                       # nothing of the owner's was touched
    assert not (vault / "Arnold" / "Other things.md").exists()


def test_a_second_look_writes_nothing(notes, store, vault):  # noqa: F811
    tell(store, *TOLD)
    notes.sync()
    stamps = {p: p.stat().st_mtime_ns for p in (vault / "Arnold").iterdir()}
    notes.sync()
    notes.write_out()
    assert {p: p.stat().st_mtime_ns for p in (vault / "Arnold").iterdir()} == stamps and len(facts(store)) == len(TOLD)


def test_a_correction_changes_the_line_and_what_is_forgotten_leaves_no_trace(notes, store, vault, known):  # noqa: F811
    tell(store, *TOLD)
    notes.sync()
    change(known, "Favorites", "One favorite a line.", "One favorite a line. Mine!")
    tell(store, "I lied, my favorite drink is ginger beer")
    notes.write_out()
    assert "Favorite drink: ginger beer" in text(vault, "Favorites") and "cocoa" not in text(vault, "Favorites") and "Mine!" in text(vault, "Favorites")
    assert not any("cocoa" in f.read_text(encoding="utf-8") for _t, f in known.files.versions("Arnold/Favorites.md"))
    store.forget_conversation("c1")
    notes.write_out()
    assert not any(word in p.read_text(encoding="utf-8") for p in (vault / "Arnold").iterdir() for word in ("ginger", "Porto", "carpenter", "rowing"))


def test_what_was_left_open_stands_there_until_it_is_settled(notes, store, vault, known):  # noqa: F811
    event = store.append_event("chat.user", "I still have to oil the saw", conversation_id="c2")
    store.add_thread("The user still wants to oil the saw.", event)
    store.add_thread("The user wants to know the weather today.", event)
    notes.sync()
    assert "oil the saw" in text(vault, "Still open") and "weather" not in text(vault, "Still open")
    line = next(r for r in text(vault, "Still open").split("\n") if "oil" in r)
    change(known, "Still open", line + "\n", "")
    notes.sync()
    assert [t["text"] for t in store.threads()] == ["The user wants to know the weather today."] and "oil" not in text(vault, "Still open")


# -- from the notes into the memory ----------------------------------------------------------------------------------------
def test_what_the_owner_changes_takes_out_or_adds_is_known(notes, store, vault, known):  # noqa: F811
    tell(store, *TOLD)
    notes.sync()
    heard = []
    notes.took.connect(lambda *n: heard.append(n))
    change(known, "Favorites", "Favorite drink: cocoa", "Favorite drink: tea")
    change(known, "Hobbies and tastes", f"## {own.LINES}\n", f"## {own.LINES}\n- Plays the cello\n")
    line = next(r for r in text(vault, "People and home").split("\n") if "Porto" in r)
    change(known, "People and home", line + "\n", "")
    change(known, "How things should be done", f"## {own.LINES}\n", f"## {own.LINES}\n- Never use tables\n")
    notes.sync()
    assert heard == [(2, 1, 1)]
    assert "The user's favorite drink is tea." in facts(store) and "The user plays the cello." in facts(store) and not any("Porto" in f for f in facts(store))
    assert [m["text"] for m in store.memories() if m["kind"] == "procedural"][0] == "Never use tables."
    assert "Plays the cello. *(told" in text(vault, "Hobbies and tastes") and "^m" in text(vault, "Hobbies and tastes")
    notes.sync()
    assert len(heard) == 1


def test_a_line_just_being_typed_waits_and_is_not_written_over(notes, store, vault, known):  # noqa: F811
    tell(store, *TOLD)
    notes.sync()
    change(known, "Favorites", "Favorite drink: cocoa", "Favorite drink: coc")
    change(known, "Favorites", f"## {own.LINES}\n", f"## {own.LINES}\n- Favorite bo\n")
    tell(store, "My favorite film is Momo.")
    notes.write_out()
    now = text(vault, "Favorites")
    assert "Favorite drink: coc *" in now and "- Favorite bo\n" in now and "Favorite film: Momo" in now and "The user's favorite drink is cocoa." in facts(store)
    change(known, "Favorites", "Favorite drink: coc *", "Favorite drink: cocoa with milk *")
    change(known, "Favorites", "- Favorite bo\n", "- Favorite book: Ronja\n")
    notes.sync()
    assert {"The user's favorite drink is cocoa with milk.", "The user's favorite book is Ronja.", "The user's favorite film is Momo."} <= set(facts(store))


def test_a_line_added_by_hand_takes_the_place_of_the_old_answer(notes, store, vault, known):  # noqa: F811
    tell(store, *TOLD)
    notes.sync()
    change(known, "Favorites", f"## {own.LINES}\n", f"## {own.LINES}\n- Favorite drink: tea\n")
    notes.sync()
    assert "cocoa" not in text(vault, "Favorites") and text(vault, "Favorites").count("Favorite drink") == 1


def test_a_note_that_is_gone_or_half_there_makes_nobody_forget(notes, store, vault, known):  # noqa: F811
    tell(store, *TOLD)
    notes.sync()
    (vault / "Arnold" / "Favorites.md").unlink()
    known.index.sync()
    notes.sync()
    assert len(facts(store)) == len(TOLD) and "Favorite drink: cocoa" in text(vault, "Favorites")
    (vault / "Arnold" / "Favorites.md").write_text("", encoding="utf-8")
    known.index.sync()
    notes.sync()
    assert len(facts(store)) == len(TOLD) and text(vault, "Favorites") == ""              # not Arnold's any more: left as it is


def test_a_new_memory_learns_from_the_notes_and_forgets_nothing(qapp, notes, store, vault, known, tmp_path):  # noqa: F811
    """A second computer with the same vault, or a memory that was lost: its numbers mean other things."""
    tell(store, *TOLD)
    notes.sync()
    other = MemoryStore(tmp_path / "other.db")
    other.add_memory("The user likes snow.", status="accepted")
    (known.data / "own.json").unlink()
    second = own.OwnNotes(known.config, other, known)
    second.sync()
    got = facts(other)
    assert {"The user's favorite drink is cocoa.", "The user likes rowing.", "The user lives in Porto.", "The user likes snow."} <= set(got) and len(got) == len(TOLD) + 1
    notes.sync()                                                                          # and back again on the first
    assert set(f for f in facts(store)) >= {"The user's favorite drink is cocoa.", "The user likes snow."} and len(facts(store)) == len(TOLD) + 1
    other.close()


def test_a_secret_written_into_a_note_is_not_learned(notes, store, vault, known):  # noqa: F811
    tell(store, *TOLD)
    notes.sync()
    change(known, "Favorites", f"## {own.LINES}\n", f"## {own.LINES}\n- password: hunter2hunter2\n")
    notes.sync()
    assert len(facts(store)) == len(TOLD) and "- password: hunter2hunter2\n" in text(vault, "Favorites")


def test_switched_off_nothing_is_written(notes, store, vault, known):  # noqa: F811
    known.config.set("knowledge.own", False)
    tell(store, *TOLD)
    notes.sync()
    assert not (vault / "Arnold").exists()


def test_every_change_of_the_memory_is_written_by_itself_a_moment_later(notes, store):
    notes._soon.stop()
    for do in (lambda: tell(store, TOLD[0]), lambda: store.set_memory_status(1, "rejected"), lambda: store.edit_memory(1, "x"), lambda: store.forget_conversation("c1")):
        do()
        assert notes._soon.isActive()
        notes._soon.stop()


# -- beside the owner's notes ------------------------------------------------------------------------------------------------
def test_arnolds_notes_are_joined_with_the_owners_on_the_map(notes, store, known):  # noqa: F811
    tell(store, *TOLD, "I like stop motion films.")
    notes.sync()
    lines = known.own_lines()
    g = graph.build(known.index, True, [(m["id"], m["text"], lines.get(f"m{m['id']}", "")) for m in store.memories() if m["kind"] == "semantic"])
    names = [d.name for d in g.dots]
    at = names.index(own.FRONT)
    assert g.arnold == at and not any(d.name == graph.ARNOLD and not d.path for d in g.dots)
    joined = {names[b] for a, b in g.lines if a == at}
    assert {"Home", "Favorites", "Hobbies and tastes"} <= joined
    assert "Skills" in {names[b] for a, b in g.lines if names[a] == "Hobbies and tastes"}      # the note of the owner's that this is about
    assert all(g.dots[f.at].path.startswith("Arnold/") for f in g.facts)
    assert {d.group for d in g.dots if d.path.startswith("Arnold/")} == {graph.WROTE} and g.dots[names.index("Home")].group != graph.WROTE


def test_before_there_is_a_note_arnold_is_joined_with_the_index_note(known):  # noqa: F811
    g = graph.build(known.index, True, [(1, "The user likes snow.", "")])
    assert g.arnold >= 0 and [g.dots[b].name for a, b in g.ties if a == g.arnold] == ["Home"]


def test_they_are_not_told_twice_and_hold_nothing_up(notes, store, known):  # noqa: F811
    tell(store, *TOLD)
    notes.sync()
    for asked in ("what is my favorite drink?", "what do you know about me?", "where do I live, in Porto?"):
        assert not any(p.path.startswith("Arnold/") for p in recall.find(known.index, asked))
    assert gate.judge(known.index, "The user lives in Lisbon.").verdict == gate.NEW       # Arnold's own line is no reason against it
    assert not any(f.path.startswith("Arnold/") or f.other.startswith("Arnold/") for f in review(known.index))


def test_a_suggestion_only_where_it_belongs_to_a_note_or_comes_back_again_and_again(notes, known, vault):  # noqa: F811
    assert known.consider(["The user likes rowing at dawn."], gate.TOLD) == 0
    assert known.consider(["The user likes rowing at dawn."], gate.INFERRED) == 1
    assert known.config.get("knowledge.own", True)
    asked = known.proposals()[0]
    assert asked["note"] == "My hobbies and tastes.md" and not (vault / asked["note"]).exists()
    known.accept(asked["id"])
    assert "rowing at dawn" in (vault / asked["note"]).read_text(encoding="utf-8")


def test_the_mark_of_a_line_is_not_shown():
    from arnold.ui.note_editor import _MARK
    assert _MARK.sub("", "- Likes rowing. *(told, 2027-01-01)* ^m12").rstrip().endswith("*") and _MARK.sub("", "x ^2 is a square") == "x ^2 is a square"


def test_no_to_a_new_note_is_remembered(notes, known, vault):  # noqa: F811
    known.consider(["The user has a parrot called Rio."], gate.INFERRED)
    known.dismiss(known.proposals()[0]["id"])
    known._waiting = None                                              # as after a start
    assert known.consider(["The user has a parrot called Rio."], gate.INFERRED) == 0 and not (vault / "My people and home.md").exists()


def test_the_model_is_told_who_keeps_these_notes(known):  # noqa: F811
    from types import SimpleNamespace

    from arnold.knowledge import turn
    services = SimpleNamespace(knowledge=known, config=known.config)
    assert turn.OWN in turn.guide(services) and turn.HANDS_OFF in turn.guide(services)
    known.config.set("knowledge.own", False)
    assert turn.OWN not in turn.guide(services)


@pytest.mark.parametrize("text", ["can you keep notes of your own about me?", "do you keep your own notes?", "could you make a note of your own about me", "voc\u00ea pode criar notas pr\u00f3prias sobre mim?"])
def test_asking_for_its_own_notes_orders_no_note_of_the_owners(text):
    from arnold.knowledge import scribe
    assert scribe.wish(text) is None
    assert scribe.wish("can you keep a note about the boat?") == "the boat"
