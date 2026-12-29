"""It is always plain that Arnold is at work: the words, the row in the reply, "Answer now", the header's line and the
globe that is on with Web search."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from arnold.core import websearch
from arnold.ui import at_work
from helpers import pump, wait_until

TS = "2026-12-27T10:00:00"


@pytest.mark.parametrize("doing, said", [
    (("thinking", 0.4, ""), "Thinking"), (("thinking", 14.9, ""), "Thinking \u00b7 14 s"),
    (("thinking", 125.0, ""), "Thinking \u00b7 2 min 05 s"), (("reading", 3.0, "40 %"), "Reading your message \u00b7 40 %"),
    (("reading", 6.0, ""), "Reading your message \u00b7 6 s"), (("guessing", 9.0, ""), "Having a first guess"),
    (("room", 5.0, ""), "Making room on the graphics card \u00b7 5 s"), (("writing", 9.0, ""), "Writing"),
    (("drawing", 1.0, "flowchart"), "Drawing \u00b7 flow chart"), (("", 0.0, ""), "Working")])
def test_the_words_of_a_running_turn(doing, said):
    assert at_work.line(*doing) == said


# -- the row -------------------------------------------------------------------------------------
def _bubble(**more):
    from arnold.ui.chat_page import MessageBubble

    return MessageBubble({"id": "a1", "role": "assistant", "content": "", "status": "streaming", "ts": TS, **more}, "Arnold")


def test_a_reply_without_a_word_says_what_arnold_does_and_for_how_long(qapp):
    bubble = _bubble()
    state = {"doing": ("thinking", 3.0, ""), "can": True}
    bubble.at_work.doing, bubble.at_work.can_answer = (lambda: state["doing"]), (lambda: state["can"])
    bubble.show()
    bubble.at_work.refresh()
    assert not bubble.at_work.isHidden() and bubble.body.isHidden()
    assert bubble.at_work.text() == "Thinking \u00b7 3 s" and bubble.at_work.btn.isHidden()     # not impatient yet
    state["doing"] = ("thinking", 20.0, "")
    bubble.at_work.refresh()
    assert bubble.at_work.text() == "Thinking \u00b7 20 s" and not bubble.at_work.btn.isHidden()
    state["can"] = False                                                                       # an API: it cannot
    bubble.at_work.refresh()
    assert bubble.at_work.btn.isHidden()
    bubble.update_from({"id": "a1", "role": "assistant", "content": "Ice floats.", "status": "streaming", "ts": TS})
    assert bubble.at_work.isHidden() and not bubble.body.isHidden() and "Ice floats" in bubble.body.text()
    bubble.hide()


def test_the_row_moves_only_while_it_is_seen(qapp):
    from arnold.ui.animated import driver

    before = len(driver()._ticks) if hasattr(driver(), "_ticks") else None
    bubble = _bubble()
    assert bubble.at_work.light._token is None                      # not shown: no frames
    bubble.show()
    pump(qapp, 0.05)
    assert bubble.at_work.light._token is not None
    bubble.update_from({"id": "a1", "role": "assistant", "content": "Done.", "status": "ok", "ts": TS})
    pump(qapp, 0.05)
    assert bubble.at_work.light._token is None
    bubble.hide()
    assert before is None or len(driver()._ticks) == before


def test_a_finished_reply_says_how_long_it_thought(qapp):
    from arnold.ui.chat_page import MessageBubble

    msg = {"id": "a1", "role": "assistant", "content": "Yes.", "status": "ok", "ts": TS, "thought_s": 44.2}
    assert "thought for 44 s" in MessageBubble(msg, "Arnold").footer.text()
    msg["thinking_cut"] = True
    assert "thought for 44 s, then asked to answer" in MessageBubble(msg, "Arnold").footer.text()


# -- the header and the button, in the window ----------------------------------------------------
@pytest.fixture
def window(qapp, keyring_backend, fake_openai):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services
    from arnold.ui.main_window import MainWindow

    services = Services(credentials=CredentialStore(backend=keyring_backend))
    services.config.set("cortex.enabled", False)
    services.config.set("reasoning.mode", "local")
    services.start(scan_cache=False)
    services.runtime.port = int(fake_openai.url.rsplit(":", 1)[1].split("/")[0])     # a loaded model: the fake server
    services.runtime.model, services.runtime.alias = {"filename": "Fake-7B-Q4_K_M.gguf", "key": "k1"}, "arnold-local"
    services.runtime._set_state("ready")
    win = MainWindow(services)
    win.show()
    pump(qapp, 0.4)
    yield SimpleNamespace(s=services, win=win, server=fake_openai, chat=services.chat, page=win.chat)
    services.chat.stop()
    services.runtime._set_state("stopped")
    win.close()
    win.deleteLater()
    services.shutdown()
    pump(qapp, 0.1)


def test_the_header_and_the_reply_say_thinking_and_answer_now_ends_it(qapp, window):
    w = window
    w.server.script = [("think_slow", ["Hmm. "] * 400, 0.05, "Ice floats because it is less dense.")]
    assert w.chat.send("why does ice float on the ocean in the winter months?")
    assert wait_until(qapp, lambda: w.chat.doing()[0] == "thinking", 10)
    w.win.activity._update_status()
    assert w.win.header.activity.text().startswith("Thinking")
    row = w.page._bubbles[w.chat.conversation.messages[-1]["id"]].at_work
    row.refresh()
    assert row.text().startswith("Thinking") and not row.isHidden()
    assert w.win.stage.eye.activity == "thinking"
    row.answer_now.emit()
    assert wait_until(qapp, lambda: not w.chat.busy, 10)
    last = w.chat.conversation.messages[-1]
    assert last["status"] == "ok" and "less dense" in last["content"] and last["thinking_cut"]
    pump(qapp, 0.1)
    assert w.win.header.activity.text() == "" and not w.win.activity._seconds.isActive()


def test_a_model_that_goes_on_thinking_is_asked_again_without_it(qapp, window, monkeypatch):
    """The server says the thinking ended, but no word of the answer comes: one model thought 147 s with 45 allowed."""
    from arnold import chat

    w = window
    monkeypatch.setattr(chat, "ANSWER_WITHIN_MS", 150)
    w.server.script = [("think_slow", ["Hmm. "] * 400, 0.05, "Too late."), "Because it is less dense."]
    assert w.chat.send("why does ice float on the ocean in the winter months?")
    assert wait_until(qapp, lambda: w.chat.can_answer_now, 10)
    first = w.chat._request
    monkeypatch.setattr(first, "end_thinking", lambda heard: heard(True) or True)
    assert w.chat.answer_now()
    assert wait_until(qapp, lambda: not w.chat.busy, 8) and w.chat._request is not first
    last = w.chat.conversation.messages[-1]
    assert "less dense" in last["content"] and last["thought_s"] >= 0.1 and "thought_lost" not in last      # the lost seconds count
    assert w.s.config.get("models.runs_on") == ["k1"]                                                      # ... and it is remembered


def test_a_model_known_to_run_on_is_asked_again_at_once(qapp, window, monkeypatch):
    w = window
    w.s.config.set("models.runs_on", ["k1"])
    w.server.script = [("think_slow", ["Hmm. "] * 400, 0.05, "Too late."), "Because it is less dense."]
    assert w.chat.send("why does ice float on the ocean in the winter months?")
    assert wait_until(qapp, lambda: w.chat.can_answer_now, 10)
    monkeypatch.setattr(w.chat._request, "end_thinking", lambda heard: heard(True) or True)
    assert w.chat.answer_now()
    assert wait_until(qapp, lambda: not w.chat.busy, 5)                                                    # (12 s would be the wait)
    assert "less dense" in w.chat.conversation.messages[-1]["content"]


def test_the_time_to_think_follows_the_question(qapp, window, monkeypatch):
    w = window
    monkeypatch.setattr(w.chat, "_local_thinks", lambda: True)
    w.s.config.set("reasoning.think_limit_s", 45)
    seen = []
    real = w.chat.client.send
    monkeypatch.setattr(w.chat.client, "send", lambda *a, **k: seen.append((w.chat.allowed_s, k["extra"].get("chat_template_kwargs"))) or real(*a, **k))
    for text in ("fair enough, my friend", "tell me about the way a river finds its bed, from the first spring in the hills down to the sea"):
        w.server.script = ["Yes."]
        assert w.chat.send(text)
        assert wait_until(qapp, lambda: not w.chat.busy, 10)
    assert seen[0] == (15.0, {"reasoning_effort": "low"}) and seen[-1] == (45.0, {"reasoning_effort": "medium"})


def test_the_globe_is_on_with_web_search_and_stays_on(qapp, window):
    w, globe = window, window.page.btn_search
    assert globe.isHidden() and not globe.isChecked()                  # Web search is off when Arnold starts
    w.s.set_web_search(True)
    assert not globe.isHidden() and globe.isChecked() and w.chat.globe is True
    asked = []
    w.chat.search_fn = lambda q, *a, **k: asked.append(q) or websearch.Search(q, [], provider="t", error="offline")
    assert w.chat.send("how do glaciers move downhill?")
    assert wait_until(qapp, lambda: not w.chat.busy, 10)
    assert asked == ["how do glaciers move downhill"] and globe.isChecked()
    assert w.chat.send("good evening, my friend")                      # small talk is not looked up
    assert wait_until(qapp, lambda: not w.chat.busy, 10)
    assert len(asked) == 1
    globe.setChecked(False)                                            # this one stays off the web
    assert w.chat.send("what is the latest python version?")
    assert wait_until(qapp, lambda: not w.chat.busy, 10)
    assert len(asked) == 1 and globe.isChecked()                       # and the next may use it again
    from helpers import instructions

    system = w.server.posts()[-1]["payload"]["messages"][0]["content"]
    assert websearch.MODEL_HINT not in system and "[search:" not in instructions(system)
    w.s.set_web_search(False)
    assert globe.isHidden() and not globe.isChecked()


def test_the_globe_asks_for_one_search_when_only_the_globe_searches(qapp, window):
    w, globe = window, window.page.btn_search
    w.s.config.set("search.mode", "ask")
    w.s.set_web_search(True)
    assert not globe.isHidden() and not globe.isChecked()
    globe.setChecked(True)
    assert w.chat.search_next and w.chat.globe is None
    asked = []
    w.chat.search_fn = lambda q, *a, **k: asked.append(q) or websearch.Search(q, [], provider="t", error="offline")
    assert w.chat.send("how do glaciers move downhill?")
    assert wait_until(qapp, lambda: not w.chat.busy, 10)
    assert asked and not globe.isChecked()


@pytest.mark.parametrize("text", ["how do glaciers move downhill?", "What caused the fall of the Roman Empire?", "tell me about Brazil",
                                  "can you explain the krebs cycle", "Is Pluto larger than Mercury?", "quem foi Santos Dumont?",
                                  "Hey Arnold, who invented the telephone?", "o que causou a segunda guerra mundial?"])
def test_a_question_about_the_world_is_worth_a_search(text):
    assert websearch.worth_searching(text)


@pytest.mark.parametrize("text", ["hello there", "thanks, that was great", "how are you today?", "what do you think about it?",
                                  "draw me a map of Brazil", "write a poem about the sea", "what is my name?", "another one",
                                  "can you explain that again?", "make it blue", "why did you say this?", "escreva um poema sobre o mar",
                                  "calculate the area of a circle of radius 3", "", "ok"])
def test_talk_requests_and_things_to_make_are_not(text):
    assert not websearch.worth_searching(text)


def test_the_floating_chat_says_what_arnold_does_too(qapp, window):
    from PySide6.QtWidgets import QWidget

    from arnold.ui.floating_chat import FloatingChat

    host = QWidget()
    chat = FloatingChat(host, window.s, lambda _t: True)
    window.chat.doing = lambda: ("thinking", 14.2, "")
    html = chat._head({"id": "a1", "role": "assistant", "content": "", "status": "streaming", "opener": "A guess."})
    assert "A guess." in html and "Thinking \u00b7 14 s" in html
    host.deleteLater()
    del window.chat.doing
