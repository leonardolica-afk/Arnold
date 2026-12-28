"""Arnold knows today's date, and the time when it is asked (0.43).

Before, only the greeting carried the clock: "what time is it?" reached a model with no clock, and in the
owner's conversation of 2026-12-25 Arnold called 0.40, released that day, "from yesterday". Every prompt now
says the date (it changes once a day); the minute is added only when the message asks for the time, so the
rest of the turns keep the same prompt."""
from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import pytest

from arnold.core import clock

FIXED = dt.datetime(2026, 12, 25, 13, 42, 7, tzinfo=dt.timezone(dt.timedelta(hours=-3)))


@pytest.fixture
def fixed_clock(monkeypatch):
    monkeypatch.setattr(clock, "local_now", lambda: FIXED)


def test_the_date_line_names_the_day(fixed_clock):
    line = clock.now_line("tell me a joke")
    assert "Friday 25 December 2026" in line and "13:42" not in line


@pytest.mark.parametrize("text", ["what time is it?", "What's the time?", "what day is it today?",
                                  "what's today's date?", "what is the date", "what year is it?",
                                  "que horas são?", "que dia é hoje?", "qual a data de hoje?",
                                  "what day of the week is it?", "que dia da semana é hoje?"])
def test_a_question_about_the_time_gets_the_minute(fixed_clock, text):
    assert clock.asks_the_time(text)
    line = clock.now_line(text)
    assert "Friday 25 December 2026" in line and "13:42" in line and "UTC-03:00" in line


@pytest.mark.parametrize("text", ["tell me a joke", "how long does it take to boil an egg?",
                                  "what's the best time to visit Lisbon?", "time flies",
                                  "how much time do I need for the museum?", "what is the date of the election?"])
def test_other_questions_do_not(text):
    assert not clock.asks_the_time(text)


def test_the_web_search_and_the_chat_agree_on_what_a_clock_question_is():
    from arnold.core import websearch

    for text in ("what time is it?", "que horas são?", "what's today's date?"):
        assert clock.asks_the_time(text) and not websearch.needs_web(text)


@pytest.fixture
def world(qapp, fake_openai, keyring_backend, fixed_clock):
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
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    return SimpleNamespace(chat=ChatSession(services), server=fake_openai)


def _ask(qapp, world, text: str) -> str:
    from helpers import wait_until

    world.server.reply = "Sure."
    assert world.chat.send(text)
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    return "\n".join(m["content"] for m in world.server.posts()[-1]["payload"]["messages"])


def test_every_turn_knows_the_date_and_only_a_clock_question_the_minute(qapp, world):
    plain = _ask(qapp, world, "tell me a joke")
    assert "Friday 25 December 2026" in plain and "13:42" not in plain
    timed = _ask(qapp, world, "what time is it in Tokyo?")
    assert "13:42" in timed
