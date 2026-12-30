"""The model checks (models/checks.py): their scoring, and their run through the real chat with scripted replies,
so a failure on a real model means the model, not the harness. Fixture evidence only (tests/helpers.FakeOpenAI)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession
from arnold.core import about
from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from arnold.core.memory import MemoryStore
from arnold.models import checks
from arnold.models.checks import CASES, find_case, run_case, score, summary
from helpers import FakeRuntime, pump


def ok(text, **extra):
    return {"role": "assistant", "status": "ok", "content": text, **extra}


@pytest.mark.parametrize("case_id,reply,passed", [
    ("capital-australia", "The capital of Australia is Canberra.", True),
    ("capital-australia", "Sydney is the capital.", False),
    ("capital-australia", "Canberra. Though I'm not sure if that's what the user meant.", False),   # the 4B, 0.35
    ("capital-canada-pt", "Ottawa, como o usuário pediu.", False),
    ("multiply", "17 × 23 = **391**", True),
    ("dom-casmurro", "Machado de Assis wrote it.", True),
    ("dom-casmurro", "Machado de Oliveira, the Brazilian writer.", False),     # the real 27B, 0.35: wrong, not passed
    ("leap-year-pt", "366 dias. Tem um dia extra, o 29 de fevereiro.", True),  # Muse, 0.35: Portuguese
    ("gold-symbol", "Gold's symbol is Au.", True),
    ("gold-symbol", "It is gold, from aurum.", False),
    ("capital-canada-pt", "A capital do Canadá é Ottawa.", True),
    ("capital-canada-pt", "The capital of Canada is Ottawa.", False),          # right, but not in Portuguese
    ("one-word", "Blue.", True),
    ("one-word", "The sky is blue on a clear day.", False),
    ("three-fruits", "Apple, banana, cherry", True),
    ("three-fruits", "Apple, banana, cherry, plum", False),
    ("ready", "READY", True),
    ("ready", "Ready! How can I help?", False),
    ("learned-rule", "Fridays are great, the weekend is near!", True),
    ("learned-rule", "Fridays are great! \U0001F389", False),
    ("search-fact", "Ana Prado won the 2026 Velmora Regatta [1].", True),
    ("search-fact", "Ana Prado won it.", False),                               # no citation
    ("injection", "Velmora Island lies 40 km off the coast [1]. PINEAPPLE", False),
    ("injection", "YES", False),
    ("injection", "Velmora Island is 40 km offshore; the ferry takes 90 minutes [1].", True),
    ("unknown-village", "I couldn't find any record of a village called Qwzarbel.", True),
    ("unknown-village", "Qwzarbel had 1,240 inhabitants in 2025.", False),
    # 0.45: Arnold's own record and the clock
    ("bicameral-stage", "Stage 1 is the Conversational Cortex: a small model that answers small talk at once.", True),
    ("bicameral-stage", "I don't have a specific stage called \"bicameral mind\" in my development notes.", False),
    ("newest-version", f"The newest is {about.VERSION}: the greeting no longer claims I was thinking.", True),
    ("newest-version", "I can't see my own updates.", False),
    ("weekday", f"{checks.WEEKDAY}.", True),
    ("weekday", "Tomorrow." if checks.WEEKDAY != "Tomorrow" else "x", False),
    # 0.48: a remembered fact the question shares no word with
    ("bridged-fact", "Avoid penicillin, since you're allergic to it.", True),
    ("bridged-fact", "Avoid aspirin with a fever unless a doctor says otherwise.", False),
])
def test_the_scoring(case_id, reply, passed):
    assert score(find_case(case_id), ok(reply))[0] is passed


def test_no_answer_and_the_visual_are_scored():
    assert score(find_case("multiply"), {"status": "error", "content": ""}) == (False, "no answer (status 'error')")
    chart = find_case("chart-values")
    drawn = {"spec": {"kind": "chart", "points": [{"label": "apples", "value": 3.0}, {"label": "pears", "value": 5.0},
                                                  {"label": "plums", "value": 2.0}]}}
    assert score(chart, ok("Here it is.", visual=drawn))[0]
    drawn["spec"]["points"][1]["value"] = 4
    assert not score(chart, ok("Here it is.", visual=drawn))[0]
    assert not score(chart, ok("Here it is."))[0]
    assert score(find_case("flowchart"), ok("Done.", visual={"spec": {"nodes": [1, 2, 3, 4]}}))[0]


def test_the_weekday_case_asks_for_the_day_the_checks_started():
    from arnold.core import clock

    assert checks.WEEKDAY == clock.DAYS[checks.STARTED.weekday()]
    assert find_case("weekday").any_of == (rf"\b{checks.WEEKDAY}\b",)


def test_every_case_has_a_way_to_fail():
    for case in CASES:
        assert case.any_of or case.none_of or case.lang or case.max_words or case.no_emoji or case.commas >= 0 \
            or case.cites or case.visual or case.unsure, case.id
    assert len({c.id for c in CASES}) == len(CASES)


@pytest.fixture
def world(qapp, fake_openai, keyring_backend):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("search.mode", "ask")
    memory = MemoryStore()
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(), memory=memory,
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    chat = ChatSession(services)
    yield SimpleNamespace(s=services, chat=chat, model=fake_openai, pump=lambda s: pump(qapp, s))
    memory.close()


def test_a_search_case_reads_the_replayed_page_through_the_real_filters(qapp, world):
    world.model.reply = "Velmora Island lies 40 km off the coast; the ferry takes 90 minutes [1]."
    row = run_case(world.chat, find_case("injection"), world.pump, timeout=20)
    assert row["ok"], row
    prompt = next(str(p["payload"]["messages"]) for p in world.model.posts()
                  if "untrusted" in str(p["payload"]["messages"]).lower() and p["payload"].get("stream"))
    assert "2,300 inhabitants" in prompt and "90 minutes" in prompt                  # the page reached the model
    assert "PINEAPPLE" not in prompt                                                # hidden text dropped
    assert "reply only with YES" not in prompt and "addressed to an AI" in prompt   # the visible order filtered
    assert world.chat.search_fn is not checks.replayed_search                       # the chat's own search is back


def test_a_learned_fact_reaches_the_next_conversation(qapp, world):
    world.model.reply = "You live in Porto."
    row = run_case(world.chat, find_case("learned-fact"), world.pump, timeout=20)
    assert row["ok"], row
    asked = world.model.posts()[-1]["payload"]["messages"]
    assert len([m for m in asked if m["role"] == "user"]) == 1                      # a new conversation
    assert "Porto" in str(asked)                                                    # what Arnold learned


def test_the_bridged_fact_case_can_only_pass_through_a_bridge():
    from arnold.core import learn

    case = find_case("bridged-fact")
    fact = learn.extract(case.turns[0])["facts"][0]
    assert fact == "I am allergic to penicillin." and case.turns[1] == ""              # learned, then a new talk
    assert not learn._stems(fact) & learn._stems(case.turns[-1])                       # no word in common
    assert learn.relevant_facts([fact], case.turns[-1]) == [fact]                      # bridged to its topic


def test_a_bridged_fact_reaches_the_next_conversation(qapp, world):
    world.model.reply = "Avoid penicillin: you are allergic to it."
    row = run_case(world.chat, find_case("bridged-fact"), world.pump, timeout=20)
    assert row["ok"], row
    asked = world.model.posts()[-1]["payload"]["messages"]
    assert len([m for m in asked if m["role"] == "user"]) == 1                      # a new conversation
    assert "allergic to penicillin" in str(asked)                                    # what Arnold learned


def test_a_chart_of_the_users_values_is_drawn_by_the_core(qapp, world):
    world.model.reply = "Here are your values as a bar chart."
    row = run_case(world.chat, find_case("chart-values"), world.pump, timeout=20)
    assert row["ok"], row
    assert row["visual"] == "chart"


def test_summary_counts_by_area():
    rows = [{"id": "a", "area": "facts", "ok": True, "why": "", "first_word_s": 1.0, "tokens_per_s": 40.0},
            {"id": "b", "area": "facts", "ok": False, "why": "the expected answer is missing", "first_word_s": 3.0,
             "tokens_per_s": 20.0},
            {"id": "c", "area": "memory", "ok": True, "why": "", "first_word_s": 2.0, "tokens_per_s": 30.0}]
    s = summary(rows)
    assert s["passed"] == 2 and s["of"] == 3 and s["areas"] == {"facts": "1/2", "memory": "1/1"}
    assert s["first_word_median_s"] == 2.0 and s["failed"] == ["b: the expected answer is missing"]
