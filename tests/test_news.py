"""What is new in Arnold is read from its record: at once, all of it, and since the right day (``record/news.py``)."""
from __future__ import annotations

import datetime as dt

import pytest
from test_record import lib, turn, world  # noqa: F401 - the fixtures of the turn

from arnold.core import about
from arnold.core.memory import MemoryStore
from arnold.record import entries, news, speak
from arnold.visual import sets
from arnold.visual.spec import checked_proposal

LIST = """show me the updates|show me your updates|can you show me the new updates?|explain in detail those new updates since our last session|what's new?|what is new with you?|what changed since we last talked?|
what has changed in you?|what can you do now that you could not do last week?|what you can do now that you couldn't before|tell me about your latest updates|walk me through the recent changes in you|what are the latest updates?|
list all the new versions|show me the arnold updates|explain the new updates, please|hey arnold, show me the latest updates in detail|what changed in the last versions?|what did they change in you since last week?|
so what's new since yesterday?|what are your new features?|show me what's new|explain me the updates|updates please|did you get any updates?|have you been updated since last time?|any updates since our last chat?|
what improvements did you get?|tell me everything that changed since last session|give me the changelog|what's different about you now?|mostre o que há de novo|is there a new version of you?|
quais as novidades?|o que mudou em você?|me mostra as atualizações|explique as novas atualizações em detalhes|o que há de novo?|o que você faz agora que não fazia antes?"""
ONE = """tell me about version 0.108|explain 0.105 in detail|what changed in 0.99?|show me version 0.110|explique a versão 0.104|what does 0.109 do?|tell me more about 0.107|0.109?|and 0.106?|version 0.99|what is new in 0.107?"""
NEITHER = """show me the updates on the war|what's new in physics?|what changed in my notes?|show me the changes in the file|are there updates for windows?|update my notes|show me your latest UI updates|why did you change the way you draw in 0.60?|
compare 0.10 and 0.62 of yourself|what is 0.50 of 30?|how do updates work?|show me a chart of the changes in population|quais as novidades do futebol?|what can you do?|new york|what's new on netflix?|i updated my computer|
what would you change about yourself?|what has changed in the world since 1990?|tell me about your eye|multiply 0.25 by 8|explain the updates to the tax law|
any updates on the order?|did you update the note?|show me the latest version of the document|explain the version control system|the updates are nice|thanks for the update|i have no updates|what does 0.50 mean?|give me an update on the project|
what version are you?|what's new today?|can you change?|i got new updates|0.99?|show me what changed|what are the latest updates on the election?"""


@pytest.mark.parametrize("text", [t.strip() for t in LIST.split("|")])
def test_who_asks_what_is_new_gets_the_record(text):
    found = news.asked(text)
    assert found is not None and not found.version, text
    assert speak.subject(text) == text                       # what is said next goes on about Arnold


@pytest.mark.parametrize("text", [t.strip() for t in ONE.split("|")])
def test_one_version_by_its_number(text):
    found = news.asked(text)
    assert found is not None and found.version in text, text


@pytest.mark.parametrize("text", [t.strip() for t in NEITHER.split("|")])
def test_what_is_new_elsewhere_is_none_of_it(text):
    assert news.asked(text) is None, text


def _day(ver: str) -> str:
    return next(d for v, d, _n in about.CHANGELOG if v == ver)


def test_since_the_last_talk_every_version_is_named():
    told = news.reply("show me the updates", since=("0.102", "2026-12-30T20:00:00+00:00"))
    newer = [v for v, _d, _n in about.CHANGELOG if about._version_key(v) > (0, 102)]
    assert all(v in told.words for v in newer[:news.MOST]) and "0.102" in told.words and "30 December" in told.words
    assert told.main in newer and entries.by_id()[f"version.{told.main}"].short in told.words
    assert checked_proposal(told.spec) == told.spec and told.spec["title"] == entries.by_id()[f"version.{told.main}"].visuals[0]["title"]
    assert [p["label"] for p in told.picks["items"]] == [v for v in newer if v != told.main][:news.MOST - 1]


def test_the_more_is_asked_for_the_more_is_told():
    newest = [v for v, _d, _n in about.CHANGELOG[:4]]                 # (0.107 was written here and dropped off the list)
    since = (newest[3], "2026-12-30T20:00:00+00:00")
    brief, whole = news.reply("show me the updates", since=since), news.reply("explain the new updates in detail", since=since)
    assert len(whole.words) > 1.5 * len(brief.words)
    for ver in newest[:3]:
        short = entries.by_id()[f"version.{ver}"].short
        assert short in whole.words and (ver == brief.main or short not in brief.words)


def test_a_repair_is_not_the_most_important_news():
    versions = ["0.57", "0.55"]                                  # all repairs; a change of the small mind and the interface
    assert news.weightiest(versions) == "0.55"
    assert news.weightiest(["0.50"]) == "0.50"


def test_nothing_new_is_said_and_the_newest_are_shown():
    told = news.reply("what's new?", since=(about.VERSION, "2026-12-31T20:00:00+00:00"))
    assert "Nothing new since we last spoke" in told.words and about.VERSION in told.words and told.spec


def test_last_week_counts_by_the_day_and_not_by_the_last_talk():
    now = dt.datetime(2026, 12, 31, 12, tzinfo=dt.timezone.utc)
    told = news.reply("what can you do now that you could not do last week?", since=(about.VERSION, now.isoformat()), now=now)
    first = entries.by_id()[f"version.{told.main}"].date
    assert first >= "2026-12-21" and "Nothing new" not in told.words and len(told.picks["items"]) >= 3


def test_since_a_version_named():
    newest = [v for v, _d, _n in about.CHANGELOG[:5]]                 # (a version written here would be too old for the list one day, as 0.106 was)
    told = news.reply(f"what changed since {newest[3]}?")
    assert all(f"**{v}:" in told.words for v in newest[:3]) and not any(f"**{v}:" in told.words for v in newest[3:])


@pytest.mark.parametrize("text, nth", [("tell me more about the second one", 2), ("the third one in detail please", 3), ("ok, explain the first", 1), ("what about the last one?", 0), ("me fale mais sobre a segunda", 2), ("explique a terceira em detalhes", 3)])
def test_a_list_can_be_pointed_into(text, nth):
    """"Tell me more about the second one" went to the big model: 69 s, and a picture of something else (2026-12-31)."""
    told = news.reply("show me the updates", since=("0.109", "2026-12-30T20:00:00+00:00"))
    order = [told.main, *(p["label"] for p in told.picks["items"])]
    assert news.pointed(text, told.picks) == order[nth - 1]


@pytest.mark.parametrize("text", ["tell me about the second world war", "the last one who spoke was my sister", "give me a second", "who was the first president?", "first, show me a cat", "the twentieth one"])
def test_other_words_do_not_point_into_it(text):
    told = news.reply("show me the updates", since=("0.109", "2026-12-30T20:00:00+00:00"))
    assert news.pointed(text, told.picks) == ""


def test_pointing_needs_a_list():
    assert news.pointed("tell me more about the second one", None) == "" and news.pointed("the second one", {"items": [{"label": "More", "say": "x"}]}) == ""


def test_the_one_pointed_at_is_told_at_once(qapp, world, talked):  # noqa: F811
    turn(qapp, world, "show me the updates")
    picks = world.chat.conversation.messages[-1]["picks"]
    assert turn(qapp, world, "tell me more about the second one") == []
    assert world.chat.conversation.messages[-1]["content"].startswith(f"**{picks['items'][0]['label']}:")


def test_one_older_version_is_not_told_as_many():
    edge = about.CHANGELOG[news.MOST + 1][0]
    assert "And 1 older one, on" in news.reply(f"what changed since {edge}?").words


def test_many_versions_are_not_all_read_aloud():
    told = news.reply("show me the updates", since=("0.50", "2026-12-26T20:00:00+00:00"))
    assert len(told.picks["items"]) == news.MOST - 1 and "older" in told.words and len(told.words) < 2600


def test_one_version_in_words_and_pictures():
    e = entries.by_id()["version.0.108"]
    plain, deep = news.reply("tell me about version 0.108"), news.reply("explain 0.108 in detail")
    assert e.short in plain.words and e.why in plain.words and e.deep not in plain.words and not plain.picks
    assert e.deep[:200] in deep.words and e.before in deep.words and e.cost in deep.words
    assert sets.views(plain.spec)[0]["title"] == e.visuals[0]["title"] and len(sets.views(deep.spec)) >= len(sets.views(plain.spec)) >= 2


def test_it_frames_the_answer_in_the_language_of_the_question():
    told = news.reply("quais as novidades?", since=("0.106", "2026-12-30T20:00:00+00:00"))
    assert "30 de dezembro" in told.words and "em ingl\u00eas" in told.words
    assert "Nada de novo" in news.reply("o que mudou em você?", since=(about.VERSION, "2026-12-31T20:00:00+00:00")).words


# -- the last talk ---------------------------------------------------------------------------------------------------------
def test_the_version_of_the_last_talk(tmp_path):
    store = MemoryStore(tmp_path / "a.db")
    assert store.version_before("2026-12-31T00:00:00+00:00") is None
    say = lambda ident, ts: store.record_message({"id": ident, "role": "user", "content": "hello there", "ts": ts, "status": "ok"}, "c1")  # noqa: E731
    store.append_event("self.version", "", source="self", ref="0.102", ts="2026-12-29T10:00:00+00:00")
    say("m1", "2026-12-30T10:00:00+00:00")
    store.append_event("self.version", "", source="self", ref="0.109", ts="2026-12-31T08:00:00+00:00")      # started, and nothing was said
    store.append_event("self.version", "", source="self", ref="0.110", ts="2026-12-31T09:00:00+00:00")
    say("m2", "2026-12-31T09:30:00+00:00")
    assert store.version_before("2026-12-31T09:00:00+00:00") == ("0.102", "2026-12-30T10:00:00+00:00")
    assert store.version_before("2026-12-31T10:00:00+00:00") == ("0.110", "2026-12-31T09:30:00+00:00")
    store.close()


# -- in a turn -------------------------------------------------------------------------------------------------------------
LAST = ("0.110", "2026-12-31T09:30:00+00:00")             # the last talk, for a list of several whatever day the newest version came out


@pytest.fixture
def talked(monkeypatch):
    real = news.reply
    monkeypatch.setattr(news, "reply", lambda text, since=None, **more: real(text, LAST, **more))      # (this stand-in chat has no memory to ask)


def test_no_model_is_asked_and_the_next_question_has_the_entry(qapp, world, talked):  # noqa: F811
    assert turn(qapp, world, "show me the updates") == []
    reply = world.chat.conversation.messages[-1]
    assert about.VERSION in reply["content"] and reply["visual"]["spec"] and reply["picks"] and reply["status"] == "ok"
    ver = reply["picks"]["items"][0]["label"]
    assert turn(qapp, world, reply["picks"]["items"][0]["say"]) == []
    assert entries.by_id()[f"version.{ver}"].short in world.chat.conversation.messages[-1]["content"]
    world.server.script = ["Because it was asked for."]
    asked = turn(qapp, world, "why?")
    assert f"Version: {ver}" in asked[0]["payload"]["messages"][0]["content"]


def test_asked_again_the_model_tells_it_itself(qapp, world):  # noqa: F811
    turn(qapp, world, "show me the updates")
    text = world.chat.prepare_regenerate(world.chat.conversation.messages[-1]["id"])
    world.server.script = ["In my own words."]
    assert len(turn(qapp, world, text)) >= 1


def test_without_the_record_it_is_not_read(qapp, world):  # noqa: F811
    world.s.config.set("record.core", False)
    world.server.script = ["Something."]
    assert len(turn(qapp, world, "show me the updates")) >= 1


# -- its parts by their own name -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["where does Laya fit?", "what is the decision model?", "how does the brainstem reflex work?", "what does the decision model do?", "onde entra a Laya?"])
def test_a_part_with_a_name_of_its_own_is_arnolds(lib, text):  # noqa: F811
    assert speak.subject(text) == text and speak.find(text, lib).entries[0].id == "part.reflex"


@pytest.mark.parametrize("text", ["my friend Laya is coming for dinner", "write a story about Laya and her dog", "what is a good decision model for hiring?"])
def test_the_same_word_in_other_company_is_not(text):
    assert speak.subject(text) == ""


@pytest.mark.parametrize("portuguese", [False, True])
def test_the_introduction_knows_that_it_remembers(portuguese):
    says = speak.tour(portuguese)[1]
    assert "don't recall" not in says and "ainda n\u00e3o me lembro" not in says
    assert ("conversas" if portuguese else "earlier conversations") in says


# -- under the reply -------------------------------------------------------------------------------------------------------
def test_the_others_can_be_picked_under_the_reply(qapp):
    from arnold.ui.chat_page import ALL_VERSIONS, MessageBubble

    bubble = MessageBubble({"id": "a", "role": "assistant", "content": "News.", "status": "ok", "picks": news.reply("show me the updates", LAST).picks | {"lead": "<b>More</b>"}}, "Arnold")
    heard = []
    bubble.picked.connect(heard.append)
    assert not bubble.choices.isHidden() and "&lt;b&gt;" in bubble.choices.text()
    for link in ("0", ALL_VERSIONS, "99", "http://x"):
        bubble.choices.linkActivated.emit(link)
    assert len(heard) == 2 and heard[0].startswith("Explain version 0.") and heard[1] == ""
    plain = MessageBubble({"id": "b", "role": "assistant", "content": "Hello.", "status": "ok"}, "Arnold")
    assert plain.choices.isHidden()
