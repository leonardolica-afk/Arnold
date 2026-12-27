"""The bicameral mind, stage 2 (0.55): presets. An arrangement of the Overview (where the parts sit, which links
are connected, the Conversational Cortex's model) is saved under a name and loaded again; "Default" restores the
shipped one. A preset never switches the reasoning model: a large load is never a side effect of a menu."""
from __future__ import annotations

import pytest

from helpers import pump


@pytest.fixture
def services(qapp, keyring_backend, monkeypatch):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services

    s = Services(credentials=CredentialStore(backend=keyring_backend))
    monkeypatch.setattr(s.cortex, "start", lambda: (True, ""))
    monkeypatch.setattr(s.cortex, "stop", lambda: None)
    monkeypatch.setattr(s.cortex, "restart", lambda: None)
    yield s
    s.shutdown()
    pump(qapp, 0.1)


@pytest.fixture
def page(qapp, services):
    from arnold.ui.overview_page import OverviewPage

    p = OverviewPage(services)
    yield p
    p.deleteLater()


def _move(page, node_id, x, y):
    node = next(n for n in page.canvas.nodes if n.id == node_id)
    node.pos = (x, y)
    page._save_layout()


def test_a_preset_keeps_the_arrangement_and_brings_it_back(services, page):
    from arnold.ui import overview_page as O

    cfg = services.config
    cfg.set("reasoning.local.model_key", "big-model-key")
    _move(page, "visual", 0.3, 0.3)
    O.set_link(services, "auditory", False)
    cfg.set("cortex.model", "small-model-key")
    assert page.save_preset("  Quiet  ") == (True, "Saved \u201cQuiet\u201d.")
    saved = cfg.get("overview.presets")
    assert [p["name"] for p in saved] == ["Quiet"]
    assert saved[0]["links"]["auditory"] is False and saved[0]["cortex_model"] == "small-model-key"
    assert {"id": "visual", "x": 0.3, "y": 0.3} in saved[0]["layout"]

    _move(page, "visual", 0.6, 0.6)
    O.set_link(services, "auditory", True)
    cfg.set("cortex.model", "")
    assert page.load_preset("Quiet")[0]
    assert cfg.get("voice.output") is False and cfg.get("cortex.model") == "small-model-key"
    assert next(n for n in page.canvas.nodes if n.id == "visual").pos == (0.3, 0.3)
    assert cfg.get("reasoning.local.model_key") == "big-model-key"      # never the reasoning model


def test_a_name_saved_again_replaces_and_a_preset_can_be_deleted(services, page):
    cfg = services.config
    page.save_preset("Work")
    page.save_preset("Night")
    page.save_preset("work")                                            # the same name, any case
    assert [p["name"] for p in cfg.get("overview.presets")] == ["Night", "work"]
    assert page.save_preset("   ")[0] is False
    assert page.save_preset("Default")[0] is False                      # the shipped one keeps its name
    page.delete_preset("Night")
    assert [p["name"] for p in cfg.get("overview.presets")] == ["work"]
    assert page.load_preset("Night")[0] is False


def test_default_restores_the_shipped_arrangement(services, page):
    from arnold.ui import overview_page as O

    cfg = services.config
    _move(page, "cortex", 0.2, 0.2)
    O.set_link(services, "visual", False)
    O.set_link(services, "hippocampus", False)
    O.set_link(services, "prefrontal", True)
    cfg.set("cortex.model", "small-model-key")
    assert page.load_preset("Default")[0]
    assert cfg.get("overview.layout") == [] and cfg.get("visual.mode") == "auto"
    assert cfg.get("memory.recall") is True and services.web_search is False and cfg.get("cortex.model") == ""
    assert next(n for n in page.canvas.nodes if n.id == "cortex").pos == O.DEFAULT_POS["cortex"]


def test_the_presets_menu_lists_them_and_saves_by_name(services, page, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    page.save_preset("Quiet")
    menu = page.presets_menu()
    texts = [a.text() for a in menu.actions() if not a.isSeparator()]
    assert texts[:2] == ["Default", "Quiet"] and "Save as preset\u2026" in texts and "Delete" in texts
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Focus", True)))
    next(a for a in menu.actions() if a.text() == "Save as preset\u2026").trigger()
    assert [p["name"] for p in services.config.get("overview.presets")] == ["Quiet", "Focus"]
    delete = next(a for a in menu.actions() if a.text() == "Delete").menu()
    assert [a.text() for a in delete.actions()] == ["Quiet"]

def test_a_preset_that_turns_the_cortex_on_loads_its_own_model_first(services, page, monkeypatch):
    """0.57: the links were set before the Cortex's model, so a preset connecting the Cortex started the model it had
    before, then restarted it with the preset's."""
    from arnold.ui import overview_page as O

    cfg = services.config
    cfg.set("cortex.model", "small-model-key")
    O.set_link(services, "cortex", True)
    assert page.save_preset("Chatty")
    O.set_link(services, "cortex", False)
    cfg.set("cortex.model", "other-model-key")
    started = []
    monkeypatch.setattr(services.cortex, "start", lambda: started.append(cfg.get("cortex.model")) or (True, ""))
    monkeypatch.setattr(services.cortex, "restart",
                        lambda: started.append(cfg.get("cortex.model")) if cfg.get("cortex.enabled") else None)
    assert page.load_preset("Chatty")[0]
    assert started == ["small-model-key"] and cfg.get("cortex.enabled") is True
