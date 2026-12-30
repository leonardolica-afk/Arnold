"""Calling a visual or a photograph has to work the same way every time: whatever words ask for it, whatever the network does, and whatever
lies on the disk. The rule behind every test here: a reply says that a picture is there exactly when one is there."""
import http.server
import itertools
import threading
import time
import urllib.error
import urllib.request

import pytest

from arnold import chat as chat_module
from arnold.core import websearch as W
from arnold.visual import catalog, finder, fit, images, photos, planner
from helpers import pump
from test_bughunt_pictures import _png, public
from test_photo_requests import captions, page, wiki, world  # noqa: F401 - the fixture

# -- the same wish in other words -----------------------------------------------------------------------------------
SUBJECTS = ["Marie Curie", "the Eiffel Tower", "a pangolin", "Akira Kurosawa", "the Golden Gate Bridge", "Machu Picchu"]
ENGLISH = [
    "show me a photo of {}", "show me a picture of {}", "can you show me a picture of {}?", "could you please show me a photo of {}", "i want to see a photo of {}",
    "i'd like to see a picture of {}", "let me see a photo of {}", "do you have a photo of {}?", "find me a photo of {}", "photo of {}", "picture of {} please",
    "a photo of {}, please", "what does {} look like?", "show me what {} looks like", "hey arnold, show me a photo of {}", "show a pic of {}", "pull up a picture of {}",
    "get me an image of {}", "give me a photo of {}", "i need a photo of {}", "can i see a photo of {}", "search for a photo of {}", "show me a photograph of {}!",
    "ok now show me a picture of {}", "display a photo of {}", "look up a picture of {}", "show me an image of {} from the web", "would you show me some photos of {}?",
    "please bring me a photo of {}", "i asked for a photo of {}", "i asked you for a picture of {}"]
MISTYPED = ["shwo me a photo of {}", "hsow me a picture of {}", "show me a phto of {}", "show me a poto of {}", "show me a pohto of {}", "show me a pitcure of {}", "show me a pictrue of {}",
            "show me a picure of {}", "show me an iamge of {}", "shwo me a pciture of {}", "show me a foto of {}"]
PORTUGUESE = [
    "me mostre uma foto de {}", "mostra uma foto de {}", "quero ver uma foto de {}", "tem uma foto de {}?", "uma foto de {}, por favor", "pode me mostrar uma imagem de {}?",
    "procure uma foto de {}", "ache uma imagem de {}", "eu queria ver uma foto de {}", "gostaria de ver uma foto de {}", "foto de {}", "me d\u00ea uma foto de {}", "busca uma foto de {}",
    "mostrar foto de {}", "mostre-me uma foto de {}", "manda uma foto de {}", "mande-me uma foto de {}", "eu pedi uma foto de {}"]


@pytest.mark.parametrize("form", ENGLISH + MISTYPED + PORTUGUESE)
def test_every_way_of_asking_names_the_same_subject(form):
    for subject in SUBJECTS:
        wish = photos.read(form.format(subject))
        assert wish is not None and wish.kind == "look", subject
        assert finder.fits(wish.subject, subject) == 0, (subject, wish.subject)


@pytest.mark.parametrize("text", [
    "the picture of the lake is lovely", "she asked for a photo of him yesterday", "how do photos of stars get made?", "my poto is broken", "who's in the show?", "shows of the week",
    "I took a photo of Marie yesterday", "the phto module fails to import", "write a story about a photo", "do not show me a photo of Marie Curie", "whos the photographer?"])
def test_words_about_pictures_are_no_order(text):
    assert photos.read(text) is None


def test_a_name_that_looks_like_a_slip_stays_a_name():
    assert photos.read("show me a photo of Poto").subject == "Poto" and photos.read("show me a picture of Shwo Li").subject == "Shwo Li"


LEAD = ["show me {}", "draw {}", "can you draw {}?", "could you make {}, please?", "i want {}", "i'd like {}", "i need {}", "make {}", "create {}", "give me {}", "please plot {}", "generate {}",
        "show {}", "i want to see {}", "hey arnold, draw {}", "let me see {}", "can i have {}?", "would you create {} for me?", "build {}", "make me {}", "please make {}"]
VISUALS = {"timeline": "a timeline of the Moon landings", "bar": "a bar chart of the population of Brazil, India and Japan", "line": "a line chart of world population since 1950",
           "flowchart": "a flowchart of how a bill becomes law", "mind_map": "a mind map of renewable energy", "donut": "a donut chart of the gases in air",
           "sankey": "a sankey diagram of the energy a house uses", "histogram": "a histogram of human heights", "treemap": "a treemap of the world's forests"}


@pytest.mark.parametrize("lead", LEAD)
@pytest.mark.parametrize("kind", VISUALS)
def test_every_way_of_asking_for_a_visual_gets_that_visual(kind, lead):
    plan = planner.plan(lead.format(VISUALS[kind]), "auto")
    assert plan.action in ("pass", "show") and plan.explicit, (plan.action, plan.explicit)
    shown = [k for k, _ in plan.panels or []] or [planner.type_of(plan.spec)]
    assert kind in shown, shown


@pytest.mark.parametrize("text", [
    "how do i make a timeline in Excel?", "i need to finish my project", "do not make a timeline of it, just tell me", "i want a holiday", "what is a treemap good for?",
    "I made a timeline of the war at school", "give me a reason to stay"])
def test_words_near_a_visual_do_not_force_one(text):
    assert not planner.plan(text, "auto").explicit


def test_no_name_of_a_visual_breaks_the_planner():
    """"Please plot a timeline of ..." once ended in an error and no reply: every verb with every kind of visual."""
    names = sorted({entry["names"][0] if entry.get("names") else kind.replace("_", " ") for kind, entry in catalog.CATALOG.items()})
    for verb, name, mode in itertools.product(("plot", "graph", "chart", "map out", "simulate", "animate", "draw in 3D", "make"), names, ("auto", "request")):
        planner.decide(f"{verb} a {name} of the Moon landings", mode)          # (``plan`` around it would hide an error)


def test_a_verb_that_draws_adds_no_second_visual():
    """"Plot a timeline" is a timeline, not a timeline and a chart; two that are named are two."""
    def kinds(text):
        return [k for k, _ in planner.plan(text, "auto").panels or []]
    assert kinds("plot a timeline of the Moon landings") == ["timeline"] and kinds("please plot a flowchart of how a bill becomes law") == ["flowchart"]
    assert kinds("draw a timeline and a map of the Roman Empire") == ["timeline", "map"]
    assert len(kinds("draw a flowchart and a 3D model of a heart")) == 2


@pytest.mark.parametrize("text", ["i want a pizza", "give me a pie recipe", "i need a table for my kitchen", "make a histogram in matplotlib", "create a flowchart with python code",
                                  "i need to finish the timeline", "tell me how to build a treemap", "let me see, a timeline is a list of dates"])
def test_a_visual_is_not_forced_by_a_word_of_the_day(text):
    assert not fit.asked_by_name(text)


# -- the look ------------------------------------------------------------------------------------------------------
def _stumbling(error, times: int, where: str, **world):
    """A Wikipedia that fails ``times`` times before it answers. ``where``: "api.php" or ".jpg"."""
    real, asked = wiki(**world)
    left = [times]

    def open_url(request, timeout):
        if where in request.full_url and left[0]:
            left[0] -= 1
            raise error
        return real(request, timeout)
    return open_url


FAULTS = [TimeoutError("timed out"), urllib.error.URLError(ConnectionResetError(10054, "reset")), urllib.error.HTTPError("https://x", 502, "Bad Gateway", {}, None)]


@pytest.mark.parametrize("where", ["api.php", ".jpg"])
@pytest.mark.parametrize("error", FAULTS, ids=["timeout", "reset", "502"])
def test_one_stumble_of_the_network_does_not_lose_the_picture(error, where):
    kw = {"resolve": public, "pause": 0}
    assert finder.find("Eiffel Tower", open_url=_stumbling(error, 1, where, titles=[page("Eiffel Tower")]), **kw).state == "shown"
    lost = finder.find("Eiffel Tower", open_url=_stumbling(error, 9, where, titles=[page("Eiffel Tower")]), **kw)
    assert lost.state == "error" and lost.error


def test_a_page_that_is_not_there_is_not_asked_for_twice():
    asked = []

    def open_url(request, timeout):
        asked.append(request.full_url)
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)
    assert finder.find("Eiffel Tower", open_url=open_url, resolve=public, pause=0).state == "error" and len(asked) == 1


@pytest.fixture
def site(monkeypatch):
    """A small server on this computer that plays Wikimedia: what it serves is set by the test."""
    served, hits = {}, []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            hits.append(self.path)
            status, headers, body = served.get(self.path, (404, {}, b""))
            self.send_response(status)
            for key, value in {"Content-Length": str(len(body)), **headers}.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(W, "_public_address", lambda _a: True)              # (this test server stands on this computer)
    yield f"http://127.0.0.1:{server.server_port}", served, hits
    server.shutdown()
    server.server_close()


def test_a_large_picture_arrives_whole_and_a_cut_one_does_not_count(site):
    """Every download stopped at 1.2 MB, a measure for web pages: a larger photograph was stored with its lower half missing."""
    base, served, _hits = site
    kind = {"Content-Type": "image/jpeg"}
    served["/large"] = (200, kind, b"x" * 3_000_000)
    served["/huge"] = (200, kind, b"x" * (images.MAX_FETCH + 5))
    served["/cut"] = (200, {**kind, "Content-Length": "5000"}, b"x" * 2000)

    def get(path):
        return W.open_whole(urllib.request.Request(base + path), 3, images.MAX_FETCH, ("127.0.0.1",))
    assert len(get("/large")[2]) == 3_000_000
    for path in ("/huge", "/cut"):
        with pytest.raises(urllib.error.URLError):
            get(path)


def test_a_picture_is_never_followed_to_another_house(site):
    base, served, hits = site
    port = base.rsplit(":", 1)[1]
    served["/away"] = (302, {"Location": f"http://localhost:{port}/tracker"}, b"")
    served["/tracker"] = (200, {"Content-Type": "image/png"}, b"x")
    with pytest.raises(urllib.error.URLError):
        W.open_whole(urllib.request.Request(base + "/away"), 3, 1000, ("127.0.0.1",))
    assert hits == ["/away"]


def test_a_server_that_drips_does_not_hold_the_look(site, monkeypatch):
    base, _served, _hits = site
    monkeypatch.setattr(W, "WHOLE_S", 0.6)

    class Drip:
        status, headers = 200, {"Content-Type": "image/png"}

        def read1(self, n):
            time.sleep(0.05)
            return b"x"
    began = time.monotonic()
    with pytest.raises(TimeoutError):
        W._read_all(Drip(), 10_000)
    assert time.monotonic() - began < 3


def test_the_same_wish_gives_the_same_picture_although_the_network_is_gone(monkeypatch):
    finder.forget()
    real, asked = wiki(titles=[page("Eiffel Tower")])
    monkeypatch.setattr(W, "_default_open", real)
    monkeypatch.setattr(images, "fetch", real)
    first = finder.find("Eiffel Tower", resolve=public, pause=0)

    def gone(request, timeout):
        raise urllib.error.URLError("no route")
    monkeypatch.setattr(W, "_default_open", gone)
    again = finder.find("eiffel tower", resolve=public, pause=0)
    assert (first.state, again.state, again.title, again.raw) == ("shown", "shown", first.title, first.raw)
    assert finder.find("Eiffel Tower", avoid=("Eiffel Tower",), resolve=public, pause=0).state == "error"        # a wrong one is looked for anew
    finder.forget()
    assert finder.find("Eiffel Tower", resolve=public, pause=0).state == "error"


# -- the store -----------------------------------------------------------------------------------------------------
def _file(ref):
    return next(images.store_dir().glob(ref + ".*"))


def _other() -> bytes:
    from PySide6.QtCore import QBuffer
    from PySide6.QtGui import QColor, QImage

    img, dev = QImage(40, 40, QImage.Format.Format_RGB32), QBuffer()
    img.fill(QColor("#aa2222"))
    dev.open(QBuffer.OpenModeFlag.WriteOnly)
    img.save(dev, "PNG")
    return bytes(dev.data())


@pytest.mark.parametrize("damage", [b"", b"half a pict", None], ids=["empty", "broken", "another picture"])
def test_a_stored_picture_that_was_changed_is_never_shown_and_heals(qapp, damage):
    ref = images.put(_png())["ref"]
    good = _file(ref).read_bytes()
    _file(ref).write_bytes(_other() if damage is None else damage)
    spec = images.image_spec("A", "b", [{"ref": ref}], "Wikimedia Commons (via Wikipedia)")
    diagram = {"kind": "timeline", "events": [{"label": "x", "image": {"ref": ref}}]}
    assert images.raw_of(ref) is None and images.data_uri(ref) is None and images.payload_for(spec) == {} == images.payload_for(diagram) and not images.whole(spec)
    assert images.put(_png())["ref"] == ref and _file(ref).read_bytes() == good
    assert images.payload_for(spec) and images.payload_for(diagram) and images.whole(spec)         # (a miss is not remembered)


@pytest.mark.parametrize("ref", ["../../etc/passwd", "0123456789abcdef\n", "0123456789ABCDEF", "", None, 7, "0123456789abcde"])
def test_only_a_reference_reaches_the_disk(ref):
    assert images.raw_of(ref) is None and images.data_uri(ref) is None


# -- the turn ------------------------------------------------------------------------------------------------------
def _claims(message) -> bool:
    return photos.claims_photo(message["content"]) or message["content"].startswith(("Here is ", "Aqui est\u00e1 ", "I read ", "The picture is the one"))


def test_a_picture_that_cannot_be_put_on_the_stage_is_not_announced(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(images, "image_spec", lambda *a, **k: {"version": 2, "kind": "image", "title": "", "images": []})
    reply = world.say("show me a picture of Franz Kafka")
    assert not captions(reply) and not _claims(reply) and "Nothing is shown" in reply["content"] and reply["status"] == "ok"
    assert "showed nothing" in world.say("why is there no picture?")["content"]


def test_a_picture_that_left_the_disk_is_looked_for_anew(world):  # noqa: F811
    first = world.say("show me a picture of Franz Kafka")
    _file(first["visual"]["spec"]["images"][0]["ref"]).unlink()
    again = world.say("there is no photo here")
    assert [s for s, _ in world.looked] == ["Franz Kafka", "Franz Kafka"]
    assert captions(again) == captions(first) and images.whole(again["visual"]["spec"])


def test_a_look_that_never_comes_back_ends_with_the_truth(qapp, world, monkeypatch):  # noqa: F811
    held, real = threading.Event(), finder.find

    def find(subject, *a, **k):
        held.wait(20)
        return real(subject, *a, **k)
    monkeypatch.setattr(finder, "find", find)
    monkeypatch.setattr(chat_module, "LOOK_LIMIT_S", 0.4)
    reply = world.say("show me a picture of Franz Kafka")
    assert "took too long" in reply["content"] and not captions(reply) and reply["status"] == "ok"
    held.set()                                                 # it comes after all: too late, the reply stands
    pump(qapp, 0.5)
    assert not captions(reply) and "took too long" in reply["content"] and not world.chat.busy
    monkeypatch.setattr(finder, "find", real)
    assert captions(world.say("show me a picture of Franz Kafka"))


ENDINGS = {"shown": lambda s: finder.Found("shown", s, "Franz Kafka", "writer", _png(), step="title"), "bare": lambda s: finder.Found("bare", s, "Franz Kafka", "writer"),
           "none": lambda s: finder.Found("none", s), "near": lambda s: finder.Found("none", s, near=["Franz Kafka"]), "error": lambda s: finder.Found("error", s, error="Wikipedia is busy."),
           "no picture at all": lambda s: finder.Found("shown", s, "Franz Kafka", "writer", b"<html>sign in</html>"),
           "half a picture": lambda s: finder.Found("shown", s, "Franz Kafka", "writer", _png()[:60]), "breaks off": lambda s: 1 / 0}


@pytest.mark.parametrize("text", ["show me a picture of Franz Kafka", "mostre uma foto de Franz Kafka", "what does Franz Kafka look like?"])
@pytest.mark.parametrize("ending", ENDINGS)
def test_a_reply_says_a_picture_is_there_exactly_when_one_is(world, monkeypatch, ending, text):  # noqa: F811
    monkeypatch.setattr(finder, "find", lambda subject, *a, **k: ENDINGS[ending](subject))
    world.server.script = ["He was a writer from Prague."] * 3
    reply = world.say(text)
    there = bool(captions(reply)) and images.whole(reply["visual"]["spec"])
    assert there == (ending == "shown") == _claims(reply), reply["content"]
    assert reply["content"].strip() and reply["status"] == "ok" and not world.chat.busy


def test_a_visual_that_fails_to_be_planned_leaves_a_reply(world, monkeypatch):  # noqa: F811
    """Whatever breaks in the choice of a visual, the question is answered."""
    monkeypatch.setattr(planner, "_plan", lambda *a, **k: 1 / 0)
    world.server.script = ["It rises in the east."]
    assert world.say("draw a timeline of the Moon landings")["content"].startswith("It rises in the east.")
