"""Arnold knows itself: its version, stage, milestones, abilities and limits, in every chat and with every
model, can draw them, and shows the version on the rail."""
from __future__ import annotations

import re

import pytest

from arnold.core import about
from arnold.visual import planner
from arnold.visual.spec import checked_proposal


def test_the_version_and_the_changelog_agree():
    assert re.fullmatch(r"\d+\.(?:\d{2}|[1-9]\d{2})", about.VERSION)            # (after 0.99 comes 0.100)
    assert about.CHANGELOG[0][0] == about.VERSION and about.CHANGELOG[0][1] == about.RELEASED
    versions = [v for v, _d, _n in about.CHANGELOG]
    assert versions == sorted(versions, key=lambda v: tuple(map(int, v.split("."))), reverse=True) and len(set(versions)) == len(versions)
    assert about.version_label() == f"v{about.VERSION}"


def test_a_change_named_by_a_long_file_fits_its_place_in_the_diagram():
    for note in ["New scripts/find_duplicates.py compares all functions", "Supercalifragilisticexpialidocious_and_more.py is new", *(n for _v, _d, notes in about.CHANGELOG for n in notes)]:
        assert 1 <= len(about._short_label(note)) <= 30, note


def test_every_system_prompt_carries_the_brief(isolated_data_dir):
    from arnold.core.identity import Brain

    for kwargs in ({}, {"spoken": True}, {"diagrams": False}):
        prompt = Brain().system_prompt(include_private=False, **kwargs)
        assert f"Arnold {about.VERSION}" in prompt and "cognitive architecture" in prompt


@pytest.mark.parametrize("text", ["what version are you?", "what are your current capabilities?",
                                  "show me what the latest updates about your visual engines are capable of",
                                  "qual é a sua versão?", "what can you do?", "tell me about your architecture"])
def test_questions_about_arnold_are_recognised(text):
    assert about.about_me(text)


@pytest.mark.parametrize("text", ["what is the capital of france", "how do you make bread?", "can you draw a cube",
                                  "show me a chart of the population of brazil", "who won the world cup?"])
def test_other_questions_are_not(text):
    assert not about.about_me(text)


@pytest.mark.parametrize("text, kind", [
    ("show me your milestones", "timeline"), ("show your roadmap", "timeline"),
    ("show me what the latest updates about your visual engines are capable of", "timeline"),
    ("draw your architecture", "graph"), ("show what you can and cannot do", "compare"),
    ("show me your latest improvements", "timeline"), ("show me your recent upgrades", "timeline"),
    ("mostre suas melhorias", "timeline"),
])
def test_arnold_draws_itself_from_its_own_record_with_no_model(text, kind):
    plan = planner.plan(text, "auto")
    assert plan.action == "show" and plan.explicit and plan.spec["kind"] == kind, plan
    assert checked_proposal(plan.spec) == plan.spec
    assert about.VERSION in plan.spec["title"]


def test_the_milestones_timeline_fits_by_leaving_out_the_oldest_done(monkeypatch):
    # 0.52: a 17th milestone broke "show me your milestones" (a timeline holds at most 16 events)
    done = [(f"2026-12-{i:02d}", f"Done {i}", "x", "done") for i in range(1, 15)]
    ahead = [("next", f"Ahead {i}", "y", "planned") for i in range(1, 6)]
    monkeypatch.setattr(about, "MILESTONES", done + ahead)
    spec = about.visual_spec("show me your milestones")
    assert checked_proposal(spec) == spec and len(spec["events"]) == about.TIMELINE_MAX
    labels = [e["label"] for e in spec["events"]]
    assert labels[:2] == ["Done 4", "Done 5"] and labels[-5:] == [f"Ahead {i}" for i in range(1, 6)]
    assert "3 earliest milestones are left out" in spec["summary"]


def test_a_question_about_arnold_gets_its_full_record(qapp, fake_openai, keyring_backend):
    from types import SimpleNamespace

    from arnold.chat import ChatSession
    from arnold.core import tasks as T
    from arnold.core.config import ConfigStore
    from arnold.core.conversations import ConversationStore
    from arnold.core.credentials import CredentialStore
    from arnold.core.identity import Brain
    from helpers import FakeRuntime, wait_until

    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("visual.mode", "off")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    chat = ChatSession(services)
    fake_openai.script = ["I am Arnold.", "Paris."]
    for text in ("what version are you and what can't you do yet?", "what is the capital of france?"):
        assert chat.send(text)
        assert wait_until(qapp, lambda: not chat.busy, 15)
    first, second = [p["payload"]["messages"][0]["content"] for p in fake_openai.posts()[-2:]]
    assert "Your development record" in first and "Cross-conversation recall" in first
    assert "Your development record" not in second and f"Arnold {about.VERSION}" in second


def test_the_rail_shows_the_version(qapp):
    from arnold.ui.chrome import NavRail

    rail = NavRail([("home", "home", "Home")], [("logs", "logs", "Logs", about.version_label())])
    button = rail.buttons["logs"]
    assert button.label == about.version_label() and about.VERSION in button.toolTip()
