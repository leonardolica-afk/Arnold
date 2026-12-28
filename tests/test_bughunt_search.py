"""Bug hunt (0.29+): what is searched for a visual request. The owner's "show me 5 models in this same graph"
was searched as written and found StackOverflow pages on ggplot; the words that ask for a chart pulled in
charting tutorials. Pure: no search engine is contacted.
"""
from __future__ import annotations

import pytest

from arnold.core import websearch


@pytest.mark.parametrize("text, kept, gone", [
    ("now a bar chart with the models and its scores, get the info from the newest source availible to you, and "
     "chose a nice fitting benchmark for coding.", ["models", "scores", "benchmark", "coding"],
     ["bar", "chart", "source", "availible", "chose", "now"]),
    ("draw me a 3d globe with asia highlighted.", ["asia"], ["globe", "3d", "highlighted", "draw"]),
    ("hello Arnold, can you show me wages vs the productivity since the 60s", ["wages", "productivity", "60s"],
     ["hello", "arnold", "can", "show"]),
    ("show me a graph of productivity vs wages in USA starting in the 70's", ["productivity", "wages", "USA", "70's"],
     ["graph", "show"]),
    ("mostre o PIB do Brasil num gráfico de barras", ["PIB", "Brasil"], ["mostre", "gráfico", "barras"]),
])
def test_a_visual_request_searches_its_subject(text, kept, gone):
    query = websearch.topic_of(text)
    words = query.lower().replace(",", " ").split()
    assert all(k.lower() in words for k in kept), query
    assert not any(g.lower() in words for g in gone), query


def test_an_edit_searches_the_subject_of_the_chart_on_screen():
    title = "Frontier model scores on a coding benchmark"
    assert websearch.topic_of("show me 5 models in this same graph", title) == title
    wage = "US Minimum Wage (nominal, 1938-2025)"
    assert websearch.topic_of("put the productivity rates in the graph", wage) == f"{wage} productivity rates"


def test_nothing_left_keeps_the_words():
    assert websearch.topic_of("show me the graph") == "show me the graph"


# -- the chat turn: what the globe button searches ----------------------------------------------------------------
from types import SimpleNamespace                                       # noqa: E402

from arnold.chat import ChatSession, _visual_record                     # noqa: E402
from arnold.core import tasks as T                                      # noqa: E402
from arnold.core.config import ConfigStore                              # noqa: E402
from arnold.core.conversations import ConversationStore                 # noqa: E402
from arnold.core.credentials import CredentialStore                     # noqa: E402
from arnold.core.identity import Brain                                  # noqa: E402
from helpers import FakeRuntime, front, pump, wait_until                       # noqa: E402

SCORES = {"version": 2, "kind": "plot", "title": "Frontier model scores on a coding benchmark",
          "summary": "Three models compared.", "chart": "bar", "source": "Model's knowledge",
          "categories": ["Claude Fable 5.2", "GPT-6.2 Astra", "Claude Opus 5.5"],
          "series": [{"name": "Score", "values": [0.472, 0.462, 0.374]}]}


@pytest.fixture
def world(qapp, fake_openai, keyring_backend):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("search.mode", "ask")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    chat = ChatSession(services)
    calls = []

    def fake_search(query, max_results, pages, searx, lang="en"):
        calls.append(query)
        return websearch.Search(query, [websearch.Result("Scores", "https://example.org/s", "A table.", "Grok 4.20 0.22.")],
                                provider="Wikipedia")
    chat.search_fn = fake_search
    return SimpleNamespace(s=services, chat=chat, server=fake_openai, calls=calls)


def globe_turn(qapp, w, text, visual=None):
    w.chat.search_next = True                                           # the composer's globe button
    assert w.chat.send(text, visual=visual)
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    assert wait_until(qapp, lambda: w.chat._visual_job is None, 15)
    pump(qapp, 0.05)


def test_the_globe_on_an_edit_of_the_chart_searches_the_charts_subject(qapp, world):
    world.chat.conversation.add("user", "a bar chart of the coding benchmark", status="ok")
    reply = world.chat.conversation.add("assistant", "Here.", status="ok", visual=_visual_record(SCORES, "model"))
    ctx = {"conversation_id": world.chat.conversation.id, "message_id": reply["id"], "visual_id": reply["visual"]["id"],
           "rev": 1}
    world.server.script = ["Added two more.", __import__("json").dumps(SCORES)]
    globe_turn(qapp, world, "show me 5 models in this same graph", ctx)
    assert world.calls == [SCORES["title"]]


def test_the_globe_on_a_visual_request_searches_its_subject(qapp, world):
    world.server.script = ["Asia is the largest continent."]
    globe_turn(qapp, world, "draw me a 3d globe with asia highlighted.")
    assert world.calls == ["asia"]


def test_a_chart_edit_with_the_globe_is_labelled_by_the_pages_it_read(qapp, world):
    # the replay's "show me 5 models in this same graph" searched the web, yet its chart said "model's knowledge"
    world.chat.conversation.add("user", "a bar chart of the coding benchmark", status="ok")
    reply = world.chat.conversation.add("assistant", "Here.", status="ok", visual=_visual_record(SCORES, "model"))
    ctx = {"conversation_id": world.chat.conversation.id, "message_id": reply["id"], "visual_id": reply["visual"]["id"],
           "rev": 1}
    revised = dict(SCORES, categories=["Grok 4.20"], series=[{"name": "Score", "values": [0.22]}])
    world.server.script = ["Only Grok 4.20 is in the results: 0.22.", __import__("json").dumps(revised)]
    globe_turn(qapp, world, "show me 5 models in this same graph", ctx)
    shown = world.chat.conversation.messages[-1]["visual"]
    assert front(world.chat.conversation.messages[-1])["source"] == "Figures from example.org (web, read by the model)"
    assert shown["hosts"] == ["example.org"]


def test_a_chart_drawn_from_the_web_remembers_its_sites(qapp, world):
    chart = {"version": 2, "kind": "plot", "title": "Scores", "summary": "One model.", "chart": "bar",
             "categories": ["Grok 4.20"], "series": [{"name": "Score", "values": [0.22]}]}
    world.server.script = [__import__("json").dumps(chart), "Grok 4.20 scores 0.22."]
    globe_turn(qapp, world, "now a bar chart with the models and its scores")
    reply = next(m for m in reversed(world.chat.conversation.messages) if m.get("visual"))
    assert reply["visual"]["hosts"] == ["example.org"] and "example.org" in front(reply)["source"]


# -- conversation 412ee97e3f914574: "ho is the current president of Brazil?" then "in 2026" ---------------------
# Wikipedia's keyword search got the question as typed: "Ho Chi Minh", "Jair Bolsonaro", "Miss Charm", "Ho Chi Minh
# Thought", "Bong Joon Ho"; the 3B answered "Jair Bolsonaro, not Ho Chi Minh". Then "in 2026" searched "in 2026"
# alone ("Deaths in 2026", "2026 in film").
@pytest.mark.parametrize("text, subject", [
    ("ho is the current president of Brazil?", "current president of Brazil"),
    ("who is the current president of Brazil?", "current president of Brazil"),
    ("who's the CEO of Nvidia", "CEO of Nvidia"), ("what is the population of Lisbon?", "population of Lisbon"),
    ("quem é o presidente do Brasil?", "presidente do Brasil"),
    ("show me a chart of GDP of Brazil", "GDP of Brazil"),
    ("how tall is the Eiffel Tower", "how tall is the Eiffel Tower"),       # "how tall" carries the question
    ("Ho Chi Minh", "Ho Chi Minh"),
])
def test_a_keyword_search_gets_the_subject_without_the_question_words(text, subject):
    assert websearch.subject_of(text) == subject


@pytest.mark.parametrize("text, previous, query", [
    ("in 2026", "ho is the current president of Brazil?", "ho is the current president of Brazil in 2026"),
    ("and in 1990?", "the population of Lisbon", "the population of Lisbon in 1990"),
    ("e em 2010?", "o PIB do Brasil", "o PIB do Brasil em 2010"),
    ("what about Portugal?", "the population of Lisbon", "what about Portugal?"),     # a new subject
    ("in which year did it end?", "the Cold War", "in which year did it end?"),       # a question of its own
])
def test_a_fragment_continues_the_last_search(text, previous, query):
    assert websearch.followup_query(text, previous) == query
