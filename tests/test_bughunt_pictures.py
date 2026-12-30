"""Bug hunt, pictures: the owner's conversation 6fc0da7372244970 (Dec 2026) and bfee4b665b5a471c.

- "show me a image of nikita krushev", twice: no picture. The reply itself spelled the name "Nikita Khrushchev";
  Wikipedia finds nothing for the misspelling, and one live check (2026-12-24) also got its search API's
  "cirrussearch-too-busy-error", which Arnold reported as "no picture".
- "show me a ho was the president of URSS in 1960": a one-bar chart titled "Presidents of the USSR in 1960".
"""
from __future__ import annotations

import json
import socket
from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession
from arnold.core import tasks as T
from arnold.core import websearch as W
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from arnold.visual import finder, images
from helpers import FakeRuntime, pump, wait_until


def public(host, port):
    return [(socket.AF_INET, 0, 0, "", ("93.184.216.34", 0))]


def _png() -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QColor, QImage

    img = QImage(32, 24, QImage.Format.Format_RGB32)
    img.fill(QColor("#336699"))
    buf = QByteArray()
    dev = QBuffer(buf)
    dev.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(dev, "PNG")
    return bytes(buf.data())


PAGE = {"query": {"pages": [{"index": 1, "title": "Nikita Khrushchev", "description": "Soviet leader",
                             "thumbnail": {"source": "https://upload.wikimedia.org/k.jpg"}}]}}
BUSY = {"error": {"code": "cirrussearch-too-busy-error", "info": "Search is currently too busy."}}


def opener(api_replies):
    replies, asked = list(api_replies), []

    def open_url(request, timeout):
        asked.append(request.full_url)
        if "api.php" in request.full_url:
            return 200, "application/json", json.dumps(replies.pop(0)).encode()
        return 200, "image/png", _png()
    return open_url, asked


def test_a_busy_wikipedia_is_asked_once_more(qapp):
    open_url, asked = opener([BUSY, PAGE])
    found, error = images.wikimedia("Nikita Khrushchev", open_url=open_url, resolve=public, pause=0)
    assert not error and len(found) == 1 and sum("api.php" in u for u in asked) == 2


def test_a_wikipedia_still_busy_says_busy_not_no_picture(qapp):
    open_url, _ = opener([BUSY, BUSY])
    found, error = images.wikimedia("Nikita Khrushchev", open_url=open_url, resolve=public, pause=0)
    assert found == [] and "busy" in error and "no picture" not in error


@pytest.mark.parametrize("subject, answer, respelled", [
    ("nikita krushev", "Nikita Khrushchev led the Soviet Union during the 1950s and 1960s.", "Nikita Khrushchev"),
    ("the eifel tower", "The Eiffel Tower is in Paris.", "The Eiffel Tower"),   # the reply's spelling and case
    ("the Eiffel Tower", "The Eiffel Tower is in Paris.", ""),                 # spelled right: nothing to retry
    ("a red fox", "Foxes are small omnivores.", ""),                            # no close name in the reply
])
def test_a_misspelled_subject_is_respelled_from_the_reply(subject, answer, respelled):
    assert images.respell(subject, answer) == respelled


# -- the chat turn -----------------------------------------------------------------------------------------------
@pytest.fixture
def world(qapp, fake_openai, keyring_backend, monkeypatch):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("reasoning.stream", False)
    cfg.set("visual.mode", "auto")
    cfg.set("search.mode", "auto")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True), web_search=True)
    chat = ChatSession(services)
    chat.search_fn = lambda *a, **k: W.Search("x", provider="the web")
    looked = []

    def find(subject, lang="en", avoid=(), **kw):
        looked.append(subject)
        if "khrushchev" not in subject.lower():
            return finder.Found("none", subject)
        return finder.Found("shown", subject, "Nikita Khrushchev", "Soviet leader", _png(), step="title")
    monkeypatch.setattr(finder, "find", find)
    return SimpleNamespace(s=services, chat=chat, server=fake_openai, looked=looked)


def settle(qapp, w):
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    pump(qapp, 0.3)
    assert wait_until(qapp, lambda: isinstance(w.chat.conversation.messages[-1].get("visual"), dict), 5), w.looked


def test_a_misspelled_name_is_found_by_wikipedias_own_near_titles(qapp):
    """Since 0.97 no reply is needed for it: the nearest titles are asked for, spelling mistakes forgiven (seen live, 2026-12-30)."""
    open_url, asked = opener([{"query": {"pages": [{"title": "Nikita krushev", "missing": True}]}}, PAGE])
    found = finder.find("nikita krushev", open_url=open_url, resolve=public, pause=0)
    assert (found.state, found.title, found.respelled) == ("shown", "Nikita Khrushchev", True)
    assert "gpsprofile=fuzzy" in asked[1]


def test_a_thing_that_was_described_is_looked_for_by_the_name_the_reply_gives(qapp, world):
    world.server.script = ["Nikita Khrushchev led the Soviet Union during the 1950s and 1960s."]
    world.chat.send("show me a image of the soviet leader after stalin")
    settle(qapp, world)
    assert world.looked == ["the soviet leader after stalin", "Nikita Khrushchev"]
    assert world.chat.conversation.messages[-1]["visual"]["spec"]["kind"] == "image"


def test_show_me_who_is_a_picture_of_the_person_the_reply_names_never_a_chart(qapp, world):
    world.server.script = ["Nikita Khrushchev held the top power in the USSR in 1960, as First Secretary and Premier.",
                           json.dumps({"version": 2, "kind": "plot", "chart": "bar", "title": "Presidents of the USSR",
                                       "summary": "x", "categories": ["Khrushchev"],
                                       "series": [{"name": "Power", "values": [1]}]})]
    world.chat.send("show me a ho was the president of URSS in 1960")
    settle(qapp, world)
    shown = world.chat.conversation.messages[-1]["visual"]["spec"]
    assert shown["kind"] == "image" and world.looked == ["Nikita Khrushchev"]
    assert len(world.server.posts()) == 1                                   # the reply only: no chart was asked for


@pytest.mark.parametrize("text, person", [
    ("show me a ho was the president of URSS in 1960", True), ("show me who was the president of the USSR in 1960", True),
    ("show me who's the CEO of Nvidia", True), ("mostre quem foi o presidente do Brasil em 1960", True),
    ("show me who won the world cup in each year", False),             # teams and years: a chart or a timeline
    ("show me who I am in your memory", False), ("show me who you are", False),
    ("show me how a ho chi minh trail map looked", False), ("who was the president of the USSR in 1960?", False),
])
def test_show_me_who_is_or_was_asks_for_a_person(text, person):
    assert images.wants_person(text) is person
