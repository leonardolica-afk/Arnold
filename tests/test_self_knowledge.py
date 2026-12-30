"""Arnold has its own improvements at hand (0.41).

The owner asked "tell me about the bicameral mind stage" and Arnold answered that its notes had no such stage:
its development record reached the model only when one wording matched, and the summary in every prompt was
written by hand and had fallen behind (no Conversational Cortex). Now the summary is drawn from the record
itself, any question about Arnold's improvements, stages or parts gets the record, the entries about what was
asked come with it, and the brain remembers each version Arnold has run as."""
from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import pytest

from arnold.core import about
from arnold.core.memory import MemoryStore


# -- the summary in every prompt --------------------------------------------------------------------------------
def test_the_summary_names_every_milestone_from_the_record():
    brief = about.brief()
    for _date, label, _detail, state in about.MILESTONES:
        assert label in brief, label
    newest = next(detail for _d, _label, detail, state in reversed(about.MILESTONES) if state == "done")
    assert "Bicameral mind, stage 1" in brief and newest in brief          # the newest, with what it brought
    # 0.57: "Conversational Cortex" was checked in the summary; since stage 2 is the newest milestone only a changelog
    # line held it. A question about it gets the record (chat._system: about_me, then details), which names it.
    asked = "what is your conversational cortex?"
    assert about.about_me(asked) and "Conversational Cortex" in about.details(asked)


def test_the_summary_carries_the_newest_changes():
    brief = about.brief()
    for version, _date, _notes in about.CHANGELOG[:2]:
        assert f"{version}:" in brief, version
    assert about.CHANGELOG[3][0] + ":" not in brief                   # the rest is in the full record


def test_the_summary_says_arnold_is_tested_and_developed():
    brief = about.brief().lower()
    assert "under active development" in brief and "tests you" in brief
    assert "development record" in brief


def test_the_summary_stays_short_for_small_context_windows():
    assert len(about.brief()) <= about.BRIEF_BUDGET <= 2600


# -- which questions get the record ------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "tell me about the bicameral mind stage",
    "how far is your bicameral mind?",
    "what improvements did you get?",
    "have you been improved lately?",
    "did they update you?",
    "what's new with you?",
    "are you being tested?",
    "who is developing you?",
    "tell me about your conversational cortex",
    "how does the Conversational Cortex work?",
    "what was in version 0.33?",
    "what changed in v0.39?",
    "tell me about your recent fixes",
    "quais foram suas melhorias?",
    "o que mudou em você?",
    "você foi atualizado?",
    "me fale do estágio da mente bicameral",
    "how have you changed?",
    "how has Arnold improved since last week?",
    "como você mudou?",
])
def test_questions_about_its_improvements_and_parts_get_the_record(text):
    assert about.about_me(text), text


@pytest.mark.parametrize("text", [
    "can you fix this bug in my code?",
    "can you test my website?",
    "what does the cortex do in the human brain?",
    "is there a new version of Python?",
    "how do I improve my resume?",
    "what is 0.33 times 3?",
    "tell me about the latest updates on the war",
    "what's new in the news today?",
    "what is Julian Jaynes' bicameral mind theory?",
    "how have you changed the config file?",
    "how has the weather changed this week?",
])
def test_ordinary_questions_still_do_not(text):
    assert not about.about_me(text), text


# -- the entries about what was asked ----------------------------------------------------------------------------
def _note(version: str, start: str) -> str:
    notes = next(n for v, _d, n in about.CHANGELOG if v == version)
    return next(n for n in notes if n.startswith(start))


def test_a_question_about_a_stage_gets_the_changes_behind_it():
    text = about.details("tell me about the bicameral mind stage")
    assert len(text) <= about.DETAILS_BUDGET
    assert "About what you were asked" in text
    assert "0.33" in text and "Bicameral mind, stage 1: the Conversational Cortex" in text
    detail = next(d for _date, label, d, _s in about.MILESTONES if label.startswith("Bicameral mind"))
    assert detail[:60] in text                                         # the milestone's own description


def test_the_bicameral_stage_and_the_cortex_are_one_subject():
    stage = about.related("tell me about the bicameral mind stage")
    versions = [line[2:].split(" (", 1)[0] for line in stage if not line.startswith("- Milestone")]
    assert versions[0] == "0.33" and len(set(versions)) == len(versions) >= 3      # one entry per version
    assert all(about._version_key(v) > (0, 33) for v in versions[1:])           # then the Cortex's later work
    cortex = "\n".join(about.related("how does your conversational cortex work?"))
    assert "Milestone Bicameral mind, stage 1" in cortex


@pytest.mark.parametrize("note", [
    'Model checks: a remembered allergy must reach a question ("Which medicine must I avoid?" in a new talk) now',
    'The greeting: it said "I\'ve been thinking about that last message" (to the owner) and now it does not',
    "Models: a voice model\u2019s page follows the engine (\u201cUse for hearing\u201d), so the voice loads at once",
])
def test_a_cut_line_never_leaves_a_parenthesis_or_a_quote_open(note):
    # 0.50: the summary read 'sharing no word with it ("Which medicine must I\u2026' before its next sentence
    for limit in range(30, len(note) + 1):
        cut = about._clip(note, limit)
        assert len(cut) <= limit and note.startswith(cut.rstrip("\u2026")), (limit, cut)
        assert cut.count("(") == cut.count(")"), (limit, cut)
        assert cut.count('"') % 2 == 0 and cut.count("\u201c") == cut.count("\u201d"), (limit, cut)


def test_a_word_in_the_newest_changes_never_trips_a_check_on_the_instructions(monkeypatch):
    # 0.49: a check that "Portuguese" stays out of a prompt failed because the newest change began "Portuguese:"
    from helpers import instructions

    from arnold.core.identity import Brain

    words = ("read aloud", "can show", "square brackets", "Rust", "Portuguese")
    monkeypatch.setattr(about, "CHANGELOG", [(about.VERSION, about.RELEASED, ["; ".join(words)])] + about.CHANGELOG[1:])
    prompt = Brain().system_prompt(include_private=False)
    assert all(w in prompt for w in words)                           # the record quotes them ...
    assert not any(w in instructions(prompt) for w in words)         # ... the instructions do not


def test_a_line_of_the_summary_ends_on_a_whole_word():
    brief = about.brief()
    for version, _date, notes in about.CHANGELOG[:2]:
        piece = brief.split(f"{version}: ", 1)[1].split("; 0.", 1)[0].split(". The standing rules", 1)[0]
        if piece.endswith("\u2026"):
            whole, cut = " ".join(notes[0].split()), piece[:-1]
            assert whole.startswith(cut) and whole[len(cut)] in " ,;:", (version, cut[-20:])


def test_a_question_about_a_part_gets_the_versions_that_changed_it():
    text = about.details("what did you improve in the globe?")
    assert len(text) <= about.DETAILS_BUDGET
    section = text.split("About what you were asked", 1)[1].split("\nMilestones:", 1)[0]
    assert "0.39" in section and "Globe: while it turns to a place by itself" in section
    assert "0.32" in section and "The 3D globe" in section
    assert "Portuguese greetings" not in section                       # 0.39's other notes stay out


def test_a_general_question_gets_no_matching_section():
    assert "About what you were asked" not in about.details("what version are you?")


def test_the_matching_entries_never_push_the_record_past_its_budget():
    every_word = " ".join(n for _v, _d, notes in about.CHANGELOG for n in notes)[:4000]
    assert len(about.details("tell me about your updates since 0.01 " + every_word)) <= about.DETAILS_BUDGET


# -- the versions Arnold has run as, kept in the brain -----------------------------------------------------------
def test_the_brain_records_each_version_once(tmp_path):
    store = MemoryStore(tmp_path / "arnold.db")
    assert store.note_version("0.40") and not store.note_version("0.40")
    assert store.note_version("0.41")
    assert [v for v, _ts in store.versions()] == ["0.41", "0.40"]
    events = store.events(kinds=["self.version"])
    assert [e["text"] for e in events] == ["Arnold 0.40", "Arnold 0.41"]
    assert events[-1]["payload"] == {"previous": "0.40"} and events[-1]["conversation_id"] == ""
    store.close()
    again = MemoryStore(tmp_path / "arnold.db")
    assert not again.note_version("0.41") and again.versions()[0][0] == "0.41"     # kept across restarts
    again.close()


def test_the_record_says_when_arnold_was_updated():
    lived = [("0.41", "2026-12-25T10:00:00+00:00"), ("0.40", "2026-12-24T09:00:00+00:00")]
    text = about.details("what version are you?", lived=lived)
    assert "You have been Arnold 0.41 since 2026-12-25" in text and "updated from 0.40" in text
    assert "since 2026-12-25" not in about.details("what version are you?")      # nothing lived: nothing said


def test_whats_new_since_last_time_lists_every_version_after_the_previous_one():
    lived = [("0.40", "2026-12-25T10:00:00+00:00"), ("0.37", "2026-12-20T09:00:00+00:00")]
    text = about.details("what's new since last time?", lived=lived)
    for version in ("0.40", "0.39", "0.38"):
        assert f"- {version} (" in text, version
    assert "- 0.37 (" not in text.split("Milestones:")[0]


def test_arnold_notes_the_version_it_starts_as(qapp, keyring_backend):
    import arnold.services as services_mod
    from arnold.core.credentials import CredentialStore

    s = services_mod.Services(credentials=CredentialStore(backend=keyring_backend))
    try:
        assert s.memory.versions()[0][0] == about.VERSION
    finally:
        s.shutdown()


# -- in the chat -------------------------------------------------------------------------------------------------
@pytest.fixture
def world(qapp, fake_openai, keyring_backend, isolated_data_dir):
    from arnold.chat import ChatSession
    from arnold.core import tasks as T
    from arnold.core.config import ConfigStore
    from arnold.core.conversations import ConversationStore
    from arnold.core.credentials import CredentialStore
    from arnold.core.identity import Brain
    from helpers import FakeRuntime

    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("visual.mode", "off")
    cfg.set("cortex.enabled", False)
    memory = MemoryStore()
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(), memory=memory,
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    yield SimpleNamespace(s=services, chat=ChatSession(services), server=fake_openai, memory=memory)
    memory.close()


def test_the_owners_question_about_the_bicameral_stage_reaches_the_model_with_its_record(qapp, world):
    from helpers import wait_until

    world.memory.note_version(about.VERSION)
    world.server.reply = "Stage 1 is the Conversational Cortex."
    assert world.chat.send("tell me about the bicameral mind stage")
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    system = world.server.posts()[-1]["payload"]["messages"][0]["content"]
    assert "Your development record" in system and "Bicameral mind, stage 1: the Conversational Cortex" in system
    assert f"You have been Arnold {about.VERSION} since" in system


def test_the_greeting_knows_arnold_was_updated_since_the_last_talk(qapp, world):
    from helpers import wait_until

    old = world.chat.conversation
    old.add("user", "hello")
    old.updated = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)).isoformat()
    world.s.conversations.save(old)
    world.memory.append_event("self.version", "Arnold 0.01", ref="0.01", payload={"previous": ""},
                              ts=(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=5)).isoformat())
    world.memory.note_version(about.VERSION)                          # arrived after that talk
    world.chat.new_conversation()
    world.server.reply = "Morning. I got an upgrade."
    assert world.chat.greet(now_text="Friday 25 December 2026, 09:12 (morning)")
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    note = world.server.posts()[-1]["payload"]["messages"][-1]["content"]
    assert f"you were updated to Arnold {about.VERSION} (from 0.01)" in note


def test_the_greeting_says_nothing_about_an_update_older_than_the_last_talk(qapp, world):
    from helpers import wait_until

    world.memory.append_event("self.version", "Arnold 0.01", ref="0.01", payload={"previous": ""},
                              ts=(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=5)).isoformat())
    world.memory.note_version(about.VERSION)
    old = world.chat.conversation
    old.add("user", "hello")
    old.updated = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=5)).isoformat()
    world.s.conversations.save(old)                                    # talked after the update
    world.chat.new_conversation()
    world.server.reply = "Morning."
    assert world.chat.greet(now_text="Friday 25 December 2026, 09:12 (morning)")
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    note = world.server.posts()[-1]["payload"]["messages"][-1]["content"]
    assert "updated to Arnold" not in note
