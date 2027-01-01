"""The Conversational Cortex in the chat: small talk and simple questions answered by it alone, and on a slow turn its first
take, which the reasoning model is told about (and nobody else: not the memory, not a later turn).

Fixture evidence only: both "models" are tests/helpers.FakeOpenAI servers replaying scripted replies."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession
from arnold.core import tasks as T
from arnold.core import websearch
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from arnold.core.memory import MemoryStore
from arnold.cortex import guard
from arnold.llm.endpoints import Endpoint, chat_endpoint
from helpers import FakeOpenAI, FakeRuntime, pump, wait_until

OPENER = "I reckon it's still Lula, unless somebody moved the furniture. Let me check."


class FakeCortex:
    """What the chat reads from services.cortex."""

    def __init__(self, url: str, ready: bool = True) -> None:
        self.url, self._ready = url, ready
        self.state = "ready" if ready else "loading"
        self.model = {"filename": "Small-1.5B-Q4_K_M.gguf"}
        self.last_route: dict = {}

    def ready(self) -> bool:
        return self._ready

    def endpoint(self):
        if not self._ready:
            return None
        return Endpoint("local", chat_endpoint(self.url), "arnold-cortex", "Conversational Cortex · Small 1.5B",
                        4096, False, {})


@pytest.fixture
def cortex_server():
    server = FakeOpenAI()
    yield server
    server.close()


@pytest.fixture
def world(qapp, fake_openai, cortex_server, keyring_backend):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("search.mode", "ask")
    brain = Brain()
    brain.update("user", {"name": "Sam"})
    memory = MemoryStore()
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=brain,
                               conversations=ConversationStore(), tasks=T.TaskStore(), memory=memory,
                               runtime=FakeRuntime(fake_openai.url, ready=True),
                               cortex=FakeCortex(cortex_server.url))
    chat = ChatSession(services)
    search = {"delay": 0.0, "calls": []}

    def fake_search(query, max_results, pages, searx, lang="en"):
        search["calls"].append(query)
        time.sleep(search["delay"])
        return websearch.Search(query, [websearch.Result("Brazil", "https://example.org/b", "A page.", "Lula.")],
                                provider="Wikipedia")

    chat.search_fn = fake_search
    yield SimpleNamespace(s=services, chat=chat, model=fake_openai, cortex=cortex_server, search=search,
                          memory=memory)
    memory.close()


def turn(qapp, w, text, search=False):
    w.chat.search_next = search
    assert w.chat.send(text)
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    pump(qapp, 0.05)
    return w.chat.conversation.messages[-1]


def test_small_talk_is_answered_by_the_cortex_alone(qapp, world):
    world.cortex.reply = "Hi Sam! Good to see you."
    reply = turn(qapp, world, "hi Arnold")
    assert world.model.posts() == []                                       # the big model is not asked
    assert len(world.cortex.posts()) == 1
    assert reply["content"] == "Hi Sam! Good to see you." and reply["status"] == "ok"
    assert reply["by"] == "cortex" and reply["route"]["by"] == "cortex" and "Conversational Cortex" in reply["backend"]
    messages = world.cortex.posts()[0]["payload"]["messages"]
    assert "first person" in messages[0]["content"] and "Sam" in messages[0]["content"]
    assert messages[-1] == {"role": "user", "content": "hi"}        # its own name is not the user's (0.34)


def test_portuguese_small_talk_asks_the_cortex_for_portuguese(qapp, world):
    world.cortex.reply = "Valeu você!"
    turn(qapp, world, "valeu!")
    sent = world.cortex.posts()[0]["payload"]["messages"]
    assert "Reply in Portuguese." in sent[0]["content"]
    assert sent[-1]["content"] == "valeu!\n\n(Reply in Portuguese.)"     # asked again last: the real 1.5B (0.34)


def test_a_slow_turn_gets_the_openers_line_before_the_reply(qapp, world, monkeypatch):
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.cortex.reply = OPENER
    world.model.script = [("delay", 1.5, "The president is Lula.")]
    seen = []
    world.chat.message_updated.connect(
        lambda mid: seen.append((dict(world.chat.conversation.find(mid) or {}).get("opener"),
                                 (world.chat.conversation.find(mid) or {}).get("content", ""))))
    reply = turn(qapp, world, "who is the president of brazil?")
    first = next(i for i, (opener, _) in enumerate(seen) if opener)
    assert seen[first] == (OPENER, "")                                     # the line came before the reply
    assert reply["opener"] == OPENER and reply["content"] == "The president is Lula."
    assert reply["route"]["by"] == "model" and reply["route"]["opener_s"] is not None
    assert reply["route"]["first_word_s"] >= reply["route"]["opener_s"]
    sent = world.cortex.posts()[0]["payload"]["messages"]
    assert sent[-1]["content"].startswith("who is the president of brazil?")
    assert "first guess" in sent[0]["content"]


def test_the_reasoning_model_gets_the_first_take_beside_the_message(qapp, world, monkeypatch):
    """The owner: "the big model gets my prompt alongside the small model reply, and elaborate on it"."""
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    take = "I think the wings push air down and the air politely pushes back. Let me weigh that up."
    world.cortex.script = [("delay", 0.4, take)]                           # the model waits for it
    reply = turn(qapp, world, "how does a plane stay in the air?")
    told = world.model.posts()[0]["payload"]["messages"][-1]["content"]
    assert told.startswith("how does a plane stay in the air?\n\n[Your quick first take") and take in told
    assert reply["opener"] == take and world.chat.conversation.messages[-2]["content"] == "how does a plane stay in the air?"


def test_what_is_looked_up_is_not_guessed_first(qapp, world):
    """The guess before a search was nearly always wrong, and the reply began with taking it back (0.117)."""
    world.model.script = [("delay", 0.5, "Lula.")]
    reply = turn(qapp, world, "who is the president of brazil?", search=True)
    assert reply["opener_lines"][0] == guard.fallback("search", False) and reply["route"]["opener_s"] < 0.5
    assert all("first guess" not in str(p["payload"]["messages"]) for p in world.cortex.posts())
    assert "[Your quick first take" not in str(world.model.posts()[0]["payload"]["messages"])


def test_a_first_take_reaches_only_its_own_turn(qapp, world, monkeypatch):
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.cortex.reply = OPENER
    world.model.script = [("delay", 0.5, "The president is Lula."), "He took office in 2023."]
    turn(qapp, world, "who is the president of brazil?")
    assert world.chat.conversation.messages[-1]["opener"] == OPENER
    told = ["\n".join(m["content"] for m in p["payload"]["messages"]) for p in world.model.posts()]
    assert sum(OPENER in t for t in told) == 1                             # beside the message
    world.cortex.reply = "I reckon a few years, give or take an election. Let me check."
    turn(qapp, world, "since when has he been in office?")
    assert all(OPENER not in m["content"] for m in world.model.posts()[-1]["payload"]["messages"])
    events = world.memory.events(conversation_id=world.chat.conversation.id)
    assert events and all(OPENER not in (e.get("text") or "") for e in events)


def test_a_guarded_opener_falls_back_to_a_fixed_line(qapp, world):
    world.cortex.reply = "It was 42 people, Argentina."
    world.model.script = [("delay", 1.0, "Lula.")]
    reply = turn(qapp, world, "who is the president of brazil?", search=True)
    assert reply["opener"] == guard.fallback("search", False)
    assert "[Your quick first take" not in str(world.model.posts()[0]["payload"]["messages"])      # a fixed line is no guess


def test_a_line_that_only_announces_is_not_said(qapp, world, monkeypatch):
    # the owner, 0.59: "a countdown that makes it reply 'I will think about it...' kind of replies"
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.cortex.reply = "I'm considering your question carefully. Let me think about that for a moment."
    reply = turn(qapp, world, "how does a plane stay in the air?")
    assert not reply.get("opener") and "[Your quick first take" not in str(world.model.posts()[0]["payload"]["messages"])


def test_a_portuguese_turn_falls_back_in_portuguese(qapp, world):
    world.cortex.reply = "Foi 42."
    world.model.script = [("delay", 1.0, "Lula.")]
    reply = turn(qapp, world, "quem é o presidente do brasil?", search=True)
    assert reply["opener"] == guard.fallback("search", True)


@pytest.mark.parametrize("thinks", [True, False])
def test_the_model_waits_only_so_long_for_the_first_take(qapp, world, monkeypatch, thinks):
    from arnold import chat as chat_module

    monkeypatch.setattr(world.chat, "_local_thinks", lambda: thinks)
    monkeypatch.setattr(chat_module, "TAKE_WAIT_MS" if thinks else "TAKE_WAIT_FAST_MS", 300)
    monkeypatch.setattr(world.chat, "_visual_first", lambda plan, current: False)
    world.cortex.script = [("delay", 1.5, OPENER)]
    world.model.reply = "Lula."
    reply = turn(qapp, world, "who is the president of brazil?")
    pump(qapp, 2.0)                                                        # the take arrives after the reply
    assert reply["content"] == "Lula." and not reply.get("opener")
    assert "[Your quick first take" not in str(world.model.posts()[0]["payload"]["messages"])


def test_a_reply_that_comes_at_once_waits_for_no_first_take(qapp, world, monkeypatch):
    """Muse Glimmer thinks, but an easy question is begun for it (0.89): a guess before that would only hold the answer back."""
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.s.config.set("reasoning.effort", "medium")
    world.s.runtime.model = {"filename": "Muse-Glimmer-1.5-30B-IQ2_XS.gguf", "key": "k1"}
    world.model.reply = "The wings push air down."
    reply = turn(qapp, world, "how does a plane stay in the air?")
    assert reply["content"] == "The wings push air down." and not reply.get("opener") and world.cortex.posts() == []
    assert world.model.posts()[-1]["payload"]["messages"][-1] == {"role": "assistant", "content": "\n"}


@pytest.mark.parametrize("text, begun", [("who is the president of brazil?", True), ("which is the better boat for two people, and how many days would it take us to build it in a shed?", False)])
def test_what_the_web_found_is_told_at_once_where_the_question_is_easy(qapp, world, monkeypatch, text, begun):
    """Measured with the real model (scripts/begun_trial.py): 16 replies of 16 as good as after a thought, and that thought took 3 to 15 s."""
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.s.config.set("reasoning.effort", "medium")
    world.s.runtime.model = {"filename": "Muse-Glimmer-1.5-30B-IQ2_XS.gguf", "key": "k1"}
    world.model.script = [("delay", 1.0, "Lula.")]
    turn(qapp, world, text, search=True)
    sent = world.model.posts()[-1]["payload"]["messages"]
    assert world.search["calls"] and (sent[-1] == {"role": "assistant", "content": "\n"}) is begun
    assert "A page." in str(sent)                                          # the results are in the prompt either way


def test_stop_while_the_model_waits_for_the_first_take(qapp, world, monkeypatch):
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.cortex.script = [("delay", 1.0, OPENER)]
    assert world.chat.send("how does a plane stay in the air?")
    assert world.chat.busy and world.chat.doing()[0] == "guessing"
    world.chat.stop()
    assert not world.chat.busy and world.chat.conversation.messages[-1]["status"] == "stopped"
    pump(qapp, 1.5)
    assert world.model.posts() == [] and not world.chat.conversation.messages[-1].get("opener")


# -- simple questions -------------------------------------------------------------------------------------------------
def test_a_simple_question_never_reaches_the_big_model(qapp, world):
    world.cortex.reply = "Paris, and it rarely lets anyone forget it."
    reply = turn(qapp, world, "what is the capital of France?")
    assert world.model.posts() == [] and reply["by"] == "cortex" and reply["status"] == "ok"
    assert reply["content"] == "Paris, and it rarely lets anyone forget it."
    asked = world.cortex.posts()[0]["payload"]
    assert asked["logprobs"] is True and asked["temperature"] == 0.0


def test_when_the_small_model_was_not_sure_its_answer_becomes_the_first_take(qapp, world):
    world.cortex.reply = "The capital of Australia is Sydney, by the look of its opera house."
    world.cortex.logprob = -1.2
    world.model.reply = "Canberra, in fact."
    reply = turn(qapp, world, "what is the capital of Australia?")
    assert reply["content"] == "Canberra, in fact." and reply.get("by") != "cortex"
    assert reply["opener"].startswith("My first guess: The capital of Australia is Sydney")
    assert reply["opener"] in world.model.posts()[0]["payload"]["messages"][-1]["content"]


@pytest.mark.parametrize("trouble", ["http500", "Not sure."])
def test_the_big_model_answers_when_the_small_one_cannot(qapp, world, trouble):
    if trouble == "http500":
        world.cortex.behaviour = "http500"
    else:
        world.cortex.reply = trouble
    world.model.reply = "Paris."
    reply = turn(qapp, world, "what is the capital of France?")
    assert reply["content"] == "Paris." and reply["status"] == "ok" and not reply.get("opener")


def test_sums_and_the_time_need_no_model(qapp, world):
    for text, answer in (("what's 15% of 80?", "That's 12."), ("convert 5 miles to km", "5 miles is about 8.05 km."),
                         ("quanto \u00e9 7 vezes 8?", "D\u00e1 56.")):
        assert turn(qapp, world, text)["content"] == answer
    assert world.model.posts() == [] and world.cortex.posts() == []
    world.s.config.set("cortex.answers", False)
    turn(qapp, world, "what's 15% of 80?")
    assert len(world.model.posts()) == 1


def test_regenerate_asks_the_big_model(qapp, world):
    world.cortex.reply = "Paris."
    reply = turn(qapp, world, "what is the capital of France?")
    assert reply["by"] == "cortex"
    again = world.chat.prepare_regenerate(reply["id"])
    reply = turn(qapp, world, again)
    assert reply.get("by") != "cortex" and len(world.model.posts()) == 1
    assert turn(qapp, world, "what is the capital of France?")["by"] == "cortex"       # only that once


# -- limits on thinking -----------------------------------------------------------------------------------------------
THINKING = ["First the lift. ", "Then the drag. "] * 20


def test_answer_now_ends_the_thinking_and_keeps_the_turn(qapp, world, monkeypatch):
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.s.config.set("cortex.openers", False)
    world.model.script = [("think_slow", THINKING, 0.2, "Because of the wings.")]
    assert world.chat.send("how does a plane stay in the air?")
    assert not world.chat.can_answer_now                                   # nothing was thought yet
    assert wait_until(qapp, lambda: world.chat.can_answer_now, 10) and world.chat.doing()[0] == "thinking"
    assert world.chat.answer_now() and not world.chat.can_answer_now
    assert wait_until(qapp, lambda: not world.chat.busy, 3)                # eight seconds of thinking were left
    reply = world.chat.conversation.messages[-1]
    assert reply["content"] == "Because of the wings." and reply["thinking_cut"] and reply["thought_s"] < 3
    asked = world.model.posts()[0]["payload"]
    assert asked["reasoning_control"] is True and asked["return_progress"] is True and asked["thinking_budget_tokens"] == 512


def test_a_server_that_cannot_end_the_thinking_is_asked_again_without_it(qapp, world, monkeypatch):
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.s.config.set("cortex.openers", False)
    world.model.control = False
    world.model.script = [("think_slow", THINKING, 0.2, "Too late."), "Because of the wings."]
    assert world.chat.send("how does a plane stay in the air?")
    assert wait_until(qapp, lambda: world.chat.answer_now(), 10)
    assert wait_until(qapp, lambda: not world.chat.busy, 4)
    assert world.chat.conversation.messages[-1]["content"] == "Because of the wings."
    assert world.model.posts()[1]["payload"]["chat_template_kwargs"]["enable_thinking"] is False


def test_thinking_ends_by_itself_after_the_limit(qapp, world, monkeypatch):
    # the owner, 0.59: 644 s of thinking about "show me a cool diagram", stopped by hand
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.s.config.set("cortex.openers", False)
    world.s.config.set("reasoning.think_limit_s", 0.6)
    world.model.script = [("think_slow", THINKING, 0.2, "Because of the wings.")]
    started = time.monotonic()
    reply = turn(qapp, world, "how does a plane stay in the air?")
    assert reply["content"] == "Because of the wings." and time.monotonic() - started < 4


def test_an_overfull_card_makes_the_model_load_again_and_answer(qapp, world, monkeypatch):
    # the owner, 0.59: "Arnold got thinking forever": 505 s without a first word, the graphics card overfull
    from PySide6.QtCore import QObject, QTimer, Signal

    from arnold import chat as chat_module

    class Runtime(QObject, FakeRuntime):
        state_changed = Signal(str)

        def __init__(self, url):
            QObject.__init__(self)
            FakeRuntime.__init__(self, url, ready=True)

    monkeypatch.setattr(chat_module, "STALL_MS", 200)
    runtime = world.s.runtime = Runtime(world.model.url)
    reloads = []

    def reload() -> None:
        reloads.append(world.chat.doing()[0])
        runtime.state = "loading"

        def ready() -> None:
            runtime.state = "ready"
            runtime.state_changed.emit("ready")

        QTimer.singleShot(200, runtime, ready)

    world.s.card_is_overfull, world.s.reload_local_model = (lambda: True), reload
    world.model.script = [("delay", 6.0, "Too late."), ("delay", 0.6, "Here I am.")]
    started = time.monotonic()
    reply = turn(qapp, world, "tell me about the history of paper")
    assert reply["content"] == "Here I am." and reloads == ["room"] and time.monotonic() - started < 5
    assert len(world.model.posts()) == 2                                   # once: it does not loop


def test_the_chat_says_what_it_is_doing(qapp, world):
    world.model.script = [("think", "", "Fine.", "stop")]
    assert world.chat.doing() == ("", 0.0, "") or world.chat.doing()[0] == ""
    world.search["delay"] = 0.4
    world.chat.search_next = True
    world.chat.send("who is the president of brazil?")
    what, seconds, detail = world.chat.doing()
    assert what == "searching" and seconds < 1 and "brazil" in detail
    assert wait_until(qapp, lambda: not world.chat.busy, 10) and world.chat.doing()[0] == ""


@pytest.mark.parametrize("trouble", ["http500", "not_ready"])
def test_the_big_model_answers_when_the_cortex_fails_or_is_not_ready(qapp, world, trouble):
    if trouble == "not_ready":
        world.s.cortex._ready = False
    else:
        world.cortex.behaviour = "http500"
    world.model.reply = "Hello Sam."
    reply = turn(qapp, world, "hi")
    assert reply["content"] == "Hello Sam." and reply["status"] == "ok" and reply.get("by") != "cortex"
    assert len(world.model.posts()) == 1
    assert not [m for m in world.chat.conversation.messages if m["role"] == "notice"]


def test_stop_and_a_new_turn_cancel_a_running_opener(qapp, world, monkeypatch):
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.cortex.script = [("delay", 2.0, "Hold on, checking!")]
    assert world.chat.send("who is the president of brazil?")
    pump(qapp, 0.4)
    world.chat.stop()
    assert wait_until(qapp, lambda: not world.chat.busy, 10)
    world.cortex.reply = "Hi Sam!"
    turn(qapp, world, "hi")
    pump(qapp, 2.5)                                                        # past the cancelled opener's delay
    for m in world.chat.conversation.messages:
        assert "Hold on" not in str(m.get("opener") or "") and "Hold on" not in str(m.get("content") or "")


def test_stop_during_a_cortex_reply_marks_it_stopped(qapp, world):
    world.cortex.behaviour = "slow_stream"
    world.cortex.reply = "Hello there my friend, how are you doing today?"
    assert world.chat.send("hi")
    assert wait_until(qapp, lambda: world.chat.conversation.messages[-1].get("content"), 10)
    world.chat.stop()
    assert wait_until(qapp, lambda: not world.chat.busy, 10)
    reply = world.chat.conversation.messages[-1]
    assert reply["status"] == "stopped" and reply["by"] == "cortex"
    assert world.model.posts() == []


def test_the_models_error_after_an_opener_stays_an_error(qapp, world):
    opener = guard.fallback("search", False)
    world.search["delay"] = 1.0                                            # the line is said while it searches
    world.model.behaviour = "http500"
    reply = turn(qapp, world, "who is the president of brazil?", search=True)
    assert reply["status"] == "error" and reply["opener_lines"][0] == opener
    assert opener not in reply["content"]


def test_small_talk_reaches_the_cortex_beside_a_thinking_model(qapp, world, monkeypatch):
    # Real window, 0.34: the 27B thinks, so every turn counted as slow and small talk went to it with an opener.
    monkeypatch.setattr(world.chat, "_local_thinks", lambda: True)
    world.cortex.reply = "Hi Sam!"
    reply = turn(qapp, world, "hi Arnold")
    assert world.model.posts() == []
    assert reply["by"] == "cortex" and reply["content"] == "Hi Sam!" and not reply.get("opener")


def test_an_opener_that_says_arnolds_own_name_falls_back(qapp, world):
    world.cortex.reply = "Let me look that up, Arnold."
    world.model.script = [("delay", 1.0, "Lula.")]
    reply = turn(qapp, world, "Arnold, who is the president of brazil?", search=True)
    assert reply["opener"] == guard.fallback("search", False)


def test_thanks_after_the_cortexs_own_question_stays_small_talk(qapp, world):
    # Real window, 0.34: the Cortex said "What brings you by?", so "valeu!" counted as an answer for the 27B.
    world.cortex.reply = "Hi Sam! What brings you by?"
    turn(qapp, world, "hi")
    world.cortex.reply = "De nada!"
    reply = turn(qapp, world, "valeu!")
    assert world.model.posts() == [] and reply["by"] == "cortex"


def test_ok_after_the_models_question_goes_to_the_model(qapp, world):
    world.model.reply = "Want me to draw it as a bar chart?"
    turn(qapp, world, "compare the sizes of the planets in words")
    world.model.reply = "Here it is."
    reply = turn(qapp, world, "ok")
    assert reply.get("by") != "cortex" and len(world.model.posts()) == 2


def test_a_cortex_reply_that_breaks_off_is_answered_again_from_the_start(qapp, world):
    # 0.38: the reasoning model's answer replaced the broken reply's text, but the voice kept its place in the
    # old text and skipped as many characters of the new one (chat.reply_restarted tells it to start over)
    world.cortex.behaviour = "broken_stream"
    world.cortex.reply = "Good evening Sam! I hope your day went"
    world.model.reply = "Good evening, Sam. How can I help?"
    restarted = []
    world.chat.reply_restarted.connect(restarted.append)
    reply = turn(qapp, world, "good evening")
    assert reply["content"] == "Good evening, Sam. How can I help?" and reply.get("by") != "cortex"
    assert restarted == [reply["id"]]


def test_the_cortexs_portuguese_greeting_agrees_in_gender(qapp, world):
    # the real 1.5B answered "boa noite" with "Bom noite" (0.36); small talk streams without the guard
    world.cortex.reply = "Bom noite, Sam! Tudo bem por aí?"
    shown = []
    world.chat.message_updated.connect(
        lambda mid: shown.append(world.chat.conversation.find(mid)["content"]))
    reply = turn(qapp, world, "boa noite")
    assert reply["content"] == "Boa noite, Sam! Tudo bem por aí?" and reply.get("by") == "cortex"
    assert not any("Bom noite" in text for text in shown)          # never shown or spoken, even mid-stream
