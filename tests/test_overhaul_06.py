"""The 0.06 overhaul: the header Web search switch and the web prompt, visual follow-ups that draw the
previous answer, brand logos, the Recommended showcase, the Filter popover, More info on a tile click,
and the Overview's zoom, pan and icon badges behind a frosted inspector."""
from __future__ import annotations

import datetime as dt
import json
from types import SimpleNamespace

import pytest

from arnold.chat import ChatSession
from arnold.core import about
from arnold.core import tasks as T
from arnold.core import websearch as W
from arnold.core.config import ConfigStore
from arnold.core.conversations import ConversationStore
from arnold.core.credentials import CredentialStore
from arnold.core.hardware import GpuInfo, HardwareInfo
from arnold.core.identity import Brain
from arnold.models import showcase
from arnold.record import sections
from helpers import FakeRuntime, pump, wait_until

GB = 10**9


# -- when a question needs the web -------------------------------------------------------------------
@pytest.mark.parametrize("text", ["what is the latest Python version?", "qual o preço do dólar hoje",
                                  "what's the weather in Lisbon", "who won the 2026 world cup",
                                  "search the web for llama.cpp releases", "latest news about NASA"])
def test_live_questions_need_the_web(text):
    assert W.needs_web(text, year=2026)


@pytest.mark.parametrize("text", ["explain how a CPU cache works", "how are you today", "what time is it",
                                  "what day is today", "what is the capital of france",
                                  "show me some more about those latest updates",
                                  "what are your latest updates"])
def test_timeless_small_talk_and_questions_about_arnold_do_not(text):
    assert not W.needs_web(text, year=2026)


# -- the switch and the web prompt in a chat turn ------------------------------------------------------
@pytest.fixture
def world(qapp, fake_openai, keyring_backend):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("reasoning.stream", False)
    cfg.set("search.mode", "auto")
    cfg.set("visual.mode", "off")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True), web_search=False)
    services.set_web_search = lambda on: setattr(services, "web_search", bool(on))
    chat = ChatSession(services)
    calls = []

    def fake_search(query, max_results, pages, searx, lang="en"):
        calls.append(query)
        return W.Search(query, [W.Result("Python 3.15 released", "https://example.org/python", "It is out.",
                                         "Released on 1 October 2026.")], provider="Wikipedia")
    chat.search_fn = fake_search
    return SimpleNamespace(s=services, chat=chat, server=fake_openai, calls=calls)


def finish(qapp, world):
    assert wait_until(qapp, lambda: not world.chat.busy, 15)
    pump(qapp, 0.05)
    return world.chat.conversation.messages[-1]


def test_the_switch_overrules_the_setting(world):
    assert world.chat._search_mode() == "off"                       # off at start, whatever Settings say
    world.s.web_search = True
    assert world.chat._search_mode() == "auto"
    world.s.config.set("search.mode", "ask")
    assert world.chat._search_mode() == "ask"
    del world.s.web_search                                          # headless: the setting alone
    assert world.chat._search_mode() == "ask"


def test_a_live_question_with_the_switch_off_asks_instead_of_guessing(qapp, world):
    assert world.chat.send("what is the latest python version?")
    reply = world.chat.conversation.messages[-1]
    assert reply["kind"] == "web_prompt" and "Web search is off" in reply["content"]
    assert [a["id"] for a in reply["actions"]] == ["enable_web", "answer_anyway"]
    assert reply["actions"][0]["label"] == "Enable Web Search"
    assert world.server.posts() == [] and world.calls == []        # no model request, no search
    assert world.chat.send("explain how a CPU cache works")         # timeless: answered as usual
    finish(qapp, world)
    assert len(world.server.posts()) == 1 and world.calls == []


def test_enable_web_search_turns_the_switch_on_and_searches_the_question(qapp, world):
    world.chat.send("what is the latest python version?")
    prompt = world.chat.conversation.messages[-1]
    assert world.chat.act(prompt["id"], "enable_web")
    reply = finish(qapp, world)
    assert world.s.web_search is True and world.calls == ["what is the latest python version?"]
    assert "Released on 1 October 2026." in world.server.posts()[-1]["payload"]["messages"][-1]["content"]
    assert reply["sources"] and not any(m.get("kind") == "web_prompt" for m in world.chat.conversation.messages)
    assert [m["role"] for m in world.chat.conversation.messages] == ["user", "assistant"]


def test_answer_without_searching_answers_once_and_asks_again_next_time(qapp, world):
    world.chat.send("what is the latest python version?")
    prompt = world.chat.conversation.messages[-1]
    assert not world.chat.act(prompt["id"], "something_else")       # only the offered actions
    assert world.chat.act(prompt["id"], "answer_anyway")
    reply = finish(qapp, world)
    assert reply["role"] == "assistant" and reply.get("kind") != "web_prompt"
    assert world.s.web_search is False and world.calls == [] and len(world.server.posts()) == 1
    world.chat.send("what is the weather in Lisbon today?")
    assert world.chat.conversation.messages[-1]["kind"] == "web_prompt"


def test_the_web_prompt_speaks_portuguese_to_portuguese(world):
    world.chat.send("qual o preço do dólar hoje?")
    reply = world.chat.conversation.messages[-1]
    assert "Pesquisa na web" in reply["content"] and reply["actions"][0]["label"] == "Ativar pesquisa na web"


# -- visual follow-ups ------------------------------------------------------------------------------------
def test_more_about_those_updates_is_a_mind_map_of_the_newest_version():
    spec = about.visual_spec("show me some more about those latest updates", "what are your latest updates?")
    assert spec is not None and spec["kind"] == "graph"
    assert spec["title"] == f"What's new in Arnold {about.VERSION}"
    labels = [n["label"] for n in spec["nodes"]]
    assert labels[0] == f"v{about.VERSION}" and len(labels) == 1 + len(sections.names(about.VERSION)) + len(about.CHANGELOG[0][2])
    assert all(len(n["detail"]) <= 200 for n in spec["nodes"])
    assert all(len(lab.split()) <= 4 for lab in labels)
    direct = about.visual_spec("show me what the latest updates about your visual engines are capable of")
    assert direct is None or direct["kind"] != "graph" or "What's new" not in direct["title"]


@pytest.fixture
def vworld(qapp, fake_openai, keyring_backend):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    cfg.set("visual.mode", "auto")
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                               conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    return SimpleNamespace(s=services, chat=ChatSession(services), server=fake_openai)


def test_a_draw_first_follow_up_is_given_the_previous_answer(qapp, vworld):
    answer = ("The Atlantic Ocean borders Europe and Africa, the Pacific is the largest ocean, and the "
              "Indian Ocean lies between Africa and Australia.")
    vworld.server.script = [answer]
    vworld.chat.send("Tell me about the oceans")
    assert wait_until(qapp, lambda: not vworld.chat.busy, 15)
    assert wait_until(qapp, lambda: vworld.chat._visual_job is None, 15)
    before = len(vworld.server.posts())
    vworld.server.script = ['{"visual": false}', "More on the oceans.", '{"visual": false}']
    vworld.chat.send("show me more about those oceans")
    assert wait_until(qapp, lambda: not vworld.chat.busy, 15)
    assert wait_until(qapp, lambda: vworld.chat._visual_job is None, 15)
    pump(qapp, 0.05)
    posts = vworld.server.posts()[before:]
    assert "Indian Ocean lies between Africa and Australia" in json.dumps(posts[0]["payload"]["messages"])
    msgs = vworld.chat.conversation.messages
    texts = " ".join(m.get("content", "") for m in msgs)
    assert "No visual could be drawn" not in texts                  # no apology for a choice
    assert any(m["role"] == "assistant" and m["content"] == "More on the oceans." for m in msgs)


# -- brand logos --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("model, brand", [
    ({"id": "huihui-ai/Huihui-Qwen3-14B-abliterated-GGUF"}, "qwen"),
    ({"id": "city96/FLUX.1-dev-gguf"}, "flux"),
    ({"id": "unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF"}, "deepseek"),
    ({"id": "bartowski/Meta-Llama-3.1-8B-Instruct-GGUF"}, "meta"),
    ({"id": "second-state/Llava-v1.5-7B-GGUF"}, "llava"),
    ({"id": "NousResearch/Hermes-3-Llama-3.1-8B-GGUF"}, "nousresearch"),
    ({"filename": "Mistral-Small-24B-Q4_K_M.gguf"}, "mistral"),
    ({"id": "bartowski/nvidia_Llama-3.1-Nemotron-Nano-8B-GGUF"}, "nvidia"),
    ({"id": "ggerganov/whisper.cpp"}, "openai"),
    ({"id": "microsoft/Phi-4-mini-instruct-gguf"}, "microsoft"),
    ({"id": "someone/graphite-7b"}, None),
    ({"id": "openbmb/MiniCPM-V-4-gguf"}, None),                    # no logo shipped: the first letter instead
    ({"id": "tiiuae/Falcon-H1-7B-GGUF"}, "tii"), ({"id": "ai21labs/Jamba-mini-GGUF"}, "ai21"), ({"id": "x/Muse-Glimmer-30B-GGUF"}, "meta"),
    ({"id": "google/flan-t5-xl"}, "google"), ({"id": "RekaAI/reka-flash-3"}, "reka"),
    ({"id": "unsloth/DeepSeek-R1-Distill-Qwen-14B-GGUF", "architecture": "qwen2"}, "deepseek"),   # the maker first
    ({"filename": "Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf", "architecture": "qwen3"}, "meta"),     # name over arch
    ({"id": "example/FLUX.1-schnell-gguf", "architecture": "qwen3"}, "flux"),
    ({"filename": "model-Q4_K_M.gguf", "architecture": "llama"}, "meta"),                         # arch as fallback
])
def test_brand_logos_come_from_the_model_name(model, brand):
    from arnold.ui.brands import brand_for

    assert brand_for(model) == brand


def test_every_shipped_logo_renders_silver_and_carries_no_script(qapp):
    from PySide6.QtGui import QColor

    from arnold.ui.brands import ASSETS, SILVER, logo_pixmap

    names = sorted(p.stem for p in ASSETS.glob("*.svg"))
    assert len(names) >= 20 and (ASSETS / "NOTICE.txt").exists()
    for name in names:
        raw = (ASSETS / f"{name}.svg").read_text(encoding="utf-8").lower()
        assert "<script" not in raw and "href=\"http" not in raw and "onload" not in raw
        pm = logo_pixmap(name, 96)                              # large enough for a logo drawn in fine lines
        assert pm is not None and not pm.isNull()
        img = pm.toImage()
        seen = {img.pixelColor(x, y).name() for x in range(0, img.width(), 2) for y in range(0, img.height(), 2)
                if img.pixelColor(x, y).alpha() == 255}
        assert seen and seen <= {QColor(SILVER).name()}, name


# -- the Recommended showcase: facts only ----------------------------------------------------------------
def test_strengths_are_read_from_the_tags():
    item = {"id": "Qwen/Qwen2.5-Coder-14B-Instruct-GGUF", "pipeline_tag": "text-generation",
            "tags": ["code", "chat", "en", "zh", "fr", "de", "es"], "context_length": 131072}
    got = showcase.strengths(item)
    assert got[0] == "code generation and debugging" and len(got) == 4
    assert "following instructions in chat" in got and "many languages" in got
    assert showcase.strengths({"id": "org/plain"}) == []


def test_pros_and_cons_are_facts_about_this_pick_on_this_pc():
    item = {"id": "org/m", "category": "conversational", "license": "apache-2.0", "downloads": 250_000,
            "last_modified": "2026-12-01T00:00:00Z", "file_size": 9 * 2**30}
    verdict = {"tier": "full", "need_gb": 9.4, "vram_total_gb": 12.0}
    pros, cons = showcase.pros_cons(item, verdict, 41.0, "RTX 4070 Ti", today=dt.date(2026, 12, 23))
    assert pros[0] == "Runs entirely in 12 GB VRAM (9.4 GB needed)"
    assert "≈41 tok/s estimated on RTX 4070 Ti" in pros and len(pros) == 3
    assert cons == []
    image = dict(item, category="image", license="", last_modified="2024-01-01")
    pros, cons = showcase.pros_cons(image, {"tier": "ram", "gpu_share": 0.6, "ram_gb": 3.0}, 30.0,
                                    today=dt.date(2026, 12, 23))
    assert cons[0] == "Arnold can't run image models yet"
    assert not any("tok/s" in p for p in pros)                      # no speed for image models
    assert showcase.speed_text(image, 30.0) == "speed not estimated"
    assert showcase.speed_text(item, None) == "speed unknown"


def test_picks_are_ordered_by_category_then_rank():
    items = [{"id": "a", "category": "agentic", "rank": 0}, {"id": "b", "category": "conversational", "rank": 1},
             {"id": "c", "category": "conversational", "rank": 0}, {"id": "d", "category": "image", "rank": 0}]
    assert [i["id"] for i in showcase.pick_order(items)] == ["c", "b", "d", "a"]


# -- filters (pure) ----------------------------------------------------------------------------------------
def test_filters_combine_type_tier_and_availability():
    from arnold.ui.kit import matches

    view = {"cat": "coder", "verdict": {"tier": "full"}, "installed": True}
    assert matches(view, {}) and matches(view, {"cat": set(), "tier": set(), "state": set()})
    assert matches(view, {"cat": {"coder", "agentic"}, "tier": {"full"}, "state": {"installed"}})
    assert not matches(view, {"cat": {"image"}})
    assert not matches(view, {"tier": {"ram"}})
    assert not matches(view, {"state": {"available"}})


# -- the window --------------------------------------------------------------------------------------------
@pytest.fixture
def window(qapp, keyring_backend):
    from arnold.core.credentials import CredentialStore as Creds
    from arnold.services import Services
    from arnold.ui import theme
    from arnold.ui.main_window import MainWindow

    theme.apply(qapp)
    services = Services(credentials=Creds(backend=keyring_backend))
    services.start(scan_cache=False)
    services.hardware = HardwareInfo("cpu", 16, 32768, 24000, [GpuInfo("NVIDIA GeForce RTX 4070 Ti", 12282, 11000)])
    for i, (name, size) in enumerate([("Qwen3-14B-Q4_K_M.gguf", 9 * GB),
                                      ("Qwen2.5-Coder-32B-Instruct-Q4_K_M.gguf", 20 * GB)]):
        key = f"org/r{i}@{'a' * 40}:{name}"
        services.registry._entries[key] = {"key": key, "repo_id": f"org/r{i}", "filename": name, "path": name,
                                           "size": size, "parameters": None, "quant": "Q4_K_M",
                                           "architecture": "qwen3", "has_chat_template": True,
                                           "added": f"2026-12-2{i}"}
    services.registry.changed.emit()
    services.hardware_changed.emit()
    win = MainWindow(services)
    win.resize(1360, 820)
    win.show()
    pump(qapp, 0.1)
    yield win, services
    win.close()
    pump(qapp, 0.1)


def test_web_search_is_off_at_every_start_and_the_header_switch_drives_it(qapp, window):
    win, services = window
    assert services.web_search is False and not win.header.web.isChecked()
    seen = []
    services.web_search_changed.connect(seen.append)
    win.header.web.click()
    assert services.web_search is True and seen == [True] and win.header.web.isChecked()
    services.set_web_search(False)                                  # e.g. from the chat: the header follows
    assert not win.header.web.isChecked() and seen == [True, False]
    assert services.chat._search_mode() == "off"


def test_clicking_anywhere_on_a_model_tile_opens_more_info(qapp, window):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    win, _services = window
    win.show_page("models")
    pump(qapp, 0.1)
    deck = win.models.library_view.deck
    tile = deck.cards[0]
    QTest.mouseClick(deck.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, deck.rect_of(0).center().toPoint())
    pump(qapp, 0.3)
    assert win.models.stack.currentWidget() is win.models.detail
    assert win.models.detail.model["key"] == tile.view["model"]["key"]
    win.models.detail.btn_back.click()
    pump(qapp, 0.1)
    assert win.models.stack.currentWidget() is not win.models.detail


def test_the_filter_popover_changes_nothing_until_apply(qapp, window):
    win, _services = window
    win.show_page("models")
    pump(qapp, 0.1)
    lib = win.models.library_view
    lib.btn_filter.click()
    pump(qapp, 0.1)
    pop = lib.popover
    assert pop.isVisible()
    next(c for c in pop.checks if c.group == "cat" and c.value == "coder").set_checked(True)
    assert len(lib.rows) == 2                                       # not applied yet
    pop.close()                                                     # Cancel
    assert len(lib.rows) == 2
    lib.btn_filter.click()
    pump(qapp, 0.1)
    assert not any(c.checked for c in pop.checks)                   # the popover reopens with the filters
    next(c for c in pop.checks if c.group == "tier" and c.value == "full").set_checked(True)
    pop._apply()
    pump(qapp, 0.05)
    assert [r.view["name"] for r in lib.rows] == ["Qwen3-14B-Q4_K_M"]
    lib.chips.removed.emit("tier", "full")
    assert len(lib.rows) == 2 and not lib.chips.isVisibleTo(lib)


def test_the_showcase_stores_picks_for_this_hardware(qapp, window):
    win, services = window
    sc = services.showcase
    sc._seq = 41
    sc.busy = True
    pick = {"id": "Qwen/Qwen3-8B-GGUF", "file": "Qwen3-8B-Q4_K_M.gguf", "file_size": 5 * GB,
            "category": "conversational", "rank": 0, "license": "apache-2.0", "tags": ["chat"]}
    sc._done(41, {"ok": True, "items": [pick, {"id": "no-file"}]})
    assert not sc.busy and sc.error == "" and [i["id"] for i in sc.items] == ["Qwen/Qwen3-8B-GGUF"]
    assert not sc.stale()
    sc._done(7, {"ok": False, "message": "late"})                   # an old request is ignored
    assert sc.error == ""
    win.show_page("models")
    win.models.open_showcase()
    pump(qapp, 0.3)
    page = win.models.showcase_page
    assert win.models.stack.currentWidget() is page
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLabel

    from arnold.ui.model_showcase import SpotlightCard

    cards = [c for c in page.findChildren(SpotlightCard) if c.isVisibleTo(page)]
    assert [c.item["id"] for c in cards] == ["Qwen/Qwen3-8B-GGUF"]
    texts = " ".join(lab.text() for lab in cards[0].findChildren(QLabel))
    assert "Permissive licence (apache-2.0)" in texts and "following instructions in chat" in texts.lower()
    QTest.mouseClick(cards[0], Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(30, 30))
    pump(qapp, 0.2)
    assert win.models.stack.currentWidget() is win.models.detail
    assert win.models.detail.model["id"] == "Qwen/Qwen3-8B-GGUF"


def test_the_overview_zooms_pans_and_collapses_to_badges(qapp, window):
    from PySide6.QtCore import QPointF

    win, _services = window
    win.show_page("overview")
    pump(qapp, 0.1)
    canvas = win.overview.canvas

    def settle():
        assert wait_until(qapp, lambda: canvas.zoom == canvas._zoom_to and canvas.pan == canvas._pan_to, 5)

    canvas.resize(1100, 640)
    pump(qapp, 0.05)
    canvas.reset_view()
    settle()
    assert not canvas.compact()
    node = next(n for n in canvas.nodes if n.id == "motor")
    world_pt = canvas.node_rect(node).center()
    canvas.zoom_by(0.5)                                             # below the LOD threshold: icon badges
    settle()
    assert canvas.zoom == pytest.approx(0.5, abs=0.01) and canvas.compact()
    assert win.overview.zoom_label.text() == "50%"
    screen = canvas.to_screen(canvas.node_rect(node).center())
    assert canvas.hit(screen) == "motor"
    back = canvas.to_world(screen)
    assert abs(back.x() - canvas.node_rect(node).center().x()) < 0.5
    anchor = QPointF(200, 150)
    before = canvas.to_world(anchor)
    canvas.zoom_by(1.6, anchor)                                     # the point under the cursor stays put
    settle()
    after = canvas.to_world(anchor)
    assert abs(before.x() - after.x()) < 1.0 and abs(before.y() - after.y()) < 1.0
    canvas.zoom_by(100)
    settle()
    assert canvas.zoom <= 2.2 + 1e-6
    canvas.reset_view()
    settle()
    assert canvas.zoom == pytest.approx(1.0, abs=0.01) and canvas.to_screen(world_pt) == world_pt
    canvas.resize(700, 600)                                         # narrow: badges at any zoom
    assert canvas.width() == 700 and canvas.zoom == pytest.approx(1.0) and canvas.compact()


def test_the_inspector_is_frosted_glass_over_the_graph(qapp, window):
    win, _services = window
    win.show_page("overview")
    pump(qapp, 0.1)
    win.overview.inspect("motor")
    pump(qapp, 0.6)
    drawer = win.overview.inspector
    assert drawer.is_open
    glass = drawer.frost
    assert glass.image is not None and not glass.image.isNull()
    assert glass.tint.alpha() == 184 and glass.tint.name() == "#0d121c"


def test_the_glass_moves_with_the_graph_in_the_same_frame(qapp, window):
    """It was grabbed again 15 times a second and trailed behind the graph while the user dragged it."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QColor, QPainter
    from PySide6.QtTest import QTest

    from arnold.ui import overview_page as O

    win, _services = window
    win.show_page("overview")
    pump(qapp, 0.1)
    win.overview.inspect("motor")
    pump(qapp, 0.6)
    canvas, glass = win.overview.canvas, win.overview.inspector.frost
    canvas._timer.stop()                                            # only the drag paints
    wait_until(qapp, lambda: win.overview.inspector.rest.resting, 5)
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=QPoint(30, canvas.height() - 30))      # the hand on the graph
    assert not win.overview.inspector.rest.resting

    def light(at_right: bool) -> float:                             # how bright the glass is with a lamp behind it
        x = canvas.width() - 200 if at_right else 60
        grid = canvas._paint_grid()
        p = QPainter(grid)
        p.fillRect(x - 90, 100, 180, 400, QColor("#ffffff"))
        p.end()
        canvas._grid = grid
        canvas.pan = canvas._pan_to = QPointF(1.0 if at_right else 2.0, 0.0)
        canvas.update()
        qapp.processEvents()                                        # one pass: the graph and its glass
        img = glass.image
        return sum(img.pixelColor(img.width() // 2, y).lightness() for y in range(20, img.height() // 2, 5))

    dark, lit = light(False), light(True)
    assert lit > dark * 3 and light(False) == pytest.approx(dark, rel=0.05)
    assert O.TopologyCanvas is type(canvas)
    pump(qapp, 0.8)
    assert not win.overview.inspector.rest.resting                  # held still, but held
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=QPoint(30, canvas.height() - 30))
    assert wait_until(qapp, lambda: win.overview.inspector.rest.resting, 5)


def test_glass_at_rest_covers_the_page_and_still_looks_the_same(qapp):
    """Live numbers on the panel painted the page under it, its blur and the panel 30 times a second."""
    from PySide6.QtGui import QColor, QPainter
    from PySide6.QtWidgets import QWidget

    from arnold.ui.kit import FrostedDrawer

    class Page(QWidget):
        painted = 0

        def paintEvent(self, _e):  # noqa: N802
            self.painted += 1
            p = QPainter(self)
            for i in range(12):
                p.fillRect(i * 80, 0, 40, 600, QColor("#3c86b4"))

    host = Page()
    host.resize(900, 600)
    drawer = FrostedDrawer(host, width=400, backdrop=False)
    host.show()
    drawer.open_drawer()
    assert wait_until(qapp, lambda: drawer.rest.resting, 5)
    drawer.rest._timer.stop()                                       # no look underneath during this test
    host.painted = 0
    drawer.update()
    qapp.processEvents()
    assert host.painted == 0
    at_rest = host.backingStore().paintDevice().copy()
    drawer.rest.wake()
    qapp.processEvents()
    assert host.painted >= 1 and not drawer.rest.resting
    live = host.backingStore().paintDevice().copy()
    far = max(abs(at_rest.pixelColor(x, y).lightness() - live.pixelColor(x, y).lightness())
              for x in range(480, 900, 7) for y in range(4, 600, 11))
    assert far <= 2
    drawer.close_drawer()
    assert wait_until(qapp, lambda: not drawer.isVisible(), 5) and not drawer.rest._timer.isActive()
    host.close()
    host.deleteLater()


def test_the_map_at_rest_paints_only_what_moves(qapp, window, monkeypatch):
    """It painted everything 30 times a second: a third of a core while nobody did anything."""
    from arnold.ui import motion

    win, _services = window
    win.show_page("overview", animated=False)
    canvas = win.overview.canvas
    pump(qapp, 0.3)
    canvas._timer.stop()
    now = {"t": motion.clock()}
    monkeypatch.setattr(motion, "clock", lambda: now["t"])
    canvas.nodes[0].state = canvas.nodes[1].state = "ok"
    canvas.update()
    qapp.processEvents()
    canvas._tick()                                                  # the route as it is drawn
    qapp.processEvents()
    for _ in range(25):
        now["t"] += 0.05
        canvas._tick()
        part = canvas._alive.boundingRect()
        qapp.processEvents()
    area = sum(r.width() * r.height() for r in canvas._alive)
    assert canvas._pulses(canvas.nodes[0], canvas._now) and area < 0.12 * canvas.width() * canvas.height(), part

    def picture():
        return win.backingStore().paintDevice().copy(canvas.mapTo(win, canvas.rect().topLeft()).x(),
                                                     canvas.mapTo(win, canvas.rect().topLeft()).y(), canvas.width(),
                                                     canvas.height())

    pieces = picture()
    canvas.update()
    qapp.processEvents()
    whole = picture()
    off = [(x, y) for x in range(canvas.width()) for y in range(canvas.height())
           if abs((pieces.pixel(x, y) & 255) - (whole.pixel(x, y) & 255)) > 3]
    assert not off, (len(off), off[0], off[-1])                     # no trail, no missing dot


def test_a_small_repaint_keeps_the_last_frost(qapp):
    """A button under the pointer repaints a corner of the panel: the panel's own pixels must not be blurred into it."""
    from PySide6.QtWidgets import QWidget

    from arnold.ui.kit import FrostedDrawer

    host = QWidget()
    host.resize(900, 600)
    drawer = FrostedDrawer(host, width=400, backdrop=False)
    host.show()
    drawer.open_drawer()
    pump(qapp, 0.6)
    before = drawer.frost.image
    assert before is not None
    drawer.update(10, 10, 30, 30)
    qapp.processEvents()
    assert drawer.frost.image is before
    drawer.rest.wake()
    host.update()
    qapp.processEvents()
    assert drawer.frost.image is not before
    host.close()
    host.deleteLater()


def test_the_showcase_result_survives_the_real_helper_process(qapp, monkeypatch):
    """0.06 shipped with the request filter dropping the "showcase" event: every real check ended in
    "The Hugging Face helper stopped without a result". Run the real request path against a fake helper."""
    import sys
    from pathlib import Path

    from arnold.models import hub_client

    fakes = Path(__file__).parent / "fakes"
    monkeypatch.setattr(hub_client, "helper_argv",
                        lambda *args: (sys.executable, ["-I", str(fakes / "fake_hub_helper.py"), *args]))
    hub = hub_client.HubClient()
    got = []
    hub.showcase_finished.connect(lambda seq, payload: got.append(payload))
    hub.showcase(12282, 32768, 8192)
    assert wait_until(qapp, lambda: bool(got), 20)
    assert got[0]["ok"] and got[0]["items"][0]["id"] == "owner/pick-GGUF"
