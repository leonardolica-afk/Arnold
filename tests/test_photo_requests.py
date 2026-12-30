"""0.97, photographs that were asked for: a pronoun was looked up as a word and brought three strangers, a complaint was taken as an
order, a search that found nothing was silent, and the reply said all along that the pictures were there.

Wikipedia is a stand-in here (``wiki``); its answers have the shape of the real ones of 2026-12-30."""
from __future__ import annotations

import json
import socket
import urllib.error
import urllib.parse
from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession
from arnold.core import tasks as T
from arnold.core import websearch as W
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.identity import Brain
from arnold.visual import finder, images, photos
from helpers import FakeRuntime, pump, wait_until
from test_bughunt_pictures import _png, public


def talk(*pairs) -> list[dict]:
    return [{"role": role, "content": text, "status": "ok"} for pair in pairs for role, text in zip(("user", "assistant"), pair)]


# -- what is asked for -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, subject", [
    ("show me a photo of Marie Curie please", "Marie Curie"),
    ("show me a photo of a writer called Franz Kafca? tell me if i got that wrong", "Franz Kafca"),
    ("hey, can you show me a photo of a woman named Ada Lovelace, if i spelled that right", "Ada Lovelace"),
    ("find me a picture of J. R. R. Tolkien. Thanks!", "J. R. R. Tolkien"),
    ("can i see a picture of St. Paul's Cathedral?", "St. Paul's Cathedral"),
    ("show me Ada Lovelace's photo", "Ada Lovelace"),
    ("a picture of a red panda", "a red panda"),
    ("show me a picture of the Golden Gate Bridge from wikipedia", "the Golden Gate Bridge"),
    ("me mostra uma foto de um cara chamado Santos Dumont, por favor", "Santos Dumont"),
    ("mostre uma foto do Cristo Redentor", "Cristo Redentor"),
    ("quero ver uma foto da Clarice Lispector", "Clarice Lispector"),
    ("como \u00e9 um pangolim?", "um pangolim"), ("do you have a photo of Alan Turing?", "Alan Turing"), ("is there any picture of the Taj Mahal?", "the Taj Mahal"),
    ("I'd love to see a photo of Mount Fuji", "Mount Fuji"), ("tem alguma foto do Ayrton Senna?", "Ayrton Senna"),
    ("can we have a look at a picture of Machu Picchu?", "Machu Picchu"), ("could you bring up a photo of Rosa Parks", "Rosa Parks"), ("show me an axolotl picture", "axolotl"),
    ("whats a platypus look like", "a platypus"), ("mind showing me a picture of Katherine Johnson?", "Katherine Johnson"), ("me d\u00e1 uma foto da Tarsila do Amaral", "Tarsila do Amaral"), ("quero uma imagem do P\u00e3o de A\u00e7\u00facar", "P\u00e3o de A\u00e7\u00facar"),
])
def test_the_subject_is_the_name_and_nothing_around_it(text, subject):
    wish = photos.read(text)
    assert wish is not None and (wish.kind, wish.subject) == ("look", subject)


@pytest.mark.parametrize("text", [
    "there is no photo of his here", "there is no picture of his grave in the book", "don't show me a picture of a spider",
    "I gave her a photo of the lake yesterday", "explain how images are compressed", "what does a typical day look like for a nurse?",
    "what does the distribution of adult heights look like?", "show me a picture of how a jet engine works",
    "the picture of the economy is grim", "a foto do lago ficou linda", "I love the picture of the lake you described", "I like the photo of the bridge", "how do I take a good picture of the moon?", "where did I put the photo of the car?",
    "delete the picture of the bridge from my notes", "what will the economy look like in ten years?",
    "you showed me a photo of a castle and a photo of a frog", "n\u00e3o quero uma foto de aranha", "como \u00e9 o clima no Brasil?",
])
def test_what_is_no_order_looks_nothing_up(text):
    assert photos.read(text) is None and images.wants_picture(text) is None


@pytest.mark.parametrize("text, before, subject", [
    ("okay, show me a picture of him", [("who was Franz Kafka?", "He was a writer from Prague.")], "Franz Kafka"),
    ("show me her photo", [("tell me about Frida Kahlo", "Frida Kahlo was a painter.")], "Frida Kahlo"),
    ("show me a picture of him", [("who wrote The Metamorphosis?", "Franz Kafka wrote it in 1912.")], "Franz Kafka"),
    ("show me a picture of him", [("who was the president of Brazil in 1960?", "Juscelino Kubitschek was.")], "Juscelino Kubitschek"),
    ("show me a photo of that guy", [("who was franz kafca?", "Franz Kafka was a writer.")], "Franz Kafka"),
    ("me mostra uma foto dela", [("quem foi Clarice Lispector?", "Foi uma escritora brasileira.")], "Clarice Lispector"),
    ("do you have a photo of him?", [("who was Alan Turing?", "A mathematician.")], "Alan Turing"),
    ("show me what he looked like", [("who was Alan Turing?", "A mathematician.")], "Alan Turing"),
    ("e uma foto dela?", [("quem foi Carmen Miranda?", "Foi uma cantora.")], "Carmen Miranda"),
    ("tem foto dele?", [("quem foi Ayrton Senna?", "Foi um piloto.")], "Ayrton Senna"),
    ("what did she look like?", [("who was Ada Lovelace?", "A mathematician.")], "Ada Lovelace"),
    ("show me a picture of it", [("what is the Golden Gate Bridge?", "A bridge.")], "the Golden Gate Bridge"),
    ("show me a picture of him", [("who was Franz Kafka?", "A writer."), ("thanks", "You're welcome.")], "Franz Kafka"),
])
def test_a_pronoun_is_whom_the_conversation_spoke_of(text, before, subject):
    wish = photos.read(text, talk(*before))
    assert (wish.kind, wish.subject, wish.pointed) == ("look", subject, True)


@pytest.mark.parametrize("text", ["show me a picture of him", "show me his photo", "me mostra uma foto dela"])
def test_a_pronoun_nobody_can_place_is_asked_about_and_never_looked_up(text):
    assert photos.read(text).kind == "whom"
    assert photos.read(text, talk(("hello", "Hi there."))).kind == "whom"


@pytest.mark.parametrize("text", ["there is no photo of his here", "I don't see any picture", "where is the photo?", "no picture showed up", "the picture didn't appear",
                                  "n\u00e3o vejo foto nenhuma", "cad\u00ea a foto?"])
def test_a_missing_picture_is_looked_for_again(text):
    wish = photos.read(text, talk(("show me a photo of a writer called Franz Kafka? is that right", "The pictures are beside this.")))
    assert (wish.kind, wish.subject, wish.again) == ("look", "Franz Kafka", True)


def shown(subject: str, *titles: str) -> dict:
    return {"role": "assistant", "content": "Here it is.", "status": "ok", "picture": {"subject": subject, "state": "shown", "titles": list(titles)}}


def test_a_wrong_picture_a_correction_and_the_question_why():
    said = [{"role": "user", "content": "show me a picture of mercury", "status": "ok"}, shown("mercury", "Mercury (planet)")]
    wrong = photos.read("that's the wrong picture", said)
    assert (wrong.kind, wrong.subject, wrong.wrong) == ("look", "mercury", True)
    assert photos.read("no, I meant Freddie Mercury", said).subject == "Freddie Mercury"
    for text in ("why did you show me that picture?", "you showed me a photo of a castle and a photo of a frog. Can you explain that?"):
        assert photos.read(text, said).kind == "why"
    assert photos.read("why is the sky blue?", said) is None
    words = photos.why_words(said[-1]["picture"])
    assert "\u201cmercury\u201d" in words and "\u201cMercury (planet)\u201d" in words


@pytest.mark.parametrize("text", [
    "explain how photos are compressed", "why did Franz Kafka die so young?", "explain more about Franz Kafka", "I said hello", "I mean it", "I got a photo of the lake",
    "tem uma foto do lago no livro", "I wanted to know his age", "what did he write?", "he is not the one who wrote it", "why did you put it like that?",
    "is a photo no longer a photo when it is edited?", "how come the sky is blue?", "thanks, great picture", "can you explain what it means?",
])
def test_talk_after_a_picture_is_talk(text):
    """Two turns after a picture nothing of this is about the picture."""
    said = [*talk(("hi", "Hello.")), {"role": "user", "content": "show me a picture of Franz Kafka", "status": "ok"}, shown("Franz Kafka", "Franz Kafka"),
            *talk(("when did he live?", "From 1883 to 1924."))]
    assert photos.read(text, said) is None


def after_a_look(*titles, state="shown", near=()) -> list[dict]:
    reply = shown("Agatha Christie", *(titles or ("Agatha Christie",)))
    reply["picture"].update(state=state, near=list(near))
    return [{"role": "user", "content": "show me a photo of Agatha Christie", "status": "ok"}, reply]


@pytest.mark.parametrize("text, subject, guess", [
    ("now Felini", "Felini", False), ("Yes, Fellini", "Fellini", False), ("and Akira Kurosawa?", "Akira Kurosawa", False), ("what about Frida Kahlo?", "Frida Kahlo", False),
    ("no, Virginia Woolf", "Virginia Woolf", False), ("ok, now Leonardo da Vinci please", "Leonardo da Vinci", False), ("agora Machado de Assis", "Machado de Assis", False),
    ("e a Clarice Lispector?", "Clarice Lispector", False), ("now fellini", "fellini", True), ("how about akira kurosawa", "akira kurosawa", True), ("Akira Kurosawa", "Akira Kurosawa", True),
])
def test_a_name_after_a_picture_asks_for_the_next_one(text, subject, guess):
    """"Now X" has no word for picture in it: right after a look it goes on with looking."""
    wish = photos.read(text, after_a_look())
    assert wish is not None and (wish.kind, wish.subject, wish.guess) == ("look", subject, guess)
    assert photos.read(text) is None and photos.read(text, [*after_a_look(), *talk(("how are you?", "Fine."))]) is None      # only right after one


@pytest.mark.parametrize("text", ["thanks", "Thanks!", "Perfect", "nice", "now what?", "and then?", "now explain why", "ok, now tell me a joke", "and you?", "yes", "no", "ok", "what about it?", "why?",
                                  "now open the browser", "and when did she die?", "What about the weather today?", "legal, obrigado", "e agora?", "Great, thank you Arnold", "now let's talk about music"])
def test_other_words_after_a_picture_are_no_name(text):
    wish = photos.read(text, after_a_look())
    assert wish is None or wish.guess


def test_yes_takes_the_name_that_was_offered():
    said = after_a_look(state="none", near=("Agatha Christie", "Agatha Harkness"))
    assert [photos.read(t, said).subject for t in ("yes", "Yes please", "sim", "that one")] == ["Agatha Christie"] * 4
    assert photos.read("Harkness", said).subject == "Harkness"


@pytest.mark.parametrize("text, subject", [
    ("you didnt showed me a photo of Fellini like i asked", "Fellini"), ("you didn't show me the picture of Fellini", "Fellini"), ("you never gave me a photo of Fellini as I asked you to", "Fellini"),
    ("voc\u00ea n\u00e3o mostrou a foto do Fellini", "Fellini"), ("i see no photo of Fellini", "Fellini"),
])
def test_a_complaint_that_names_somebody_is_about_them_and_not_about_the_last_one(text, subject):
    wish = photos.read(text, after_a_look())
    assert (wish.kind, wish.subject, wish.again) == ("look", subject, False)
    same = photos.read(text.replace("Fellini", "Agatha Christie"), after_a_look())
    assert (same.subject, same.again) == ("Agatha Christie", True)


def test_the_record_of_a_picture_from_before_is_read_off_the_picture():
    old = {"role": "assistant", "content": "x", "status": "ok", "visual": {"spec": {"kind": "image", "title": "His", "source": "Wikimedia Commons (via Wikipedia)", "images": [
        {"caption": "Some King: king of somewhere"}, {"caption": "Some-tag"}]}}}
    assert photos.record_of(old) == {"subject": "His", "state": "shown", "titles": ["Some King", "Some-tag"]}


def test_what_else_a_message_asks_is_kept_for_the_model():
    assert photos.read("show me a picture of Franz Kafka").rest == ""
    assert photos.read("Hi! Show me a picture of Franz Kafka, please. Thanks!").rest == ""
    assert photos.read("Show me a photo of Franz Kafca. Let me know if I spelled it wrong").rest == photos.read("show me a photo of Franz Kafka? is that right").rest == ""
    assert "how old" in photos.read("show me a picture of Franz Kafka and tell me how old he became").rest
    assert "his books" in photos.read("Show me a photo of Franz Kafka. What are his books about?").rest
    assert photos.read("show me a photo of the man who wrote The Trial").kind == "person"
    assert photos.read("and a photo of his wife?").kind == photos.read("mostre uma foto da esposa dele").kind == "person"      # the answer has to name them first
    assert photos.read("give me a nice picture") is None


@pytest.mark.parametrize("reply, claims", [
    ("The pictures are right there beside this.", True), ("Here is a photo of her.", True), ("A imagem est\u00e1 ao lado.", True), ("I am showing the photo now.", True), ("The lead picture of the article is his.", True),
    ("No picture is shown here.", False), ("There isn't a photo here.", False), ("Photography began here in 1826.", False), ("She took many photos.", False),
])
def test_a_reply_that_speaks_of_a_photo_is_recognised(reply, claims):
    assert photos.claims_photo(reply) is claims


# -- finding it ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("subject, title, fit", [
    ("curie", "Marie Curie", True), ("marie curri", "Marie Curie", False), ("a red panda in a tree", "Red panda", True), ("Mercury", "Mercury (planet)", True),
    ("Santos Dumont", "Alberto Santos-Dumont", True), ("machado de asis", "Machado de Assis", True), ("sao paulo", "S\u00e3o Paulo", True),
    ("his", "His-tag", False), ("his wife", "Wife", False), ("Grizelda Thornquist", "Thornquist", False), ("the Colosseum in Rome", "Colosseum", True), ("carbon atom", "Carbon", False),
    ("his", "Some King", False), ("Franz Kafka", "The Metamorphosis", False), ("Nikola Tesla", "Mark Twain", False),
    ("Zorblat Quinnfeather", "Zorba the Greek", False), ("my neighbour's cat Bolinha", "Cat", False), ("Marie Curie", "Pierre Curie", False), ("Marie Curie", "Maurice Curie", False), ("nikita krushev", "Nikita Khrushchev", True),
    ("nikita krushev", "Nikita Knyshev", False), ("vincent van gog", "Vincent van Gogh", True), ("albert einstien", "Albert Einstein", True),
])
def test_an_article_counts_only_when_its_title_says_what_was_asked_for(subject, title, fit):
    assert (finder.fits(subject, title) is not None) is fit


def page(title: str, index: int = 1, picture: bool = True, **more) -> dict:
    out = {"title": title, "index": index, "description": f"about {title}", **more}
    if picture:
        out["thumbnail"] = {"source": f"https://upload.wikimedia.org/{urllib.parse.quote(title)}.jpg"}
    return out


def wiki(titles=(), near=(), search=(), redirects=(), refuse: int = 0):
    """A stand-in Wikipedia: what it has under the names, the near titles, and the full-text search."""
    asked, left = [], [refuse]

    def open_url(request, timeout):
        url = request.full_url
        asked.append(url)
        if "api.php" not in url:
            return 200, "image/png", _png()
        if left[0]:
            left[0] -= 1
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
        q = urllib.parse.parse_qs(url.split("?", 1)[1])
        got = near if q.get("generator") == ["prefixsearch"] else search if q.get("generator") == ["search"] else titles
        body = {"query": {"pages": list(got) or [{"title": "Nothing", "missing": True}], "redirects": [] if "generator" in q else list(redirects)}}
        return 200, "application/json", json.dumps(body).encode()
    return open_url, asked


def look(subject, avoid=(), **world):
    open_url, asked = wiki(**world)
    return finder.find(subject, avoid=avoid, open_url=open_url, resolve=public, pause=0), asked


def test_the_article_of_that_name_gives_one_picture_with_two_requests():
    found, asked = look("the Eiffel Tower", titles=[page("Eiffel Tower")])
    assert (found.state, found.title, found.about, found.step) == ("shown", "Eiffel Tower", "about Eiffel Tower", "title") and len(asked) == 2


def test_a_place_with_its_country_is_the_place():
    found, asked = look("Petra in Jordan", titles=[page("Petra")])
    assert (found.state, found.title, found.respelled) == ("shown", "Petra", False) and len(asked) == 2


def test_another_spelling_wikipedia_knows_leads_to_the_article():
    found, _ = look("Cristo Redentor", titles=[page("Christ the Redeemer (statue)")], redirects=[{"from": "Cristo Redentor", "to": "Christ the Redeemer (statue)"}])
    assert found.title == "Christ the Redeemer (statue)" and found.state == "shown"


@pytest.mark.parametrize("word", ["his", "him", "it", "that guy", "dele", "ela", "", "the"])
def test_a_word_that_only_points_is_never_looked_up_whoever_asks(word):
    found, asked = look(word, titles=[page("His")], search=[page("Some King"), page("His-tag", 2)])
    assert found.state == "none" and asked == []


def test_a_name_wikipedia_corrected_is_told_and_a_plural_is_not():
    found, _ = look("Franz Kafca", titles=[page("Franz Kafka")], redirects=[{"from": "Franz Kafca", "to": "Franz Kafka"}])
    assert found.respelled and photos.words_for(photos.Wish("look", "Franz Kafca"), found).startswith("I read \u201cFranz Kafca\u201d as Franz Kafka. Here is")
    assert not look("capybaras", titles=[page("Capybara")], redirects=[{"from": "Capybaras", "to": "Capybara"}])[0].respelled
    assert not look("Cristo Redentor", titles=[page("Christ the Redeemer")], redirects=[{"from": "Cristo Redentor", "to": "Christ the Redeemer"}])[0].respelled


def test_neighbours_and_strangers_are_never_shown():
    found, asked = look("Franz Kafca", near=[page("Franz Kafka bibliography", 1), page("Franz Kafka", 2)])
    assert (found.title, found.respelled) == ("Franz Kafka", True)
    found, asked = look("Nikola Teslo Quux", search=[page("Mark Twain"), page("Studebaker", 2)])
    assert found.state == "none" and found.near == [] and not any("upload" in u for u in asked)


def test_nothing_that_fits_gives_the_nearest_names_and_no_picture():
    found, asked = look("Ada Lovelorne Smith", near=[page("Ada Lovelace")])
    assert found.state == "none" and found.near == ["Ada Lovelace"] and not any("upload" in u for u in asked)


def test_a_name_that_several_bear_shows_the_first_and_names_the_others():
    found, _ = look("mercury", titles=[page("Mercury", picture=False, pageprops={"disambiguation": ""})],
                    search=[page("Mercury (planet)"), page("Mercury (element)", 2), page("Venus", 3)])
    assert found.title == "Mercury (planet)" and found.near == ["Mercury (element)"]


def test_a_misspelled_surname_is_the_person_and_not_a_film_of_that_name():
    """Seen live: for "Hitchcok" the nearest title was a film without a free picture."""
    def answer(q):
        return [page("Hitchcock (film)", picture=False)] if "prefixsearch" in q else [page("Hitchcock (film)", picture=False), page("Alfred Hitchcock", 2)]
    asked = []

    def open_url(request, timeout):
        url = request.full_url
        asked.append(url)
        if "api.php" not in url:
            return 200, "image/png", _png()
        got = answer(url) if "generator" in url else [{"title": "Hitchcok", "missing": True}]
        return 200, "application/json", json.dumps({"query": {"pages": got}}).encode()
    found = finder.find("Hitchcok", open_url=open_url, resolve=public, pause=0)
    assert (found.state, found.title, found.respelled) == ("shown", "Alfred Hitchcock", True) and "gsrsearch=Hitchcock" in asked[2]


def test_a_picture_that_was_wrong_is_not_shown_again():
    found, _ = look("mercury", avoid=("Mercury (planet)",), titles=[page("Mercury", picture=False, pageprops={"disambiguation": ""})],
                    search=[page("Mercury (planet)"), page("Mercury (element)", 2)])
    assert found.title == "Mercury (element)"


def test_an_article_without_a_free_picture_says_so():
    found, _ = look("Some Film", titles=[page("Some Film", picture=False)], search=[page("Some Film Festival")])
    assert (found.state, found.title) == ("bare", "Some Film")


def test_a_wikipedia_that_asks_for_patience_is_asked_once_more_and_then_it_is_said():
    assert look("Eiffel Tower", titles=[page("Eiffel Tower")], refuse=1)[0].state == "shown"
    found, _ = look("Eiffel Tower", titles=[page("Eiffel Tower")], refuse=9)
    assert found.state == "error" and "busy" in found.error


def test_no_connection_is_an_error_and_not_nothing_found():
    def down(request, timeout):
        raise OSError("no route")
    found = finder.find("Eiffel Tower", open_url=down, resolve=public, pause=0)
    assert found.state == "error" and "could not be reached" in found.error


def test_pictures_come_only_from_wikimedias_own_hosts():
    bad = dict(page("Eiffel Tower"), thumbnail={"source": "https://evil.example/a.jpg"})
    found, asked = look("Eiffel Tower", titles=[bad])
    assert found.state == "bare" and not any("evil" in u for u in asked)


def test_a_portuguese_request_asks_the_portuguese_wikipedia_first(monkeypatch):
    asked = []

    def find(subject, lang="en", avoid=()):
        asked.append(lang)
        return finder.Found("shown" if (subject, lang) in {("Cristo Redentor", "pt"), ("Ada Lovelace", "en")} else "none", subject, near=[lang])
    monkeypatch.setattr(finder, "find", find)
    assert finder.look("Cristo Redentor", ("pt", "en")).state == "shown" and asked == ["pt"]
    assert finder.look("Ada Lovelace", ("pt", "en")).state == "shown" and asked == ["pt", "pt", "en"]
    assert finder.look("Nobody", ("pt", "en")).near == ["pt"]


# -- the turn ------------------------------------------------------------------------------------------------------
KNOWN = {"kahlo": ("Frida Kahlo", "Mexican painter (1907\u20131954)"), "calm": ("Calm", "state of mind"), "franz kafka": ("Franz Kafka", "writer from Prague"), "frida kahlo": ("Frida Kahlo", "Mexican painter"), "mercury": ("Mercury (planet)", "a planet")}


@pytest.fixture
def world(qapp, fake_openai, keyring_backend, monkeypatch):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("reasoning.stream", False)
    cfg.set("visual.mode", "auto")
    cfg.set("search.mode", "auto")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(), conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True), web_search=True)
    chat = ChatSession(services)
    chat.search_fn = lambda *a, **k: W.Search("x", provider="the web")
    looked = []

    def find(subject, lang="en", avoid=(), **kw):
        looked.append((subject, tuple(avoid)))
        if subject == "offline":
            return finder.Found("error", subject, error="Wikipedia could not be reached (no route).")
        title, about = KNOWN.get(subject.lower(), ("", ""))
        if not title or title in avoid:
            return finder.Found("none", subject, near=["Franz Kafka"] if "kaf" in subject.lower() else [])
        return finder.Found("shown", subject, title, about, _png(), step="title")
    monkeypatch.setattr(finder, "find", find)

    def say(text: str) -> dict:
        assert chat.send(text)
        assert wait_until(qapp, lambda: not chat.busy, 15)
        pump(qapp, 0.15)
        return next(m for m in reversed(chat.conversation.messages) if m["role"] == "assistant")
    return SimpleNamespace(s=services, chat=chat, server=fake_openai, looked=looked, say=say)


def captions(message: dict) -> list[str]:
    spec = (message.get("visual") or {}).get("spec") or {}
    return [i["caption"] for i in spec.get("images", [])]


def test_the_conversation_that_went_wrong_goes_right(world):
    """Name with words around it, a pronoun, a complaint, the question why: one right picture each time, and no model is asked."""
    first = world.say("show me a photo of a writer called Franz Kafka? tell me if i got that wrong")
    assert captions(first) == ["Franz Kafka: writer from Prague"] and "Here is Franz Kafka: writer from Prague" in first["content"]
    second = world.say("okay, show me a picture of him")
    assert captions(second) == captions(first)
    third = world.say("there is no photo of his here")                      # it is there: put on the stage again, nothing new is looked for
    assert captions(third) == captions(first) and "on the stage again" in third["content"]
    why = world.say("you showed me a photo of a writer. Can you explain that?")
    assert "\u201cFranz Kafka\u201d" in why["content"] and not captions(why)
    assert [s for s, _ in world.looked] == ["Franz Kafka", "Franz Kafka"] and world.server.posts() == []


def test_nothing_found_is_said_and_nothing_is_shown(world):
    reply = world.say("show me a picture of Zorblat Quinnfeather")
    assert not captions(reply) and "found no Wikipedia article that fits" in reply["content"] and world.server.posts() == []
    assert not photos.claims_photo(reply["content"])
    reply = world.say("I see no picture")                            # looked for once more, and said again
    assert world.looked[-1][0] == "Zorblat Quinnfeather" and "found no Wikipedia article" in reply["content"]
    assert "Did you mean Franz Kafka?" in world.say("show me a picture of Franzl Kafner")["content"]


def test_one_picture_after_the_other(world):
    """A look, "now X", "yes, X" and a complaint that names X: each brings X, and no model is asked."""
    world.say("show me a picture of Franz Kafka")
    for text in ("now Kahlo", "Yes, Kahlo", "you didnt showed me a photo of Kahlo like i asked"):
        reply = world.say(text)
        assert captions(reply) == ["Frida Kahlo: Mexican painter (1907\u20131954)"], text
    world.say("show me a picture of Franz Kafka")
    assert captions(world.say("you didn't show me a photo of Frida Kahlo"))[0].startswith("Frida Kahlo")
    assert world.server.posts() == []


def test_a_word_that_may_be_a_name_is_talk_when_it_is_none(world):
    world.say("show me a picture of Franz Kafka")
    world.server.script = ["All right, quietly then."]
    reply = world.say("now calm")
    assert reply["content"] == "All right, quietly then." and not captions(reply) and "picture" not in reply
    assert captions(world.say("show me a picture of Franz Kafka")) and captions(world.say("now kahlo"))


def test_a_claim_is_corrected_although_an_older_picture_is_on_the_stage(world):
    first = world.say("show me a picture of Franz Kafka")
    world.chat.on_stage = lambda: first["visual"]["spec"]
    world.server.script = ["It is Akira Kurosawa. The lead picture of the article is his."]
    assert world.say("who made Seven Samurai?")["content"].endswith("(No picture is shown with this reply.)")
    world.server.script = ["The picture beside this is of Franz Kafka."]
    assert world.say("who is that?")["content"].endswith("Kafka.")


def test_a_failed_look_says_why(world):
    reply = world.say("show me a picture of offline")
    assert "could not be reached" in reply["content"] and "Nothing is shown" in reply["content"] and reply["status"] == "ok"
    assert "could not be reached" in world.say("why is there no picture?")["content"]


def test_whom_is_asked_when_nobody_was_named(world):
    reply = world.say("show me a picture of him")
    assert world.looked == [] and world.server.posts() == [] and "Of whom" in reply["content"]


@pytest.mark.parametrize("text", ["show me a picture of my mother", "show me a photo of you", "me mostra uma foto da minha casa", "show me a picture of me"])
def test_nobody_private_is_looked_up_on_wikipedia(world, text):
    """There are films called "My Mother" and series called "You"."""
    reply = world.say(text)
    assert world.looked == [] and world.server.posts() == [] and not captions(reply) and ("your notes" in reply["content"] or "suas notas" in reply["content"])


@pytest.mark.parametrize("text", ["find the picture of the lighthouse in my notes", "mostre a foto do farol nas minhas notas"])
def test_a_picture_of_the_notes_is_never_taken_from_the_web(world, text):
    reply = world.say(text)
    assert world.looked == [] and world.server.posts() == [] and not captions(reply)
    assert "None of your notes has a picture of \u201cthe lighthouse\u201d" in reply["content"] or "Nenhuma nota sua tem uma imagem de \u201cfarol\u201d" in reply["content"]


def test_a_wrong_picture_brings_another_one_or_the_truth(world):
    world.say("show me a picture of mercury")
    reply = world.say("that's the wrong picture")
    assert world.looked[-1] == ("mercury", ("Mercury (planet)",)) and not captions(reply)


def test_portuguese_gets_portuguese(world):
    reply = world.say("me mostra uma foto da Frida Kahlo, por favor")
    assert reply["content"].startswith("Aqui est\u00e1 Frida Kahlo") and captions(reply)


def test_a_question_beside_the_request_is_answered_by_the_model_after_the_look(world):
    world.server.script = ["He lived to be 40."]
    reply = world.say("show me a picture of Franz Kafka and tell me how old he became")
    told = json.dumps(world.server.posts()[-1])
    assert captions(reply) and "is showing one photo" in told and reply["content"] == "He lived to be 40."
    world.server.script = ["I found none. It is a made-up name."]
    world.say("show me a picture of Zorblat Quinnfeather and tell me what he wrote")
    told = json.dumps(world.server.posts()[-1]["body"]["messages"][-1] if "body" in world.server.posts()[-1] else world.server.posts()[-1])
    assert "no picture is shown" in told and "is showing one photo" not in told


def test_a_reply_that_claims_a_photo_is_corrected_under_it(world):
    world.server.script = ["Yes. The pictures are right there beside this."]
    reply = world.say("did you finish?")
    assert reply["content"].endswith("(No picture is shown with this reply.)")


def test_a_picture_needs_no_model(world):
    world.s.config.set("reasoning.mode", "disabled")
    assert captions(world.say("show me a picture of Frida Kahlo"))


def test_the_web_switched_off_is_asked_about_and_nothing_is_looked_up(world):
    world.s.web_search = False
    assert world.say("show me a picture of Frida Kahlo")["kind"] == "web_prompt" and world.looked == []


def test_stop_ends_the_look_and_a_late_picture_is_dropped(qapp, world, monkeypatch):
    import threading

    gate = threading.Event()

    def slow(subject, lang="en", avoid=(), **kw):
        gate.wait(5)
        return finder.Found("shown", subject, "Franz Kafka", "writer", _png(), step="title")
    monkeypatch.setattr(finder, "find", slow)
    world.chat.send("show me a picture of Franz Kafka")
    assert world.chat.busy and world.chat.doing()[0] == "searching"
    world.chat.stop()
    gate.set()
    pump(qapp, 0.3)
    last = world.chat.conversation.messages[-1]
    assert not world.chat.busy and last["status"] == "stopped" and not captions(last)


def test_the_person_a_reply_names_is_shown_or_the_reply_says_there_is_none(world):
    world.server.script = ["Franz Kafka wrote The Trial."]
    reply = world.say("show me who was the author of The Trial")
    assert captions(reply) and reply["content"].endswith("(The picture beside this: Franz Kafka, from Wikipedia.)")
    assert "Do not say that a picture is shown" in json.dumps(world.server.posts()[-1])
    world.server.script = ["Zorblat Quinnfeather wrote it."]
    reply = world.say("show me who was the author of The Unwritten Book")
    assert not captions(reply) and "I found no picture of Zorblat Quinnfeather" in reply["content"]
