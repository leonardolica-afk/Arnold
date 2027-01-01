"""0.113: where a photograph comes from when Wikipedia has none or does not answer: Wikimedia Commons, Openverse, and with the
owner's leave any website. The sites are stand-ins; Commons' answers have the shape of the real ones of 2026-12-31."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse

import pytest
from test_bughunt_pictures import _png, public
from test_photo_requests import captions, world  # noqa: F401 - the turn with a stand-in Wikipedia

from arnold.core import websearch as W
from arnold.visual import finder, photos, sources

RESULTS = ('<table><tr><td><a class="result-link" href="{0}">{1}</a></td></tr><tr><td class="result-snippet">x</td></tr></table>')


def commons(*names, artist="<a href='x'>Ana Lima</a>", licence="CC BY-SA 4.0", host="upload.wikimedia.org", width=960) -> dict:
    return {"query": {"pages": [{"title": f"File:{n}", "index": k, "imageinfo": [{
        "thumburl": f"https://{host}/{urllib.parse.quote(n)}?utm_source=x", "thumbwidth": width, "mime": "image/jpeg",
        "extmetadata": {"Artist": {"value": artist}, "LicenseShortName": {"value": licence}}}]} for k, n in enumerate(names, 1)]}}


def openverse(*names, host="api.openverse.org") -> dict:
    return {"results": [{"id": str(k), "title": n, "creator": "Rui Costa", "license": "by", "license_version": "2.0", "source": "flickr", "width": 900,
                         "thumbnail": f"https://{host}/v1/images/{k}/thumb/"} for k, n in enumerate(names, 1)]}


@pytest.fixture(autouse=True)
def at_once(monkeypatch):
    monkeypatch.setattr(sources, "BUSY_S", 0)


class Web:
    """The web as a table: a part of the address, and what stands there (bytes, a dict, or an error)."""

    def __init__(self, **there) -> None:
        self.there, self.asked = {"commons.wikimedia.org": commons(), "api.openverse.org/v1/images/?": openverse(), "lite.duckduckgo.com": b"", **there}, []

    def __call__(self, request, timeout, *_):
        url = request.full_url
        self.asked.append(url)
        for part, what in self.there.items():
            if part in url:
                if isinstance(what, Exception):
                    raise what
                if isinstance(what, dict):
                    return 200, "application/json", json.dumps(what).encode()
                return 200, "text/html", what
        return 200, "image/png", _png()

    def find(self, subject, reach=sources.OPEN, **kw):
        sources.forget()
        return sources.find(subject, reach, open_url=self, fetch=self, resolve=public, **kw)


def busy(url="https://x"):
    return urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)


# -- one place after the other ------------------------------------------------------------------------------------------
def test_commons_comes_first_and_says_whose_it_is():
    web = Web(**{"commons.wikimedia.org": commons("Polar bear cub.jpg", "Cub Red Panda almost falling.jpg")})
    photo, asked = web.find("a red panda cub")
    assert (photo.name, photo.source) == ("Cub Red Panda almost falling", "Wikimedia Commons") and photo.credit == "Ana Lima, CC BY-SA 4.0, Wikimedia Commons"
    assert asked == ["Wikimedia Commons"] and not any("openverse" in u for u in web.asked)


def test_openverse_is_asked_when_commons_has_none_or_is_busy():
    for there in (commons("Polar bear.jpg"), busy(), {"error": {"code": "cirrussearch-too-busy-error"}}):
        web = Web(**{"commons.wikimedia.org": there, "api.openverse.org/v1/images/?": openverse("Blue door in Porto", "Red panda")})
        photo, asked = web.find("red panda")
        assert (photo.name, photo.source) == ("Red panda", "Openverse") and photo.credit == "Rui Costa, CC BY 2.0, flickr, via Openverse"
        assert asked == ["Wikimedia Commons", "Openverse"]
    assert "mature=false" in next(u for u in web.asked if "/images/?" in u)


def test_the_choice_of_the_owner_is_kept_to():
    page = b'<html><head><title>Red panda</title><meta property="og:image" content="https://zoo.example/a.jpg"></head></html>'
    there = {"lite.duckduckgo.com": RESULTS.format("https://zoo.example/panda", "Red panda").encode(), "zoo.example/panda": page}
    web = Web(**there)
    assert web.find("red panda", sources.WIKIMEDIA) == (None, ["Wikimedia Commons"]) and len(web.asked) == 1
    web = Web(**there)
    assert web.find("red panda", sources.OPEN)[0] is None and not any("duckduckgo" in u or "zoo" in u for u in web.asked)
    photo, asked = Web(**there).find("red panda", sources.ANY)
    assert (photo.source, photo.name) == ("zoo.example", "Red panda") and asked[-1] == "other websites" and "not known" in photo.credit


def test_a_website_s_picture_may_stand_at_a_relative_address_and_the_search_is_a_careful_one():
    sent = []
    web = Web(**{"lite.duckduckgo.com": RESULTS.format("https://zoo.example/panda", "Red panda | The zoo").encode(),
                 "zoo.example/panda": b'<meta name="twitter:image" content="/big/panda.jpg">'})

    def look(request, timeout, *_):
        sent.append((request.full_url, request.data))
        return web(request, timeout)
    sources.forget()
    photo, _ = sources.find("red panda", sources.ANY, open_url=look, fetch=look, resolve=public)
    assert photo.source == "zoo.example" and sent[-1][0] == "https://zoo.example/big/panda.jpg"
    assert b"kp=1" in next(d for u, d in sent if "duckduckgo" in u)


# -- what is not the thing ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["Grave of Marie Curie.jpg", "Marie Curie street sign.jpg", "Marie Curie signature.png", "Statue of Marie Curie.jpg", "Curie temperature.jpg", "Pierre Curie.jpg", "Marie Currie.jpg"])
def test_a_picture_near_the_name_is_not_the_person(name):
    assert Web(**{"commons.wikimedia.org": commons(name)}).find("Marie Curie", sources.WIKIMEDIA)[0] is None


def test_who_asks_for_the_statue_gets_the_statue():
    assert Web(**{"commons.wikimedia.org": commons("Statue of Marie Curie.jpg")}).find("statue of Marie Curie", sources.WIKIMEDIA)[0] is not None


def test_the_name_that_says_no_more_comes_first():
    web = Web(**{"commons.wikimedia.org": commons("Red panda eating bamboo beside two visitors in winter.jpg", "Red panda 2019.jpg")})
    assert web.find("red panda")[0].name == "Red panda 2019"


def test_a_wrong_one_is_not_shown_again_and_a_tiny_one_never():
    web = Web(**{"commons.wikimedia.org": commons("Red panda.jpg", "Red panda 2.jpg")})
    assert web.find("red panda", avoid=("Red panda",))[0].name == "Red panda 2"
    assert Web(**{"commons.wikimedia.org": commons("Red panda.jpg", width=90)}).find("red panda", sources.WIKIMEDIA)[0] is None


@pytest.mark.parametrize("word", ["him", "that", "", "the", "my wife"])
def test_a_word_that_points_is_asked_of_nobody(word):
    web = Web()
    assert web.find(word, sources.ANY) == (None, []) and web.asked == []


# -- manners ------------------------------------------------------------------------------------------------------------
def test_a_place_that_asks_for_a_pause_gets_it():
    sources.forget()
    web = Web(**{"api.openverse.org/v1/images/?": busy()})
    for _ in range(3):
        sources.find("red panda", sources.OPEN, open_url=web, fetch=web, resolve=public)
    assert sum("openverse" in u for u in web.asked) == 1
    sources.forget()


def test_a_search_that_is_full_for_a_second_is_asked_once_more(monkeypatch):
    monkeypatch.setattr(sources, "BUSY_S", 0)
    answers = [{"error": {"code": "cirrussearch-too-busy-error"}}, commons("Red panda.jpg")]
    web = Web()

    def go(request, timeout, *_):
        return (200, "application/json", json.dumps(answers.pop(0)).encode()) if "api.php" in request.full_url else web(request, timeout)
    sources.forget()
    assert sources.find("red panda", sources.WIKIMEDIA, open_url=go, fetch=go, resolve=public)[0].name == "Red panda" and answers == []


@pytest.mark.parametrize("host", ["www.istockphoto.com", "stock.adobe.com", "br.pinterest.com"])
def test_a_shop_s_picture_with_its_watermark_is_left(host):
    web = Web(**{"lite.duckduckgo.com": RESULTS.format(f"https://{host}/panda", "Red panda").encode(), f"{host}/panda": b'<meta property="og:image" content="/a.jpg">'})
    assert web.find("red panda", sources.ANY)[0] is None and not any(host in u for u in web.asked)


def test_the_time_for_all_of_them_is_limited(monkeypatch):
    web = Web(**{"commons.wikimedia.org": commons("Polar bear.jpg")})
    assert web.find("red panda", sources.ANY, until=time.monotonic() - 1) == (None, []) and web.asked == []


# -- after Wikipedia ------------------------------------------------------------------------------------------------------
def after(monkeypatch, wiki, photo=None, asked=("Wikimedia Commons", "Openverse")):
    got = []
    monkeypatch.setattr(finder, "find", lambda *a, **k: wiki)
    monkeypatch.setattr(sources, "find", lambda subject, reach, avoid=(), **k: got.append((subject, reach)) or (photo, list(asked)))
    return got


PHOTO = sources.Photo(b"1", "Cub Red Panda almost falling", "Ana Lima, CC BY-SA 4.0, Wikimedia Commons", "Wikimedia Commons")


def test_what_wikipedia_shows_needs_nobody_else(monkeypatch):
    got = after(monkeypatch, finder.Found("shown", "x", "Red panda", "mammal", b"1"))
    assert finder.look("x", reach=sources.OPEN).source == "Wikipedia" and got == []


@pytest.mark.parametrize("wiki, asked_for, reason", [
    (finder.Found("none", "marei curie"), "marei curie", "no article"), (finder.Found("bare", "marei curie", "Marie Curie", "physicist"), "Marie Curie", "no free picture"),
    (finder.Found("error", "marei curie", error="Wikipedia is busy right now; ask again in a moment."), "marei curie", "did not answer")])
def test_the_others_are_asked_and_the_reply_says_why_and_whose(monkeypatch, wiki, asked_for, reason):
    got = after(monkeypatch, wiki, PHOTO)
    found = finder.look("marei curie", reach=sources.OPEN)
    assert got == [(asked_for, sources.OPEN)] and (found.state, found.source, found.raw) == ("shown", "Wikimedia Commons", b"1")
    words = photos.words_for(photos.Wish("look", "marei curie"), found)
    assert reason in words and "Wikimedia Commons" in words and "Cub Red Panda almost falling" in words and "title" in words
    assert "guess" in words or wiki.state == "bare"
    pt = photos.words_for(photos.Wish("look", "marei curie"), found, True)
    assert "Wikimedia Commons" in pt and "t\u00edtulo" in pt
    record = found.record()
    assert record["titles"] == [PHOTO.name] and record["source"] == "Wikimedia Commons"
    for words in (photos.why_words(record), photos.again_words(record), photos.after_line(found)):
        assert "Wikimedia Commons" in words and "Wikipedia" not in words


def test_nothing_anywhere_says_where_it_looked(monkeypatch):
    after(monkeypatch, finder.Found("none", "Zorblat"))
    words = photos.words_for(photos.Wish("look", "Zorblat"), finder.look("Zorblat", reach=sources.OPEN))
    assert "no Wikipedia article that fits" in words and "Wikimedia Commons or Openverse" in words


def test_show_me_x_asks_the_others_only_for_what_has_an_article(monkeypatch):
    got = after(monkeypatch, finder.Found("none", "calm"), PHOTO)
    assert finder.look("calm", reach=sources.OPEN, known=True).state == "none" and got == []
    got = after(monkeypatch, finder.Found("bare", "x", "Red panda", "Species of mammal"), PHOTO)
    found = finder.look("x", reach=sources.OPEN, known=True)
    assert got and photos.takes(photos.Wish("look", "x", thing=True), found)


# -- in a turn -------------------------------------------------------------------------------------------------------------
def test_the_picture_of_another_place_is_shown_with_its_source(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(sources, "find", lambda subject, reach, avoid=(), **k: (sources.Photo(_png(), PHOTO.name, PHOTO.credit, PHOTO.source), ["Wikimedia Commons"]))
    reply = world.say("show me a picture of a red panda cub")
    spec = reply["visual"]["spec"]
    assert captions(reply) == [PHOTO.name] and spec["images"][0]["credit"] == PHOTO.credit and spec["source"] == "Wikimedia Commons"
    assert reply["visual"]["origin"] == "web pictures" and world.server.posts() == []


def test_the_setting_reaches_the_look(world, monkeypatch):  # noqa: F811
    seen = []
    monkeypatch.setattr(sources, "find", lambda subject, reach, avoid=(), **k: seen.append(reach) or (None, []))
    for value, reach in (("", sources.OPEN), ("nonsense", sources.OPEN), (sources.WIKIMEDIA, sources.WIKIMEDIA), (sources.ANY, sources.ANY)):
        world.s.config.set("visual.picture_sources", value)
        world.say("show me a picture of Zorblat Quinnfeather")
        assert seen[-1] == reach


def test_the_settings_offer_the_three(qapp):
    assert [key for key, _words in sources.CHOICES] == [sources.OPEN, sources.WIKIMEDIA, sources.ANY]
    assert W.USER_AGENT.startswith("Arnold/")


# -- another one -----------------------------------------------------------------------------------------------------------
def shown(subject="a red panda", titles=("Red panda 2019",), **more) -> list[dict]:
    chat = [{"role": "user", "content": "x", "status": "ok"}, {"role": "assistant", "content": "y", "status": "ok"}]
    chat[1]["picture"] = {"subject": subject, "state": "shown", "titles": list(titles), **more}
    return chat


@pytest.mark.parametrize("text", ["show me another picture", "another one", "Not that one, show me another picture please", "a different photo", "can you show me a different one?", "one more", "outra foto", "me mostra outra imagem, por favor",
                                  "n\u00e3o, outra", "nice! another picture of it", "quero ver mais uma"])
def test_another_one_is_the_same_thing_again(text):
    wish = photos.read(text, shown(source="Wikimedia Commons"))
    assert wish is not None and wish.another and wish.subject == "a red panda"
    assert photos.read(text, shown("kafka", ["Franz Kafka"])).subject == "Franz Kafka"          # Wikipedia's title is its name


@pytest.mark.parametrize("text", ["another question: what is an axolotl?", "tell me another story", "one more thing", "show me another way", "that was another picture entirely", "outra coisa"])
def test_another_matter_is_not(text):
    wish = photos.read(text, shown(source="Wikimedia Commons"))
    assert wish is None or not wish.another


def test_another_one_needs_one_before_it():
    assert photos.read("show me another one", []) is None


@pytest.mark.parametrize("text", ["that is not the right picture", "essa n\u00e3o \u00e9 a foto certa", "that isn't the right one"])
def test_a_wrong_one_is_understood(text):
    assert photos.read(text, shown(source="Wikimedia Commons")).wrong


def test_him_after_a_picture_of_another_place_is_not_its_title():
    assert photos.whom(shown("Ana Lima", ["Ana Lima at the fair 2011"], source="Openverse")) == "Ana Lima"


def test_each_another_is_a_new_one_and_wikipedia_is_left_out(world, monkeypatch):  # noqa: F811
    given = []

    def find(subject, reach, avoid=(), **k):
        given.append((subject, tuple(avoid)))
        name = next((n for n in ("Kafka in 1906", "Kafka in 1910") if n not in avoid), None)
        return (sources.Photo(_png(), name, "x, public domain", "Openverse"), ["Openverse"]) if name else (None, ["Wikimedia Commons", "Openverse"])
    monkeypatch.setattr(sources, "find", find)
    assert captions(world.say("show me a picture of Franz Kafka")) == ["Franz Kafka: writer from Prague"]
    looked = len(world.looked)
    second = world.say("show me another picture")
    assert captions(second) == ["Kafka in 1906"] and "another one, from Openverse" in second["content"] and second["picks"]["items"][-1]["say"] == "Show me another picture"
    assert captions(world.say("another one")) == ["Kafka in 1910"]
    last = world.say("one more")
    assert not captions(last) and "no other picture" in last["content"] and "Wikimedia Commons or Openverse" in last["content"]
    assert len(world.looked) == looked and given[-1] == ("Franz Kafka", ("Franz Kafka", "Kafka in 1906", "Kafka in 1910")) and world.server.posts() == []


# -- nearly what was asked for ------------------------------------------------------------------------------------------
def test_the_nearest_title_is_shown_as_a_guess_when_none_has_every_word():
    web = Web(**{"commons.wikimedia.org": commons("Winter road.jpg", "Red barn near Ely.jpg", "Barn owl in winter.jpg", "Red barn sign map.jpg")})
    photo, asked = web.find("a wooden red barn in winter")
    assert photo.name == "Red barn near Ely" and photo.lacks == ("wooden", "winter") and asked == ["Wikimedia Commons", "Openverse"]
    found = finder.Found("shown", "a wooden red barn in winter", raw=photo.raw, named=photo.name, source=photo.source, first="none", lacks=photo.lacks)
    wish = photos.read("show me a picture of a wooden red barn in winter")
    assert "guess" in photos.words_for(wish, found) and "\u201cwooden\u201d or \u201cwinter\u201d" in photos.words_for(wish, found)
    assert "\u201cwooden\u201d ou \u201cwinter\u201d" in photos.words_for(wish, found, True)


def test_of_two_that_come_near_the_one_that_says_more_of_it_is_taken():
    web = Web(**{"commons.wikimedia.org": commons("Beautiful red barn.jpg", "Old red barn in Ohio, 1998.jpg")})
    assert web.find("an old red barn in winter")[0].name.startswith("Old red barn")


def test_one_with_every_word_goes_before_a_nearer_place():
    web = Web(**{"commons.wikimedia.org": commons("Red barn near Ely.jpg"), "api.openverse.org/v1/images/?": openverse("Old red barn in the winter sun")})
    photo, _asked = web.find("an old red barn in winter")
    assert photo.name == "Old red barn in the winter sun" and photo.lacks == ()


@pytest.mark.parametrize("subject, title", [("Ada Maria Lovelace", "Ada Maria Ruiz"), ("old red barn", "Old red tractor"), ("red panda", "Giant panda"), ("the writer Ana Lima Reis", "Writer Ana Lima Costa"), ("old red barn in winter", "Winter in an old town")])
def test_another_name_or_another_thing_is_not_nearly_it(subject, title):
    assert Web(**{"commons.wikimedia.org": commons(title + ".jpg")}).find(subject)[0] is None


# -- a picture and some words -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, subject, rest", [
    ("can i see a picture of Ada Lovelace, with a summary of what she did?", "Ada Lovelace", "a summary of what she did"),
    ("show me a picture of Ada Lovelace with a short biography", "Ada Lovelace", "a short biography"),
    ("a photo of the Eiffel Tower and a brief explanation of how it was built", "the Eiffel Tower", "a brief explanation of how it was built"),
    ("me mostra uma foto da Ada Lovelace com um resumo da vida dela", "Ada Lovelace", "um resumo da vida dela"),
    ("show me a picture of a girl with a pearl earring", "a girl with a pearl earring", ""), ("show me a picture of a man with a description board", "a man with a description board", "")])
def test_a_summary_beside_it_is_no_part_of_the_name(text, subject, rest):
    wish = photos.read(text)
    assert (wish.subject, wish.rest) == (subject, rest)
