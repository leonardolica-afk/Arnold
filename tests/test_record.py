"""Arnold Updates: the record of its own development, its database, what the two minds are told and what is drawn."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from helpers import FakeOpenAI, FakeRuntime, instructions, pump, wait_until

from arnold.chat import ChatSession
from arnold.core import about
from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from arnold.record import ahead, anatomy, complete, entries, speak, story
from arnold.record import turn as self_turn
from arnold.record.library import Library
from arnold.record.model import KINDS
from arnold.record.titles import TITLES
from arnold.visual import planner, sets
from arnold.visual.spec import checked_proposal

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def lib():
    library = Library()
    yield library
    library.close()


# -- the entries -------------------------------------------------------------------------------------------------------
def test_every_visual_of_the_record_is_valid_and_ready_for_the_stage():
    titles = 0
    for entry in entries.every():
        for spec in entry.visuals:
            assert checked_proposal(spec) == spec, entry.id
            titles += 1
    assert titles > 200


def test_the_entries_are_complete_and_their_links_are_alive():
    known = entries.by_id()
    assert len(known) == len(entries.every())
    for e in entries.every():
        assert e.kind in KINDS and e.title and len(e.plain) > 40, e.id
        assert all(i in known for i in e.see), (e.id, e.see)
        assert "://" not in e.plain + e.deep, e.id
        if e.kind not in ("retired", "version") and e.version not in ("0", "0.0"):
            assert all((ROOT / f).exists() for f in e.files), (e.id, e.files)
        if e.kind == "decision":
            assert e.before and e.why and e.cost, e.id


def test_every_version_has_a_name_of_its_own():
    """A new version gets a line in ``record/titles.py``: its first change is rarely a good name."""
    versions = {v for v, _d, _n in about.CHANGELOG}
    assert set(TITLES) == versions, versions ^ set(TITLES)
    assert len(set(TITLES.values())) == len(TITLES) and all(len(n) <= 50 for n in TITLES.values())


def test_an_entry_called_exactly_that_comes_first(lib):
    assert lib.search("memory")[0][0].id == "part.memory"
    assert lib.search("The vault")[0][0].id == "part.vault"


def test_every_version_since_the_first_has_an_entry_a_chapter_and_its_own_picture_of_arnold():
    versions = [v for v, _d, _n in about.CHANGELOG]
    assert [e.version for e in entries.of_kind("version")] == versions or {e.version for e in entries.of_kind("version")} == set(versions)
    for ver in versions:
        assert entries.chapter_of(ver) in entries.by_id(), ver
        drawn = anatomy.at(ver)
        assert drawn["kind"] == "system" and ver in drawn["title"]
    parts = [len(anatomy.at(v)["parts"]) for v in sorted(versions, key=anatomy.key)]
    assert parts == sorted(parts) and parts[0] < parts[-1]              # it grew, and nothing appears before it was built


def test_the_record_does_not_name_its_owner():
    text = " ".join(" ".join((e.title, e.plain, e.deep, e.before, e.why, e.cost, e.ask)) for e in entries.every()).lower()
    assert not re.search(r"\blica\b|leonardo|@|c:\\users", text)


# -- the database ------------------------------------------------------------------------------------------------------
def test_the_database_is_built_again_when_the_entries_change(tmp_path, monkeypatch):
    path = tmp_path / "record.db"
    first = Library(path)
    assert first.search("vault")[0][0].id == "part.vault" and not first.in_memory
    first.close()
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == len(entries.every())
        db.execute("DELETE FROM entries_fts")
        db.execute("UPDATE meta SET value='older' WHERE key='fingerprint'")
    db.close()
    again = Library(path)
    assert again.search("vault")[0][0].id == "part.vault"
    again.close()


def test_a_database_that_cannot_be_opened_is_kept_in_memory(tmp_path):
    (tmp_path / "record.db").write_bytes(b"this is no database at all" * 100)
    library = Library(tmp_path / "record.db")
    assert library.search("vault")[0][0].id == "part.vault" and library.in_memory
    library.close()


def test_its_questions_take_turns(tmp_path):
    library = Library(tmp_path / "record.db")
    ideas = [e for e in entries.of_kind("idea") if e.ask]
    asked = [library.next_question(ideas) for _ in range(len(ideas))]
    assert len(set(asked)) == len(ideas) > 2
    library.close()
    library = Library(tmp_path / "record.db")                           # remembered over a restart
    assert library.next_question(ideas) == asked[0]
    library.close()


# -- is it about Arnold? -----------------------------------------------------------------------------------------------
MINE = """tell me about your architecture|how do you work?|why did you stop saying let me think about that?|what was your first version like?|what would you improve about yourself?|
explain yourself to my grandmother|what changed in 0.33?|compare 0.10 and 0.62 of yourself|what are the next stages of your development?|how does your memory work, technically?|
what technologies have you abandoned?|what is your weakest part?|who are you?|why can't you run code?|how do you protect my data?|let's discuss your architecture|tell me about your eye|
why do you use two models?|what is Arnold?|introduce yourself|do you still use Laya?|why don't you remember our old conversations?|o que você mudaria em você?|apresente-se|como você funciona?|conte sua história"""
OTHER = """what is the capital of france|how do you make bread?|how do you work out a percentage?|how do you remember the order of the planets?|why do you use yeast in bread?|what do you think about glass?|
why do you need a passport?|how do you train a model?|tell me about the memory of elephants|how does memory work?|how does a neural network work?|draw the architecture of a cathedral|
what is your opinion on climate change?|como funciona um motor?|how do you fix a slow computer|why do you say that?|are you sure?|do you have a recipe for bread?|what is Arnold Schwarzenegger famous for?|
tell me about the history of rome|explain quantum physics to my grandmother|can you explain how bicycles work, in your own words?"""


@pytest.mark.parametrize("text", [t.strip() for t in MINE.split("|")])
def test_questions_about_arnold(text):
    assert speak.subject(text) == text


@pytest.mark.parametrize("text", [t.strip() for t in OTHER.split("|")])
def test_questions_about_the_world(text):
    assert speak.subject(text) == ""


def test_a_short_follow_up_goes_on_about_arnold_and_a_new_subject_does_not():
    assert speak.subject("why?", ["tell me about your eye"]) == "tell me about your eye\nwhy?"
    assert speak.subject("in more detail, please", ["how do you work?", "and the voice?"]) == "how do you work?\nin more detail, please"
    assert speak.subject("what is the capital of france", ["tell me about your eye"]) == ""
    assert speak.subject("why?", ["tell me about your eye", "what is the capital of france"]) == ""


@pytest.mark.parametrize("text, how", [("explain yourself to my grandmother", "simple"), ("how do you work, in plain words", "simple"), ("how do you work?", "normal"),
                                       ("how does your memory work, technically?", "deep"), ("how do you work?\nin more detail", "deep"), ("in depth: your vault\nsimpler, please", "simple"),
                                       ("explique sua arquitetura em detalhes", "deep"), ("explique sua memória de forma fácil", "simple")])
def test_how_deep_an_answer_goes(text, how):
    assert speak.depth(text) == how


# -- which entries -----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, first", [
    ("tell me about your eye", "part.eye"), ("how does your memory work?", "part.memory"), ("como funciona sua memória?", "part.memory"), ("what is your vault?", "part.vault"),
    ("why did you stop saying let me think about that?", "retired.fillers"), ("why can't you run code?", "decision.data-not-code"), ("why do you use two models?", "decision.second-mind"),
    ("how do you decide which model draws?", "decision.right-hands"), ("what was your first version like?", "chapter.sketch"), ("what changed in 0.33?", "version.0.33"),
    ("why don't you remember our old conversations?", "next.recall"), ("how do you protect my data?", "scope.privacy"), ("what would you improve about yourself?", "idea.calibrate"),
    ("what technologies have you abandoned?", "retired.one-file"), ("what's new since last time?", f"version.{about.VERSION}"), ("tell me about your performance dial", "part.governor")])
def test_a_question_finds_its_entry(lib, text, first):
    assert speak.find(text, lib).entries[0].id == first


def test_two_versions_are_drawn_side_by_side(lib):
    titles = [v["title"] for v in speak.views("compare 0.62 and 0.10 of yourself", lib)]
    assert titles[:2] == ["Arnold at 0.10", "Arnold at 0.62"]


def test_every_sample_question_has_a_picture_and_none_comes_twice(lib):
    for text in (t.strip() for t in MINE.split("|")):
        found = speak.views(text, lib)
        assert found and len({v["title"] for v in found}) == len(found) <= 3, text
    first = [v["title"] for v in speak.views("tell me about your eye", lib)]
    assert not set(first) & {v["title"] for v in speak.views("tell me about your eye\nwhy?", lib, shown=first)}


# -- what the minds are told -------------------------------------------------------------------------------------------
def test_the_big_mind_is_told_as_much_as_was_asked_for(lib):
    plain, deep = speak.for_core("how does your memory work, in simple words?", lib), speak.for_core("how does your memory work, technically?", lib)
    assert "Part: Memory" in plain and "Part: Memory" in deep
    assert "src/arnold/core/memory.py" in deep and "src/arnold" not in plain and "no jargon" in plain
    for text in MINE.split("|"):
        assert len(speak.for_core(text.strip(), lib)) <= speak.CORE_ROOM + 700
        assert len(speak.for_core(text.strip(), lib, 2400)) <= 2400 + 700


def test_a_discussion_takes_a_side_and_asks_something(lib):
    told = speak.for_core("what would you improve about yourself?", lib)
    assert "Take a side" in told and "strongest argument against it" in told and "A question you would like answered" in told
    assert "Take a side" not in speak.for_core("tell me about your eye", lib)


def test_a_slow_model_or_a_small_context_gets_less(lib):
    text = "how do you work, technically?"
    full = self_turn.for_core(text, lib)
    assert len(self_turn.for_core(text, lib, context_tokens=4096)) < 0.6 * len(full)
    assert len(self_turn.for_core(text, lib, speed=1.9)) < 0.6 * len(full) and len(full) < 9200
    assert "You cannot yet: switch api models by itself" in full and "bring up the past" not in full and about.VERSION in full


def test_the_small_mind_gets_one_or_two_entries_in_plain_words(lib):
    told = speak.for_cortex("tell me about your eye", lib)
    assert told.startswith("The eye:") and len(told) <= speak.CORTEX_ROOM + 80 and "src/" not in told


# -- the introduction --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("portuguese", [False, True])
def test_the_introduction_is_for_somebody_who_knows_nothing(portuguese):
    spec, says, beats = speak.tour(portuguese)
    assert checked_proposal(spec) == spec and len(sets.views(spec)) == 4
    assert [b["panel"] for b in beats] == [0, 1, 2, 3] and all(0 <= b["at"] < len(says) for b in beats)
    assert not re.search(r"\b(?:LLM|SQLite|llama|GPU|API|token|prompt|Qt)\b", says) and len(says) < 1400
    assert ("Eu sou o Arnold" if portuguese else "I'm Arnold") in says


# -- the turn ----------------------------------------------------------------------------------------------------------
def _plan(lib, text, mode="auto", **kw):
    return self_turn.plan(planner.plan(text, mode), text, speak.subject(text), lib, mode, **kw)


def test_the_plan_of_a_turn_about_arnold(lib):
    asked = _plan(lib, "tell me about your eye")
    assert asked.action == "show" and asked.own and not asked.explicit and asked.spec["title"] == "What the eye is saying" and "own development record" in asked.note
    assert _plan(lib, "tell me about your eye", "request").action == "none" and _plan(lib, "tell me about your eye", "off").action == "none"
    drawn = _plan(lib, "draw how your memory works", "request")
    assert drawn.action == "show" and drawn.explicit and drawn.spec["title"] == "My two books"
    own = _plan(lib, "show me your milestones")
    assert about.VERSION in own.spec["title"] and all(e["kind"] != "timeline" for e in own.extras)
    intro = _plan(lib, "introduce yourself to my mother")
    assert intro.says.startswith("Hello. I'm Arnold") and len(intro.beats) == 4
    alone = _plan(lib, "how does your vault work?", has_model=False)
    assert alone.says.startswith("**The vault**") and alone.spec


@pytest.fixture
def world(qapp, fake_openai, keyring_backend, lib):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(), conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True), record=lib)
    return SimpleNamespace(s=services, chat=ChatSession(services), server=fake_openai)


def turn(qapp, w, text):
    before = len(w.server.posts())
    assert w.chat.send(text)
    assert wait_until(qapp, lambda: not w.chat.busy, 15) and wait_until(qapp, lambda: w.chat._visual_job is None, 15)
    pump(qapp, 0.05)
    return w.server.posts()[before:]


def test_a_question_about_itself_brings_the_entries_and_their_diagrams(qapp, world):
    world.server.script = ["It tells you what I am doing.", "Because a still eye looks broken.", "Paris."]
    first = turn(qapp, world, "tell me about your eye")
    assert len(first) == 1                                                             # no diagram is asked of a model
    system = first[0]["payload"]["messages"][0]["content"]
    assert "Arnold Updates" in system and "Part: The eye" in system
    reply = world.chat.conversation.messages[-1]
    shown = [v["title"] for v in sets.views(reply["visual"]["spec"])]
    assert shown[0] == "What the eye is saying" and len(shown) >= 2
    why = turn(qapp, world, "why?")                                                    # goes on about the eye, with other pictures
    assert "Part: The eye" in why[0]["payload"]["messages"][0]["content"]
    again = world.chat.conversation.messages[-1].get("visual")
    assert again is None or not set(shown[:1]) & {v["title"] for v in sets.views(again["spec"])}
    other = turn(qapp, world, "what is the capital of france?")
    assert "Arnold Updates, your own" not in other[0]["payload"]["messages"][0]["content"]


def test_unplugged_from_the_core_it_says_only_what_every_version_did(qapp, world):
    world.s.config.set("record.core", False)
    world.server.script = ["An eye."]
    system = turn(qapp, world, "tell me about your eye")[0]["payload"]["messages"][0]["content"]
    assert "Arnold Updates, your own" not in system and "Your development record" in system
    assert "visual" not in world.chat.conversation.messages[-1]


def test_the_introduction_needs_no_model_at_all(qapp, world):
    assert turn(qapp, world, "Arnold, introduce yourself to my grandmother, she has never heard of you") == []
    reply = world.chat.conversation.messages[-1]
    assert reply["content"].startswith("Hello. I'm Arnold") and reply["visual"]["beats"]


def test_without_a_model_it_reads_from_the_record(qapp, world):
    world.s.config.set("reasoning.mode", "off")
    assert turn(qapp, world, "how does your vault work?") == []
    reply = world.chat.conversation.messages[-1]
    assert reply["role"] == "assistant" and reply["content"].startswith("**The vault**") and reply["visual"]


def test_it_is_not_looked_up_on_the_web(qapp, world):
    asked = []
    world.s.web_search = True
    world.s.config.set("search.mode", "auto")
    world.chat.globe = True
    world.chat._run_search = lambda q: asked.append(q)
    world.server.script = ["Two."]
    turn(qapp, world, "why do you use two models?")
    assert asked == []


def test_the_small_mind_makes_its_first_take_with_the_record_in_hand(qapp, world):
    from test_cortex_chat import FakeCortex

    small = FakeOpenAI()
    try:
        world.s.cortex = FakeCortex(small.url)
        world.s.runtime.thinks = True
        world.chat._local_thinks = lambda: True
        small.script = ["I think a still eye would make you wonder whether I fell asleep. Let me put that properly."] * 2
        world.server.script = ["It shows what I am doing."] * 2
        turn(qapp, world, "tell me about your eye")
        asked = small.posts()[0]["payload"]["messages"][0]["content"]
        assert "The question is about yourself" in asked and "The eye:" in asked
        world.s.config.set("record.cortex", False)
        turn(qapp, world, "tell me about your eye")
        assert "The question is about yourself" not in small.posts()[-1]["payload"]["messages"][0]["content"]
    finally:
        small.close()


def test_the_record_adds_nothing_to_the_checks_on_the_instructions(qapp, world):
    world.server.script = ["ok"]
    system = turn(qapp, world, "how do you work?")[0]["payload"]["messages"][0]["content"]
    assert "Your development record (Arnold" not in instructions(system)


def test_the_story_and_the_map_of_today_are_current():
    assert checked_proposal(story.timeline()) and about.VERSION in ahead.now()["title"]


def test_a_version_with_three_digits_is_known_by_its_name():
    """After 0.99 comes 0.100: newer than all before it, and found when somebody names it."""
    from arnold.record import anatomy, speak
    assert anatomy.key("0.100") > anatomy.key("0.99") > anatomy.key("0.9")
    assert speak._versions_in("what changed in 0.100?") == ["0.100"] and speak._versions_in("v0.10 and 0.99") == ["0.10", "0.99"]
    assert about._VERSION_NAMED.search("what changed since 0.100?").groups() == ("0", "100") and about._SELF_MORE.search("tell me about version 0.100")


def test_the_story_reaches_the_newest_version():
    """Until 0.90 the last chapter told 0.67, and twenty-two versions stood behind it untold."""
    assert complete.told_in_story(about.VERSION)
    newest = story.CHAPTERS[-1]
    assert story.shelf(newest).endswith(about.VERSION) and max(newest.date, newest.until) == about.RELEASED
    told = [i for _name, ids in story.AGES for i in ids]
    assert told == [c.id for c in story.CHAPTERS]                                            # each once, in order
    events = story.timeline()["events"]
    assert len(events) == len(story.AGES) <= about.TIMELINE_MAX and about.VERSION in events[-1]["detail"]
    dates = [c.date for c in story.CHAPTERS]
    assert dates == sorted(dates)
    assert story.GROWTH[-1][0] in {v for v, _d, _n in about.CHANGELOG[:6]}                   # the figures of size are not months old


def test_both_minds_start_a_version_from_its_summary(lib):
    e = entries.by_id()[f"version.{about.VERSION}"]
    assert e.short[:60] in speak.for_cortex(f"what changed in {about.VERSION}?", lib)
    assert e.short[:60] in speak.for_core(f"what changed in {about.VERSION}?", lib)
    assert e.short[:60] in speak.answer(f"what changed in {about.VERSION}?", lib)


# -- the page, the map and the route ------------------------------------------------------------------------------------
@pytest.fixture
def services(qapp, isolated_data_dir, keyring_backend):
    from arnold.services import Services

    s = Services(credentials=CredentialStore(backend=keyring_backend))
    yield s
    s.shutdown()


@pytest.fixture
def page(qapp, services):
    from arnold.ui.updates_page import UpdatesPage

    p = UpdatesPage(services)
    p.resize(1300, 860)
    p.show()
    pump(qapp, 0.05)
    yield p
    p.close()
    p.deleteLater()


def _titles(page):
    return [page.list.item(i).text() for i in range(page.list.count())]


def test_the_page_opens_on_the_newest_version_and_every_shelf_has_entries(page):
    from arnold.ui.updates_page import SHELVES

    assert page.entry.id == f"version.{about.VERSION}" and page.tabs.current == "version"
    for shelf in SHELVES:
        page.tabs.select(shelf)
        assert page.list.count() == len(entries.of_kind(shelf)) and page.entry.kind == shelf
    page.tabs.select("version")
    assert page.entry.version == about.VERSION
    page.tabs.select("chapter")
    assert page.entry is entries.of_kind("chapter")[-1]                                     # the newest chapter first as well


def test_an_entry_in_plain_words_and_in_depth(page):
    e = entries.by_id()["part.memory"]
    assert page.open_entry("part.memory") and page.tabs.current == "part" and page.text.text() == e.plain
    assert [k for k, _n in page.views.items] == ["plain", "deep"]
    pictures = list(page._pictures)
    page.views.select("deep")
    assert page.text.text() == e.deep and page._pictures == pictures                  # only the words changed
    assert not page.where.isHidden() and not page.open_entry("part.none")


def test_a_version_as_a_summary_in_depth_and_with_every_change(page):
    e = entries.by_id()[f"version.{about.VERSION}"]
    page.open_entry(e.id)
    assert [n for _k, n in page.views.items] == ["Summary", "In depth", "All changes"]
    pictures = list(page._pictures)
    assert page.text.text() == e.short and not page.text.isHidden() and page.told.isHidden() and page.where.isHidden() and len(pictures) >= 5
    page.views.select("deep")
    assert page.text.text() == e.deep and page.told.isHidden() and not page.where.isHidden()
    page.views.select("plain")
    assert page.text.isHidden() and not page.told.isHidden()
    page.show_entry("version.0.88")                                                          # the choice holds for the next version
    assert page.views.current == "plain" and not page.told.isHidden()
    page.show_entry("part.memory")
    assert page.views.current == "plain" and page.text.text() == entries.by_id()["part.memory"].plain
    page.open_entry("version.0.33")                                                          # from before the reports: its changes, no choice
    assert page.views is None and not page.told.isHidden() and page.text.isHidden()


def test_the_first_picture_of_a_version_has_a_button_of_its_own(page):
    shown = []
    page.show_visual.connect(lambda spec, ident: shown.append((spec["title"], ident)))
    page.open_entry(f"version.{about.VERSION}")
    page.play.click()
    assert shown == [(page._pictures[0].spec["title"], f"version.{about.VERSION}")]
    page.open_entry("version.0.33")
    assert page.play is None


def test_nothing_is_cut_on_a_wide_page(qapp, page):
    """The column took its height from its full width, its text was narrower: the end of long texts and the names of the pictures were hidden."""
    page.resize(1900, 1000)
    page.open_entry(f"version.{about.VERSION}")
    for view in ("short", "deep", "plain"):
        page.views.select(view)
        pump(qapp, 0.1)
        shown = [w for w in [page.text, *page._pictures] if w.isVisible()]
        assert all(w.height() >= (w.heightForWidth(w.width()) if w is page.text else w.minimumHeight()) for w in shown), view
        boxes = [p.geometry() for p in page._pictures]
        assert not any(a.intersects(b) for i, a in enumerate(boxes) for b in boxes[i + 1:]), view
        holder = page._pictures[0].parentWidget()
        assert boxes[-1].bottom() <= holder.rect().bottom() and holder.width() <= 760, view


def test_reading_on_and_back(page):
    page.open_entry("part.eye")
    other = entries.by_id()["part.eye"].see[0]
    page.show_entry(other)
    assert page.entry.id == other
    page._back()
    assert page.entry.id == "part.eye" and not page._trail


def test_searching_the_page_opens_the_best_match(qapp, page):
    page.q.setText("cofre")
    assert wait_until(qapp, lambda: page.entry.id == "part.vault", 3)
    page.q.setText("zzzz")
    assert wait_until(qapp, lambda: _titles(page) == ["Nothing in the record matches."], 3)


def test_pictures_and_questions_leave_the_page(page):
    shown, asked = [], []
    page.show_visual.connect(lambda spec, ident: shown.append((spec["title"], ident)))
    page.asked.connect(asked.append)
    page.open_entry("part.eye")
    page._pictures[0].opened.emit(page._pictures[0].spec)
    assert shown == [("What the eye is saying", "part.eye")]


def test_every_entry_makes_a_question_arnold_understands(page, lib):
    for e in entries.every():
        page.entry = e
        text = page.question()
        assert speak.subject(text) == text, text
        assert e in speak.find(text, lib).entries, (text, [x.id for x in speak.find(text, lib).entries])


def test_the_switches_of_the_page_and_of_the_map_are_the_same(page, services):
    from arnold.ui import overview_page as O

    node = next(n for n in O.subsystems(services) if n.id == "record")
    assert node.link is True and node.beside == ("cortex", True) and node.status.endswith(about.VERSION)
    O.set_link(services, "record", False)
    assert not page.switches["record.core"].isChecked() and page.switches["record.cortex"].isChecked()
    page.switches["record.cortex"].setChecked(False)
    node = next(n for n in O.subsystems(services) if n.id == "record")
    assert node.state == "off" and node.link is False and node.beside == ("cortex", False) and ("Read by", "Nobody") in node.facts


def test_the_map_draws_the_line_to_the_small_mind(qapp, services):
    from arnold.ui.overview_page import OverviewPage

    view = OverviewPage(services)
    view.resize(1300, 900)
    view.show()
    pump(qapp, 0.05)
    canvas = view.canvas
    record, small = (next(n for n in canvas.nodes if n.id == i) for i in ("record", "cortex"))
    path = canvas.beside_path(record)
    assert canvas.node_rect(small).adjusted(-1, -1, 1, 1).contains(path.pointAtPercent(1.0))
    assert canvas.beside_path(small) is None
    rects = [canvas.node_rect(n) for n in canvas.nodes]
    assert not any(a.intersects(b) for i, a in enumerate(rects) for b in rects[i + 1:])   # the shipped arrangement
    view.close()


def test_the_route_says_what_was_read(qapp, world):
    from arnold.core.turn_route import RouteWatcher

    watcher = RouteWatcher(world.chat)
    world.server.script = ["It tells you what I am doing.", "Paris."]
    turn(qapp, world, "tell me about your eye")
    assert watcher.read[0] == "The eye" and any(s.node == "record" and s.what.startswith("The eye") for s in watcher.route.steps)
    turn(qapp, world, "what is the capital of france?")
    assert watcher.read == [] and "record" not in watcher.route.order()


TO_WHOM = """where does the decision model fit in? explain it to someone who is not a developer|Where does Laya fit in this system? remember to reply to someone that is not a dev|i am talking about the decision model|explain me the two mind thing|
what does the small mind do?|which part of you finds things by meaning?|what is the search model for?|onde entra o modelo de decisão? explique para alguém que não é desenvolvedor|how does browser automation work in here?"""
NOT_ITS = """where does a decision model fit in a hospital?|explain the decision model of my company to my team|what is the decision model in game theory?|Laya and her dog went to the park, explain it to someone who was not there|
how do I explain a decision tree to someone who is not a developer?|I am talking about the decision model of our bank|qual modelo de carro é melhor?|how does parking work in here?"""


@pytest.mark.parametrize("text, its", [(t.strip(), True) for t in TO_WHOM.split("|")] + [(t.strip(), False) for t in NOT_ITS.split("|")])
def test_a_part_is_known_whoever_it_is_explained_to(text, its):
    """"Explain it to someone who is not a developer" made the question a stranger's: the big model had no entry and said it knew nothing (2026-12-31)."""
    assert speak.of_arnold(text) is its
    if re.search(r"not a dev|não é desenv", text) and its:
        assert speak.depth(text) == speak.SIMPLE


@pytest.mark.parametrize("text, first", [("which part of you finds things by meaning?", "version.0.114"), ("what is the search model for?", "version.0.114"), ("where does the decision model fit in?", "part.reflex"), ("what does the small mind do?", "decision.second-mind"),
                                         ("explain me the two mind thing", "decision.second-mind"), ("qual parte de voc\u00ea encontra coisas pelo sentido?", "version.0.114")])
def test_each_part_leads_to_its_own_entry(lib, text, first):
    assert speak.of_arnold(text) and speak.find(text, lib).entries[0].id == first
