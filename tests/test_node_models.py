"""The Overview's model drop-downs (0.51): the CORE and the Conversational Cortex list the models they can run,
at the top of their inspector and on the node itself, and a pick switches the model."""
from __future__ import annotations

import pytest

from helpers import pump

QWEN = {"key": "Qwen/Qwen2.5-1.5B-Instruct-GGUF@" + "a" * 40 + ":qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "repo_id": "Qwen/Qwen2.5-1.5B-Instruct-GGUF", "filename": "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "path": "qwen2.5-1.5b-instruct-q4_k_m.gguf", "size": 1_100_000_000, "parameters": 1.5e9,
        "quant": "Q4_K_M", "architecture": "qwen2", "has_chat_template": True, "added": "2026-12-24"}
BIG = {"key": "unsloth/Qwen3.6-27B-GGUF@" + "b" * 40 + ":Qwen3.6-27B-Q4_K_M.gguf",
       "repo_id": "unsloth/Qwen3.6-27B-GGUF", "filename": "Qwen3.6-27B-Q4_K_M.gguf",
       "path": "Qwen3.6-27B-Q4_K_M.gguf", "size": 16_000_000_000, "parameters": 27e9,
       "quant": "Q4_K_M", "architecture": "qwen3", "has_chat_template": True, "added": "2026-12-25"}
GONE = dict(BIG, key="gone@" + "c" * 40 + ":gone.gguf", filename="gone.gguf", path="gone.gguf", missing=True)
PROFILE = {"id": "p1", "name": "Lab server", "base_url": "http://127.0.0.1:8080/v1", "model": "local-27b"}


@pytest.fixture
def services(qapp, keyring_backend):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services

    s = Services(credentials=CredentialStore(backend=keyring_backend))
    for e in (QWEN, BIG, GONE):
        s.registry._entries[e["key"]] = dict(e)
    yield s
    s.cortex.server._set_state("stopped")
    s.shutdown()
    pump(qapp, 0.1)


# -- the lists ----------------------------------------------------------------------------------------------
def test_the_core_lists_what_the_chat_selector_lists(services):
    from arnold.models import choices

    services.config.upsert_api_profile(dict(PROFILE))
    services.config.set("reasoning.mode", "local")
    services.config.set("reasoning.local.model_key", BIG["key"])
    items = choices.core_choices(services.config, services.registry)
    assert [(c.kind, c.ident) for c in items] == [("off", ""), ("local", BIG["key"]), ("local", QWEN["key"]),
                                                   ("api", "p1")]          # the missing file is left out
    assert [c.label for c in items] == ["Disabled (no model)", "Local · Qwen3.6-27B-Q4_K_M",
                                        "Local · qwen2.5-1.5b-instruct-q4_k_m", "API · Lab server (local-27b)"]
    assert [c.current for c in items] == [False, True, False, False]
    services.config.set("reasoning.active_api_profile", "p1")
    services.config.set("reasoning.mode", "api")
    assert [c.current for c in choices.core_choices(services.config, services.registry)] == [False, False, False,
                                                                                              True]


def test_the_cortex_lists_automatic_and_the_small_chat_models_only(services):
    from arnold.models import choices

    items = choices.cortex_choices(services.config, services.registry)
    assert [(c.kind, c.ident, c.current) for c in items] == [("auto", "", True), ("local", QWEN["key"], False)]
    assert items[0].label.startswith("Automatic") and items[1].label == "qwen2.5-1.5b-instruct-q4_k_m"
    services.config.set("cortex.model", QWEN["key"])
    assert [c.current for c in choices.cortex_choices(services.config, services.registry)] == [False, True]


def test_only_the_core_and_the_cortex_have_a_list(services):
    from arnold.models import choices

    assert choices.node_choices(services, "core") and choices.node_choices(services, "cortex")
    for other in ("visual", "auditory", "motor", "hippocampus", "brainstem", "prefrontal"):
        assert choices.node_choices(services, other) == []


def test_the_cortex_node_names_the_pick_when_nothing_is_loaded(services):
    from arnold.ui import overview_page as O

    node = {n.id: n for n in O.subsystems(services)}["cortex"]
    assert node.model == "Automatic" and dict(node.facts)["Model"] == "not loaded (Automatic)"
    services.config.set("cortex.enabled", False)
    services.config.set("cortex.model", QWEN["key"])
    node = {n.id: n for n in O.subsystems(services)}["cortex"]
    assert node.model == "qwen2.5-1.5b-instruct-q4_k_m"
    assert dict(node.facts)["Model"] == "not loaded (qwen2.5-1.5b-instruct-q4_k_m)"


# -- a pick ---------------------------------------------------------------------------------------------------
def test_a_core_pick_loads_the_model_or_switches_to_the_profile(services, monkeypatch):
    from arnold.models import choices

    loads = []
    monkeypatch.setattr(services, "load_local_model", lambda key: loads.append(key) or (True, "Loading…"))
    services.config.upsert_api_profile(dict(PROFILE))
    assert choices.choose(services, "core", choices.Choice("local", BIG["key"], "")) == (True, "Loading…")
    assert loads == [BIG["key"]]
    assert choices.choose(services, "core", choices.Choice("api", "p1", ""))[0]
    assert services.config.get("reasoning.mode") == "api"
    assert services.config.get("reasoning.active_api_profile") == "p1"
    assert choices.choose(services, "core", choices.Choice("off", "", ""))[0]
    assert services.config.get("reasoning.mode") == "disabled"


def test_a_cortex_pick_sets_its_model_and_turns_it_on(services, monkeypatch):
    from arnold.models import choices

    calls = []
    monkeypatch.setattr(services.cortex, "start", lambda: calls.append("start") or (True, ""))
    monkeypatch.setattr(services.cortex, "restart", lambda: calls.append("restart"))
    services.config.set("cortex.enabled", False)
    calls.clear()
    assert choices.choose(services, "cortex", choices.Choice("local", QWEN["key"], ""))[0]
    assert services.config.get("cortex.model") == QWEN["key"] and services.config.get("cortex.enabled") is True
    assert calls == ["restart", "start"]
    choices.choose(services, "cortex", choices.Choice("auto", "", ""))
    assert services.config.get("cortex.model") == ""


def test_a_pick_of_a_model_that_is_gone_is_refused(services):
    from arnold.models import choices

    ok, why = choices.choose(services, "cortex", choices.Choice("local", "nope", ""))
    assert not ok and "library" in why
    assert services.config.get("cortex.model") == ""


# -- the inspector: the drop-down at the top ------------------------------------------------------------------
def _combo(page):
    from PySide6.QtWidgets import QComboBox

    found = page.inspector.findChildren(QComboBox)
    return found[0] if found else None


def test_the_cortex_inspector_opens_with_its_models_at_the_top(qapp, services, monkeypatch):
    from arnold.ui.overview_page import OverviewPage

    monkeypatch.setattr(services.cortex, "restart", lambda: None)
    monkeypatch.setattr(services.cortex, "start", lambda: (True, ""))
    page = OverviewPage(services)
    page.inspect("cortex", animate=False)
    combo = _combo(page)
    assert combo is not None and combo.parent() is not None
    assert page.inspector.title_box.indexOf(combo.parentWidget()) >= 0 or \
        page.inspector.title_box.indexOf(combo) >= 0                       # in the header, under the title
    assert [combo.itemText(i) for i in range(combo.count())][1:] == ["qwen2.5-1.5b-instruct-q4_k_m"]
    assert combo.currentIndex() == 0
    combo.activated.emit(1)
    assert services.config.get("cortex.model") == QWEN["key"]
    page.deleteLater()


def test_the_core_inspector_opens_with_its_models_at_the_top(qapp, services, monkeypatch):
    from arnold.ui.overview_page import OverviewPage

    loads = []
    monkeypatch.setattr(services, "load_local_model", lambda key: loads.append(key) or (True, "Loading…"))
    page = OverviewPage(services)
    page.inspect("core", animate=False)
    combo = _combo(page)
    texts = [combo.itemText(i) for i in range(combo.count())]
    assert texts == ["Disabled (no model)", "Local · Qwen3.6-27B-Q4_K_M", "Local · qwen2.5-1.5b-instruct-q4_k_m"]
    combo.activated.emit(1)
    assert loads == [BIG["key"]]
    page.deleteLater()


def test_a_node_without_a_list_has_no_drop_down(qapp, services):
    from arnold.ui.overview_page import OverviewPage

    page = OverviewPage(services)
    page.inspect("hippocampus", animate=False)
    assert _combo(page) is None
    page.deleteLater()


# -- the node itself: its model name opens the same list ----------------------------------------------------
def test_the_model_line_on_the_node_opens_its_list(qapp, services):
    from PySide6.QtCore import QPointF

    from arnold.ui.overview_page import OverviewPage

    page = OverviewPage(services)
    page.resize(1300, 860)
    page.show()
    pump(qapp, 0.2)
    canvas = page.canvas
    assert not canvas.compact()
    node = next(n for n in canvas.nodes if n.id == "cortex")
    assert node.choices
    rect = canvas.picker_rect(node)
    card = canvas.node_rect(node)
    assert rect is not None and card.contains(rect)
    opened, clicked = [], []
    canvas.picker_clicked.connect(lambda nid, _at: opened.append(nid))
    canvas.node_clicked.connect(clicked.append)
    centre = canvas.to_screen(rect.center())
    assert canvas.hit_picker(centre) == "cortex"
    assert canvas.hit_picker(canvas.to_screen(QPointF(card.left() + 30, card.center().y()))) is None
    hippo = next(n for n in canvas.nodes if n.id == "hippocampus")
    assert canvas.picker_rect(hippo) is None
    core = canvas.core_picker_rect()
    assert core is not None and canvas.hit_picker(canvas.to_screen(core.center())) == "core"
    page.hide()
    page.deleteLater()


def test_the_nodes_menu_marks_the_current_model_and_switches(qapp, services, monkeypatch):
    from arnold.ui.overview_page import OverviewPage

    monkeypatch.setattr(services.cortex, "restart", lambda: None)
    monkeypatch.setattr(services.cortex, "start", lambda: (True, ""))
    page = OverviewPage(services)
    menu = page.model_menu("cortex")
    acts = [a for a in menu.actions() if not a.isSeparator()]
    assert [a.text() for a in acts][1:3] == ["qwen2.5-1.5b-instruct-q4_k_m", "Find small models →"]
    assert acts[0].isChecked() and not acts[1].isChecked()
    acts[1].trigger()
    assert services.config.get("cortex.model") == QWEN["key"]
    went = []
    page.navigate.connect(went.append)
    acts[2].trigger()
    assert went == [{"page": "models", "find": "cortex"}]
    assert page.model_menu("hippocampus") is None
    page.deleteLater()
