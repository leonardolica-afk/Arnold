"""The Conversational Cortex's opener is spoken first, before the reasoning model's reply (fake voice worker)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from helpers import FakeRuntime, pump, wait_until
from test_voice import fake_worker  # noqa: F401  (the fake voice worker, shared with test_voice)


@pytest.fixture
def talk(qapp, fake_worker, fake_openai, keyring_backend, monkeypatch):  # noqa: F811
    from arnold.chat import ChatSession
    from arnold.core import tasks as T
    from arnold.core.config import ConfigStore
    from arnold.core.conversations import ConversationStore
    from arnold.core.credentials import CredentialStore
    from arnold.core.identity import Brain
    from arnold.voice.director import SpeechDirector

    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    s = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                        conversations=ConversationStore(), tasks=T.TaskStore(),
                        runtime=FakeRuntime(fake_openai.url, ready=True))
    s.voice = fake_worker.VoiceService(cfg)
    s.chat = ChatSession(s)
    s.speech = SpeechDirector(s)
    s.voice.start()
    assert wait_until(qapp, lambda: s.voice.state == "ready", 15)
    spoken = []
    speak = s.voice.speak
    monkeypatch.setattr(s.voice, "speak", lambda text, *a, **k: spoken.append(text) or speak(text, *a, **k))
    yield SimpleNamespace(s=s, spoken=spoken)
    s.voice.shutdown()


def reply(s):
    message = s.chat.conversation.add("assistant", "", status="streaming")
    s.chat.message_added.emit(message)
    return message


def update(s, message, **values):
    message.update(values)
    s.chat.message_updated.emit(message["id"])


def test_the_opener_is_the_first_chunk_spoken(qapp, talk):
    s = talk.s
    message = reply(s)
    update(s, message, opener="Let me look that up for you.")
    update(s, message, content="The president is Lula. He took office in January.", status="ok")
    assert talk.spoken and talk.spoken[0] == "Let me look that up for you."
    assert any("Lula" in t for t in talk.spoken[1:])
    assert s.speech.heard_until(message["id"]) in (None, 0)       # the reply's highlight has not moved yet


def test_an_opener_after_the_reply_began_is_not_spoken(qapp, talk):
    s = talk.s
    message = reply(s)
    update(s, message, content="The president is Lula. ")
    update(s, message, opener="Let me look that up for you.")
    update(s, message, content="The president is Lula. He took office in January.", status="ok")
    assert all("look that up" not in t for t in talk.spoken)


def watch_player(s, monkeypatch):
    """The texts the player was given, in order (the voice requests mapped back to their text)."""
    texts, enqueued = {}, []
    speak, enqueue = s.voice.speak, s.voice.player.enqueue

    def spy_speak(text, *a, **k):
        req = speak(text, *a, **k)
        texts[req] = text
        return req

    def spy_enqueue(key, *a, **k):
        enqueued.append(texts.get(key, key))
        return enqueue(key, *a, **k)

    monkeypatch.setattr(s.voice, "speak", spy_speak)
    monkeypatch.setattr(s.voice.player, "enqueue", spy_enqueue)
    return enqueued


FIRST = "Ice floating on water, that is a good one, let me work through it."
SECOND = "I'm on the hydrogen bonds now."


def test_each_new_cortex_line_is_spoken_before_the_reply(qapp, talk):
    s = talk.s
    message = reply(s)
    update(s, message, opener=FIRST, opener_lines=[FIRST])
    update(s, message, opener=f"{FIRST} {SECOND}", opener_lines=[FIRST, SECOND])
    update(s, message, content="Ice floats because it is less dense.", status="ok")
    assert talk.spoken[:2] == [FIRST, SECOND]
    assert any("less dense" in t for t in talk.spoken[2:])


def test_a_cortex_line_waits_for_the_one_being_said(qapp, talk, monkeypatch):
    s = talk.s
    enqueued = watch_player(s, monkeypatch)
    message = reply(s)
    update(s, message, opener=FIRST, opener_lines=[FIRST])
    assert wait_until(qapp, lambda: enqueued, 5)
    update(s, message, opener=f"{FIRST} {SECOND}", opener_lines=[FIRST, SECOND])
    pump(qapp, 0.2)
    assert enqueued == [FIRST]                         # its audio is back, but the first line is still heard
    assert wait_until(qapp, lambda: len(enqueued) == 2, 5) and enqueued == [FIRST, SECOND]


def test_a_cortex_line_not_yet_heard_is_dropped_when_the_reply_begins(qapp, talk, monkeypatch):
    s = talk.s
    enqueued = watch_player(s, monkeypatch)
    message = reply(s)
    update(s, message, opener=FIRST, opener_lines=[FIRST])
    assert wait_until(qapp, lambda: enqueued, 5)
    update(s, message, opener=f"{FIRST} {SECOND}", opener_lines=[FIRST, SECOND])
    pump(qapp, 0.1)
    update(s, message, content="Ice floats because it is less dense.", status="ok")
    assert wait_until(qapp, lambda: len(enqueued) == 2, 5)
    pump(qapp, 1.5)
    assert enqueued[0] == FIRST and "less dense" in enqueued[1] and SECOND not in enqueued


def test_a_reply_answered_again_is_spoken_from_its_first_word(qapp, talk):
    # the Cortex broke off mid-reply and the reasoning model answered instead (ChatSession._on_finished)
    s = talk.s
    message = reply(s)
    update(s, message, content="Good evening! I hope your day went really well, and that the")
    message["content"] = ""
    before = len(talk.spoken)
    s.chat.reply_restarted.emit(message["id"])
    update(s, message, content="Good evening, Sam. How can I help tonight?", status="ok")
    assert " ".join(talk.spoken[before:]) == "Good evening, Sam. How can I help tonight?"   # 0.37: "Sam. How ..."
    assert wait_until(qapp, lambda: not s.speech.active, 10)


def test_speech_pauses_while_the_big_model_still_thinks(qapp, talk):
    """The first take is heard, nothing follows for a while: Arnold is at work, not speaking (the eye kept its
    speaking pose, silent, for as long as the big model thought)."""
    s = talk.s
    seen = []
    s.speech.speech_started.connect(lambda *_: seen.append("started"))
    s.speech.speech_paused.connect(lambda *_: seen.append("paused"))
    s.speech.speech_resumed.connect(lambda *_: seen.append("resumed"))
    s.speech.speech_finished.connect(lambda *_: seen.append("finished"))
    message = reply(s)
    update(s, message, opener=FIRST, opener_lines=[FIRST])
    assert wait_until(qapp, lambda: "paused" in seen, 10)
    assert not s.speech.speaking and s.speech.active                 # stoppable, but not talking
    assert s.speech.level_at(0.0) is None
    update(s, message, content="Ice floats because it is less dense than water. ")
    assert wait_until(qapp, lambda: "resumed" in seen, 10) and s.speech.speaking
    update(s, message, content="Ice floats because it is less dense than water. That is all.", status="ok")
    assert wait_until(qapp, lambda: "finished" in seen, 10)
    assert seen[0] == "started" and seen.count("started") == 1 and seen[-1] == "finished"
    assert seen.index("paused") < seen.index("resumed")


def test_a_stop_during_the_pause_ends_the_speech_once(qapp, talk):
    s = talk.s
    seen = []
    s.speech.speech_paused.connect(lambda *_: seen.append("paused"))
    s.speech.speech_resumed.connect(lambda *_: seen.append("resumed"))
    s.speech.speech_finished.connect(lambda *_: seen.append("finished"))
    message = reply(s)
    update(s, message, opener=FIRST, opener_lines=[FIRST])
    assert wait_until(qapp, lambda: "paused" in seen, 10)
    s.speech.stop_speaking()
    pump(qapp, 0.6)
    assert seen == ["paused", "finished"] and not s.speech.active
