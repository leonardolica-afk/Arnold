"""Finding what means the same (0.105). A stand-in for the search model knows a few words of two languages; all conversations are invented."""
from __future__ import annotations

import json
import math
import threading
from array import array
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest

from arnold.core.config import ConfigStore
from arnold.core.memory import MemoryStore
from arnold.past import meaning as M
from helpers import wait_until
from test_cortex_chat import cortex_server, world  # noqa: F401
from test_past import api, ask, fill, sent, w  # noqa: F401

# what the stand-in model takes for the same thing
SENSES = [("boat", "barco", "hull", "planks"), ("wood", "larch", "oak", "madeira"), ("cats", "pets", "gatos", "cat"), ("colour", "blue", "paint", "cor"), ("carpenter", "living", "job", "trabalho", "furniture"),
          ("cello", "violoncelo", "instrument", "instrumento"), ("name", "called", "nome", "named", "chama"), ("roof", "telhado"), ("sunday", "tip", "rainy")]


def sense(text: str, *_a) -> array:
    words = {x.strip("?!.,:;\"'").lower() for x in text.split()}
    v = [2.0 if words & set(s) else 0.0 for s in SENSES] + [0.35]
    size = math.hypot(*v)
    return array("f", [x / size for x in v])


LIFE = [{"day": "2026-12-20", "said": [["For the planks I decided on larch, because oak was too heavy.", "Good choice."], ["We have two cats, Pixel and Byte.", "Lovely."]]},
        {"day": "2026-12-21", "said": [["faz uns meses que comecei a estudar violoncelo", "Que legal."], ["what is a good wood for a shelf?", "Pine is fine for that."]]}]


@pytest.fixture
def finder(qapp, monkeypatch, tmp_path):
    """The finder on a store of its own, with the server and the background made simple."""
    monkeypatch.setattr(M, "ask", lambda _port, _key, texts, _wait: [sense(t.split("| ")[-1].split(": ", 1)[-1]) for t in texts])
    monkeypatch.setattr(M, "run_in_background", lambda fn, done=None, failed=None: done(fn()))
    store = fill(MemoryStore(tmp_path / "b.db"), LIFE)
    s = SimpleNamespace(memory=store, config=ConfigStore(), registry=SimpleNamespace(entries=lambda: []), chat=SimpleNamespace(busy=False), knowledge=None)
    m = M.Meaning(s)
    m.server.is_ready = lambda: True
    yield m
    store.close()


def read_all(m):
    for _ in range(50):
        m.work()
        if not m._todo and not m._working:
            break
    m._timer.stop()


def marks(m):
    return m.s.memory.meaning_marks((*M.Meaning.KINDS, M.FACT, M.NOTE))


def test_what_was_told_asked_and_replied_are_kept_apart(finder):
    read_all(finder)
    kinds = [k for k, _ref in marks(finder)]
    assert (kinds.count(M.SAID), kinds.count(M.ASKED)) == (3, 1) and kinds.count(M.REPLIED) == 1             # (a reply of two words says nothing)
    assert M.heard("chat.user", "The hull is green. What do you think?") == [(M.SAID, "The hull is green."), (M.ASKED, "What do you think?")]
    assert M.heard("chat.user", "make a note that the saw needs a blade")[0] == (M.SAID, "the saw needs a blade")


@pytest.mark.parametrize("asked, has", [("which wood is the hull made of?", "larch"), ("what are my pets called?", "Pixel"), ("qual o nome dos meus gatos?", "Pixel"), ("which instrument do I play?", "violoncelo")])
def test_other_words_and_the_other_language_find_it(finder, asked, has):
    read_all(finder)
    first = finder.near(asked, (M.SAID,), 1)[0]
    assert has in finder.s.memory.exchange(int(first.ref))["asked"]


def test_nothing_is_read_twice_and_what_changed_is_read_again(finder):
    seen = []
    real = finder.s.memory.keep_meanings
    finder.s.memory.keep_meanings = lambda rows: (seen.extend(r[:2] for r in rows), real(rows))
    fact = finder.s.memory.add_memory("The user is a carpenter", status="accepted")
    read_all(finder)
    first = len(seen)
    finder._up_to = 0                                                          # the next start
    read_all(finder)
    assert len(seen) == first and (M.FACT, str(fact)) in seen
    finder.s.memory.edit_memory(fact, "The user is a cook")
    read_all(finder)
    assert seen[first:] == [(M.FACT, str(fact))]
    finder.s.memory.set_memory_status(fact, "rejected")
    read_all(finder)
    assert (M.FACT, str(fact)) not in marks(finder)


def test_deleting_a_chat_deletes_what_was_read_of_it_at_once(finder):
    read_all(finder)
    finder.s.memory.forget_conversation("c1")
    left = {ref for _kind, ref in marks(finder)}
    assert left and all(finder.s.memory.exchange(int(r))["conversation_id"] == "c2" for r in left)


def test_a_chat_deleted_while_it_is_being_read_does_not_come_back(finder, monkeypatch):
    waiting = []
    monkeypatch.setattr(M, "run_in_background", lambda fn, done=None, failed=None: waiting.append((fn(), done)))
    finder.work()
    finder.s.memory.forget_conversation("c1")
    found, done = waiting[0]
    done(found)
    assert all(finder.s.memory.exchange(int(ref)) is not None for _k, ref in marks(finder))
    finder._timer.stop()


def test_another_model_reads_everything_again(finder):
    read_all(finder)
    finder.s.memory.meanings_by("one model 256")
    assert not marks(finder)
    finder._up_to = 0
    read_all(finder)
    assert marks(finder)
    finder.s.memory.meanings_by("one model 256")
    assert marks(finder)


def test_nothing_is_read_beside_a_reply(finder):
    finder.s.chat.busy = True
    finder.work()
    assert not marks(finder) and finder._timer.isActive()
    finder._timer.stop()


@pytest.mark.parametrize("trouble", [OSError("refused"), TimeoutError("late"), ValueError("no json")])
def test_a_late_or_broken_server_leaves_the_words(finder, monkeypatch, trouble):
    read_all(finder)
    asked = []

    def broken(*_a):
        asked.append(1)
        raise trouble

    monkeypatch.setattr(M, "ask", broken)
    assert finder.about("what are my pets called?", (M.SAID,)) == [] and finder.about("what are my pets called?", (M.FACT,)) == []
    assert len(asked) == 1                                                     # one wait in a turn, not one for each place


def test_the_bar_is_higher_the_less_it_is_about_the_owner(finder, monkeypatch):
    bars = []
    monkeypatch.setattr(finder, "near", lambda _t, _k, _m, least: bars.append(least) or [])
    for text in ("what's my boat called?", "can I eat this?", "what is a boat?"):
        finder.about(text, (M.SAID,))
    assert bars == [M.BAR_OWN, M.BAR_FIRST, M.BAR] and bars == sorted(bars)


def test_the_switch_and_the_missing_model(finder):
    assert finder.start() is False and finder.no_model
    finder.s.config.set("memory.meaning", False)
    assert not finder.ready() and finder.vector("what are my pets called?") is None


def test_the_model_is_known_by_its_family_and_may_be_chosen(tmp_path):
    entries = [{"key": "a", "architecture": "llama"}, {"key": "b", "architecture": "gemma-embedding2", "missing": True}, {"key": "c", "architecture": "gemma-embedding2"}]
    assert M.choose_model(entries)["key"] == "c" and M.choose_model(entries, "a")["key"] == "a" and M.choose_model(entries[:2]) is None
    own = tmp_path / "m.gguf"
    own.write_bytes(b"x")
    assert M.choose_model([], str(own))["path"] == str(own)


def test_the_server_is_asked_directly_and_its_numbers_are_made_short(monkeypatch):
    got = {}

    class Fake(BaseHTTPRequestHandler):
        def log_message(self, *_a): ...

        def do_POST(self):  # noqa: N802
            got.update(path=self.path, key=self.headers["Authorization"], body=json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            if got["body"]["input"] == ["go away"]:
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.1:9/")
                self.end_headers()
                return
            body = json.dumps({"data": [{"index": 1, "embedding": [0.0, 2.0] * 384}, {"index": 0, "embedding": [3.0, 0.0] * 384}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")                      # a proxy never sees what the owner said
    server = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        first, second = M.ask(server.server_port, "k", ["one", "two"], 3)
        assert len(first) == M.DIM and first[0] > 0 and first[1] == 0 and second[0] == 0 and math.isclose(math.sumprod(first, first), 1, abs_tol=1e-4)
        assert got["path"] == "/v1/embeddings" and got["key"] == "Bearer k"
        with pytest.raises(OSError):                                            # not followed anywhere
            M.ask(server.server_port, "k", ["go away"], 3)
        with pytest.raises(OSError):                                            # two came for three
            M.ask(server.server_port, "k", ["a", "b", "c"], 3)
    finally:
        server.shutdown()
        server.server_close()


# -- in a turn -----------------------------------------------------------------------------------------------------------
@pytest.fixture
def knows(finder, world):  # noqa: F811
    """The chat of the other tests, with the finder on its brain."""
    world.s.config.set("visual.mode", "off")
    fill(world.memory, LIFE)
    finder.s.memory.close()
    finder.s = SimpleNamespace(memory=world.memory, config=world.s.config, registry=finder.s.registry, chat=SimpleNamespace(busy=False), knowledge=None)
    world.s.meaning = finder
    read_all(finder)
    return world


@pytest.mark.parametrize("asked, has", [("what are my pets called?", "Pixel"), ("which wood did I pick for the hull?", "larch"), ("qual o nome dos meus gatos?", "Pixel"), ("que instrumento eu toco?", "violoncelo")])
def test_a_question_in_other_words_gets_what_was_told(qapp, knows, asked, has):
    reply = ask(qapp, knows, asked)
    told = sent(knows.model)[-1]["content"]
    assert has in told and reply["past"] and "never" in told.lower()


def test_what_comes_nearest_is_named_as_such(qapp, knows):
    ask(qapp, knows, "which madeira did we choose for the hull?")
    told = sent(knows.model)[-1]["content"]
    assert "nearest in meaning" in told and "larch" in told and "say in one sentence that you find nothing" in told


@pytest.mark.parametrize("asked", ["What is the capital of Portugal?", "my roof got a new coat yesterday", "thanks!"])
def test_what_does_not_belong_stays_away(qapp, knows, asked):
    reply = ask(qapp, knows, asked)
    posts = [*knows.model.posts(), *knows.cortex.posts()]
    assert posts and "Pixel" not in json.dumps(posts) and "larch" not in json.dumps(posts) and "past" not in reply


def test_a_chat_off_the_record_is_never_read(qapp, knows):
    knows.chat.conversation.private = True
    before = set(marks(knows.s.meaning))
    ask(qapp, knows, "my cats are called Ink and Dot")
    read_all(knows.s.meaning)
    assert set(marks(knows.s.meaning)) == before


def test_an_online_model_gets_nothing_found_by_meaning(qapp, knows):
    from helpers import FakeOpenAI

    server = FakeOpenAI()
    profile = knows.s.config.upsert_api_profile({"name": "Cloud", "base_url": server.url, "model": "cloud-1", "context_tokens": 32000})
    knows.s.config.set("reasoning.mode", "api")
    knows.s.config.set("reasoning.active_api_profile", profile["id"])
    try:
        ask(qapp, knows, "what are my pets called?")
        assert server.posts() and "Pixel" not in json.dumps(sent(server))
    finally:
        knows.chat.stop()
        server.close()


# -- the notes and the page ---------------------------------------------------------------------------------------------------
def test_the_notes_are_found_by_meaning_and_not_drawn_from(finder, tmp_path):
    from arnold.knowledge import turn as knowledge_turn
    from arnold.knowledge.files import Files
    from arnold.knowledge.index import Index

    (tmp_path / "v").mkdir()
    (tmp_path / "v" / "About me.md").write_text("---\ntype: person\n---\n\n# About me\n\nI am a carpenter and restore old furniture.\n", encoding="utf-8")
    index = Index(Files(tmp_path / "v"))
    index.sync()
    finder.s.knowledge = SimpleNamespace(ready=True, index=index)
    read_all(finder)
    services = SimpleNamespace(config=finder.s.config, knowledge=finder.s.knowledge, meaning=finder, brain=None)
    found = knowledge_turn.passages(services, "what do I do for a living?", [])
    assert [p.name for p in found] == ["About me"] and "carpenter" in found[0].text
    assert knowledge_turn.passages(services, "what do I do for a living?", [], near=False) == []
    (tmp_path / "v" / "About me.md").unlink()
    index.sync()
    read_all(finder)
    assert not [k for k in marks(finder) if k[0] == M.NOTE]


def test_the_page_offers_the_model_and_fetches_nothing_by_itself(qapp, keyring_backend):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services
    from arnold.ui.memory_page import MemoryPage

    services = Services(credentials=CredentialStore(backend=keyring_backend))
    asked = []
    services.downloads.request = lambda *a: asked.append(a) or (None, "")
    try:
        page = MemoryPage(services)
        page.show()
        assert wait_until(qapp, page.btn_get.isVisible, 3) and "309 MB" in page.btn_get.text() and not asked
        page.btn_get.click()
        assert asked[0][:3] == (M.REPO, M.REVISION, M.FILE) and len(asked[0][4]) == 64
        services.config.set("memory.meaning", False)
        page._follow_finder()
        assert not page.btn_get.isVisible()
    finally:
        services.shutdown()


def test_looking_through_ten_thousand_texts_is_quick(finder):
    import time

    v = sense("boat wood")
    long = array("f", list(v) + [0.0] * (M.DIM - len(v)))
    finder._stamp, finder._known = finder.s.memory.meaning_changes, {M.SAID: ([str(i) for i in range(10_000)], [long] * 10_000)}
    finder._last = ("a boat", long)
    best = min((lambda t: (finder.near("a boat", (M.SAID,), 5), time.perf_counter() - t)[1])(time.perf_counter()) for _ in range(3))
    assert best < 0.25                                                          # (about 0.03 s here; the bound allows a busy computer)
    print(f"{best * 1000:.0f} ms")


@pytest.mark.parametrize("text", ["my sister said it will rain on the boat", "we need a name for the boat", "lembre que eu gosto do barco", "remember that the boat is blue", "translate: what is my boat called?", "como se diz barco em alem\u00e3o?",
                                  "vamos falar sobre o barco"])
def test_where_nothing_is_asked_nothing_is_laid_beside_it(finder, text):
    read_all(finder)
    assert finder.about(text, (M.SAID,)) == []


def test_an_answer_of_two_words_says_nothing_by_itself():
    assert M.heard("chat.user", "The short one.") == M.heard("chat.user", "It is the pump.") == []
    assert M.heard("chat.user", "My dog is Rex.") == [(M.SAID, "My dog is Rex.")]


@pytest.mark.parametrize("text, bar", [("tell me about the last week of the war", M.BAR), ("me lembre como funciona a infla\u00e7\u00e3o", M.BAR), ("can I eat this in the evening?", M.BAR_FIRST), ("what's my boat called?", M.BAR_OWN)])
def test_how_near_it_must_be_depends_on_whose_question_it_is(text, bar):
    assert M.bar(text) == bar


def test_the_same_thing_said_three_times_leaves_room_for_the_rest(finder):
    fill(finder.s.memory, [{"day": f"2026-12-2{n}", "said": [["I restore furniture in my workshop.", "Good trade."]]} for n in (3, 4, 5)] + [{"day": "2026-12-26", "said": [["Some furniture I build is a boat, really.", "Ha."]]}])
    read_all(finder)
    refs = [int(n.ref) for n in finder.near("what is my job?", (M.SAID,), 2)]
    said = [finder.s.memory.exchange(i)["asked"] for i in refs]
    assert len(said) == len(set(said)) == 2 and "boat, really" in said[1]
