"""The Conversational Cortex's opener is spoken first, before the reasoning model's reply (fake voice worker)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from helpers import FakeRuntime, wait_until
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
