"""0.114: the search model as a part of its own in the Overview: which model, where it runs, how much it has read, and a model nobody has
measured is measured by Arnold before it is used."""
from __future__ import annotations

import math
import random
from array import array

import pytest

from arnold.core.config import ConfigStore
from arnold.cortex.runtime import candidates as small_chat_models
from arnold.models import choices, compat
from arnold.past import meaning as M
from arnold.ui import overview_page as O
from helpers import pump
from test_meaning import finder, read_all  # noqa: F401 - a finder on a store of its own


def entry(name: str, arch: str, **more) -> dict:
    return {"key": f"x/{name}@{'a' * 40}:{name}.gguf", "repo_id": f"x/{name}", "filename": f"{name}.gguf", "path": f"{name}.gguf", "size": 37_000_000, "architecture": arch, **more}


GEMMA, OLD_GEMMA = entry("embeddinggemma-2-Q8_0", "gemma-embedding2", size=M.SIZE), entry("embeddinggemma-300m-Q8_0", "gemma-embedding")
BGE, QWEN_SEARCH = entry("bge-small-en-v1.5-q8_0", "bert"), entry("Qwen3-Embedding-0.6B-Q8_0", "qwen3", parameters=0.6e9, has_chat_template=True)
CHAT, SORTER = entry("qwen2.5-1.5b-instruct-q4_k_m", "qwen2", parameters=1.5e9, has_chat_template=True), entry("bge-reranker-v2-m3-Q8_0", "bert")
LIBRARY = [CHAT, BGE, SORTER, QWEN_SEARCH, GEMMA]


def test_the_pictures_of_the_record_know_it_as_a_part_of_memory():
    """"What 0.114 changed" lit the web search."""
    from arnold.record import anatomy
    assert anatomy.touched("The search model has a part of its own in the Overview", "0.114").id == "memory"
    assert anatomy.touched("Search finds more pages on the web", "0.114").id == "search"


# -- which files are search models ----------------------------------------------------------------------------------------
def test_a_search_model_is_known_by_its_build_or_its_name():
    assert [e["filename"] for e in LIBRARY if compat.searches(e)] == [BGE["filename"], QWEN_SEARCH["filename"], GEMMA["filename"]]


def test_a_search_model_is_offered_as_no_mind():
    """A search model of 0.6 B was the smallest "chat model" of the library, and would have been the small mind."""
    assert [e["key"] for e in small_chat_models(LIBRARY)] == [CHAT["key"]]
    assert not compat.runs_alone(GEMMA) and not compat.runs_alone(QWEN_SEARCH) and compat.runs_alone(CHAT)


def test_the_tested_one_is_taken_by_itself_and_no_other():
    assert M.choose_model(LIBRARY)["key"] == GEMMA["key"] and M.choose_model([CHAT, BGE, SORTER]) is None
    assert M.choose_model(LIBRARY, BGE["key"])["key"] == BGE["key"] and M.choose_model([GEMMA], "gone")["key"] == GEMMA["key"]
    assert M.tested(GEMMA) and not any(M.tested(e) for e in (BGE, QWEN_SEARCH, OLD_GEMMA))


@pytest.mark.parametrize("e, asked, text, whole", [(GEMMA, "task: search result | query: x", "title: none | text: x", False), (BGE, "Represent this sentence for searching relevant passages: x", "x", True),
                                                   (entry("multilingual-e5-small", "bert"), "query: x", "passage: x", True), (entry("nomic-embed-text-v1.5", "nomic-bert"), "search_query: x", "search_document: x", False),
                                                   (entry("all-MiniLM-L6-v2", "bert"), "x", "x", True)])
def test_each_family_is_asked_in_the_words_it_was_made_with(e, asked, text, whole):
    way = M.way_of(e)
    assert (way.asked.format("x"), way.text.format("x"), way.dims is None) == (asked, text, whole)
    assert ("--pooling" in way.extra) is (e is GEMMA)                # the others say it in their own file


# -- a model nobody has measured -------------------------------------------------------------------------------------------
def stand_in(own: float, other: float, spread: float, knows: int = 99):
    """A model with a scale of its own: how near a question is to its own sentence, and to a stranger's."""
    dice = random.Random(7)
    questions, told = [q for q, _t in M.CHECK], [t for _q, t in M.CHECK]

    def ask(_port, _key, texts, _wait, dims=M.DIM):
        out = []
        for t in texts:
            if t in questions:
                i = questions.index(t)
                out.append(array("f", [own if k == i and i < knows else dice.gauss(other, spread) for k in range(len(told))]))
            else:
                out.append(array("f", [1.0 if told[k] == t else 0.0 for k in range(len(told))]))
        return out
    return ask


def measured(finder, monkeypatch, e, **scale):  # noqa: F811
    monkeypatch.setattr(M, "ask", stand_in(**scale))
    monkeypatch.setattr(M, "way_of", lambda _e: M.Way("{}", "{}", None, ()))
    monkeypatch.setattr(finder.server, "start", lambda *a, **k: True)
    finder.s.registry.entries = lambda: [e]
    finder.s.config.set("memory.meaning_model", e["key"])
    assert finder.start()
    finder._on_state("ready")
    return finder


def test_its_scale_is_brought_to_the_one_the_bars_were_set_for(finder, monkeypatch):  # noqa: F811
    """bge-small put a question and its answer at 0.57: with the bars of the tested model (0.70 and up) nothing would ever have been found."""
    m = measured(finder, monkeypatch, BGE, own=0.62, other=0.40, spread=0.05)
    assert m.ready() and m.own_check == (12, 12)
    assert m._like(0.62) > M.BAR_OWN and m._like(0.40) < 0.66 and m._like(1.0) == 1.0
    assert m._like(0.62) > m._like(0.5) > m._like(0.4)


def test_a_loud_model_gets_no_lower_bar(finder, monkeypatch):  # noqa: F811
    """Some models call everything near: 0.85 between strangers is nothing."""
    m = measured(finder, monkeypatch, BGE, own=0.93, other=0.85, spread=0.02)
    assert m._like(0.86) < M.BAR_OWN < m._like(0.93)


def test_one_that_cannot_tell_texts_apart_is_not_used(finder, monkeypatch):  # noqa: F811
    stopped = []
    monkeypatch.setattr(finder.server, "stop", lambda: stopped.append(1))
    m = measured(finder, monkeypatch, BGE, own=0.5, other=0.5, spread=0.1, knows=0)
    assert not m.ready() and m.state == "failed" and "apart" in m.error and stopped


def test_one_that_gives_no_numbers_is_not_used(finder, monkeypatch):  # noqa: F811
    monkeypatch.setattr(finder.server, "stop", lambda: None)
    monkeypatch.setattr(M, "run_in_background", lambda fn, done=None, failed=None: failed("HTTP 400"))
    m = measured(finder, monkeypatch, CHAT, own=0.6, other=0.4, spread=0.05)
    assert not m.ready() and m.state == "failed" and m.error


def test_until_it_is_measured_nothing_is_found_with_it(finder, monkeypatch):  # noqa: F811
    waiting = []
    monkeypatch.setattr(M, "run_in_background", lambda fn, done=None, failed=None: waiting.append((fn, done)))
    m = measured(finder, monkeypatch, BGE, own=0.62, other=0.40, spread=0.05)
    assert not m.ready() and m.near("the hull", (M.SAID,)) == [] and m.state == "checking"
    fn, done = waiting[0]
    done(fn())
    assert m.ready()


def test_the_tested_one_is_taken_at_its_word(finder):  # noqa: F811
    assert finder._like(0.7312) == 0.7312 and finder.own_check is None


# -- changing it ------------------------------------------------------------------------------------------------------------
@pytest.fixture
def services(qapp, keyring_backend, monkeypatch):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services

    s = Services(credentials=CredentialStore(backend=keyring_backend))
    monkeypatch.setattr(s.cortex, "start", lambda: (True, ""))
    for e in (CHAT, BGE, SORTER, GEMMA):
        s.registry._entries[e["key"]] = dict(e)
    began = []

    def start(model, _exe, **how):
        began.append((model["filename"], how))
        s.meaning.server.model = model
        s.meaning.server._set_state("loading")
        return True

    def stop():
        if s.meaning.server.state != "stopped":
            s.meaning.server._set_state("stopped")
            s.meaning.server.stopped.emit()
    monkeypatch.setattr(s.meaning.server, "start", start)
    monkeypatch.setattr(s.meaning.server, "stop", stop)
    s.began = began
    yield s
    s.shutdown()
    pump(qapp, 0.1)


def test_another_model_is_loaded_in_place_of_the_running_one(services):
    """The setting was there since 0.105 and did nothing while a model ran."""
    services.meaning.start()
    services.config.set("memory.meaning_model", BGE["key"])
    assert [n for n, _h in services.began] == [GEMMA["filename"], BGE["filename"]]
    assert "--pooling" in services.began[0][1]["extra"] and "--pooling" not in services.began[1][1]["extra"]
    services.config.set("memory.meaning", False)
    assert services.meaning.state == "off" and len(services.began) == 2


@pytest.mark.parametrize("device, free, layers, said", [("cpu", 9000, 0, "Processor"), ("gpu", 9000, -1, "Graphics card"), ("gpu", 300, 0, "only 300 MB free"), ("gpu", None, 0, "not known"), ("nonsense", 9000, 0, "Processor")])
def test_the_processor_is_the_rule_and_a_full_card_is_left_alone(services, device, free, layers, said):
    services.meaning.free_vram = lambda: free
    services.config.set("memory.meaning_device", device)
    services.meaning.start()
    how = services.began[-1][1]
    assert how["gpu_layers"] == layers and how["cpu_only"] is (layers == 0) and said in services.meaning.device_note


def test_a_batch_of_the_last_model_is_not_kept_under_the_new_one(finder):  # noqa: F811
    kept = []
    finder.s.memory.keep_meanings = kept.append
    batch = [(("said", "1"), "x")]
    old = finder._run
    finder._run += 1
    finder._read(old, batch, [array("f", [1.0])])
    assert kept == []


# -- in the Overview ---------------------------------------------------------------------------------------------------------
def node(s) -> O.Node:
    return next(n for n in O.subsystems(s) if n.id == "meaning")


def test_its_node_stands_beside_the_memory_and_says_what_is_so(services):
    n = node(services)
    assert n.beside == ("hippocampus", True) and not n.core and n.link is True and n.model.startswith("Automatic")
    facts = dict(n.facts)
    assert facts["Runs on"].startswith("Processor") and facts["Size"] == "309 MB" and facts["Tested"] == "Yes" and "Read" in facts
    assert {k for _t, k, *_ in n.toggles} == {"memory.meaning", "memory.meaning_device"}
    services.config.set("memory.meaning", False)
    n = node(services)
    assert (n.status, n.state, n.link) == ("Off", "off", False)
    services.config.set("memory.meaning", True)
    services.config.set("memory.recall", False)
    assert node(services).state == "off" and "memory" in node(services).status.lower()


def test_its_list_warns_of_what_nobody_measured(services):
    items = choices.node_choices(services, "meaning")
    assert [(c.kind, c.ident, c.current) for c in items] == [("auto", "", True), ("local", BGE["key"], False), ("local", GEMMA["key"], False)]
    assert "untested" in items[1].label and "untested" not in items[2].label
    assert choices.choose(services, "meaning", items[1])[0] and services.config.get("memory.meaning_model") == BGE["key"]
    services.meaning.start()
    services.meaning.entry = dict(BGE)
    assert "less or wrong" in dict(node(services).facts)["Tested"]
    assert not choices.choose(services, "meaning", choices.Choice("local", CHAT["key"], "x"))[0]
    assert choices.choose(services, "meaning", choices.Choice("auto", "", "x"))[0] and services.config.get("memory.meaning_model") == ""


def test_without_a_model_it_offers_the_tested_one(services):
    for key in (GEMMA["key"], BGE["key"]):
        services.registry._entries.pop(key)
    asked = []
    services.downloads.request = lambda *a: asked.append(a) or ("j", "")
    services.meaning.start()
    n = node(services)
    assert (n.status, n.state) == ("No model", "warn")
    text, act = n.actions[0]
    assert "309 MB" in text and not asked
    act()
    assert asked[0][:3] == (M.REPO, M.REVISION, M.FILE)


def test_it_can_be_loaded_anew(services):
    services.meaning.start()
    dict(node(services).actions)["Restart"]()
    assert len(services.began) == 2


def test_its_link_is_cut_and_joined_like_the_others(qapp, services):
    page = O.OverviewPage(services)
    try:
        menu = page.link_menu("meaning")
        assert menu.actions()[0].text() == "Disconnect from the Hippocampus"
        menu.actions()[0].trigger()
        assert services.config.get("memory.meaning") is False and page.link_menu("meaning").actions()[0].text() == "Connect to the Hippocampus"
        assert page.save_preset("Words only")[0] and services.config.get("overview.presets")[0]["links"]["meaning"] is False
        page.load_preset("Default")
        assert services.config.get("memory.meaning") is True
        canvas = page.canvas
        canvas.resize(1200, 800)
        page.refresh()
        mine, memory = (next(n for n in canvas.nodes if n.id == i) for i in ("meaning", "hippocampus"))
        end = canvas.link_path(mine).pointAtPercent(1.0)
        assert canvas.node_rect(memory).adjusted(-3, -3, 3, 3).contains(end)                 # to the memory, not to the CORE
        page.inspect("meaning", animate=False)
    finally:
        page.deleteLater()


def test_no_two_nodes_lie_on_each_other_also_in_an_old_arrangement(qapp, services):
    page = O.OverviewPage(services)
    try:
        canvas = page.canvas
        canvas.resize(1200, 800)

        def apart() -> bool:
            rects = [canvas.node_rect(n) for n in canvas.nodes]
            return not any(a.intersects(b) for i, a in enumerate(rects) for b in rects[i + 1:])
        page.refresh()
        assert apart()
        x, y = O.DEFAULT_POS["meaning"]
        services.config.set("overview.layout", [{"id": "visual", "x": x, "y": y}, {"id": "motor", "x": x, "y": y - 0.12}])      # saved before there was this part
        page.refresh()
        assert apart() and math.isclose(next(n for n in canvas.nodes if n.id == "visual").pos[0], x)
    finally:
        page.deleteLater()


def test_the_settings_are_there():
    cfg = ConfigStore()
    assert cfg.get("memory.meaning_device") == "cpu" and cfg.get("memory.meaning_model") == ""


def test_a_model_on_the_processor_does_not_open_the_graphics_card(qapp, tmp_path, monkeypatch):
    """Two models that run on the processor held 172 MB each of the card: the load report opened it to describe it. The big model went without."""
    from arnold.models import runtime
    seen = []
    monkeypatch.setattr(runtime, "sanitized_environment", lambda extra=None, keep=(): seen.append(dict(extra)) or runtime.QProcess().processEnvironment())
    monkeypatch.setattr(runtime.QProcess, "start", lambda self, *a: None)
    (tmp_path / "x.gguf").write_bytes(b"GGUF")
    (tmp_path / "server.exe").write_bytes(b"MZ")
    for cpu_only in (True, False):
        server = runtime.LlamaServer()
        assert server.start({"key": "x", "path": str(tmp_path / "x.gguf"), "filename": "x.gguf", "size": 4}, tmp_path / "server.exe", cpu_only=cpu_only), server.error
        server.shutdown()
    assert seen[0].get("CUDA_VISIBLE_DEVICES") == "-1" and "CUDA_VISIBLE_DEVICES" not in seen[1]


def test_what_the_card_costs_is_said_as_measured(services):
    """Measured 2026-12-31 while reading: 482 MB for the tested model, 296 MB for a small one. It said 0.8 GB."""
    services.meaning.free_vram = lambda: 9000
    services.config.set("memory.meaning_device", "gpu")
    services.meaning.start()
    assert services.meaning.device_note == "Graphics card (0.5 GB less for the big model)"
