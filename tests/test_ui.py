"""The real main window, offscreen, on the real Services (fake credential store, empty data
dir and runtimes). Ported from test_ui.py, test_model_library_ui.py, test_hf_listing_ui.py and
test_local_models_workflow.py, which tested the removed single-window implementation."""
from __future__ import annotations

import json
import sys

import pytest

from arnold.core.credentials import CredentialStore
from arnold.models import hub_client
from helpers import FAKES, make_gguf, pump, wait_until

SECRET = "sk-ui-secret-0123456789abcd"


@pytest.fixture
def app_window(qapp, keyring_backend, monkeypatch):
    from arnold.services import Services
    from arnold.ui import theme
    from arnold.ui.main_window import MainWindow

    monkeypatch.setattr(hub_client, "helper_argv",
                        lambda *args: (sys.executable, ["-I", str(FAKES / "fake_hub_helper.py"), *args]))
    theme.apply(qapp)
    services = Services(credentials=CredentialStore(backend=keyring_backend))
    services.start(scan_cache=False)
    window = MainWindow(services)
    window.show()
    pump(qapp, 0.2)
    yield window, services
    window.close()
    pump(qapp, 0.2)


def test_all_pages_build_and_switch(qapp, app_window):
    window, services = app_window
    for name in ("chat", "models", "browser", "settings"):
        window.show_page(name)
        pump(qapp, 0.05)
        assert window.stack.currentWidget() is window.pages[name]
    assert window.status_reasoning.text() == "Reasoning: disabled"
    assert "not installed" in window.status_decision.text()
    for size in ((980, 640), (1920, 1040)):
        window.resize(*size)
        pump(qapp, 0.05)
        assert window.width() >= 980


def test_chat_never_fabricates_a_reply(qapp, app_window):
    window, services = app_window
    chat = window.chat
    assert chat.selector.itemText(0) == "Disabled (no model)" and chat.status.text() == "Disabled"
    chat.input.setPlainText("hello there")
    chat.btn_send.click()
    pump(qapp, 0.2)
    roles = [m["role"] for m in services.chat.conversation.messages]
    assert roles == ["user", "notice"] and "assistant" not in roles
    assert chat.input.toPlainText() == ""


def test_library_models_appear_in_the_selector_with_a_load_button(qapp, app_window, tmp_path):
    window, services = app_window
    model = make_gguf(tmp_path / "Tiny-Q4_K_M.gguf")
    entry = services.registry.add(path=str(model), repo_id="o/r", revision="e" * 40, filename=model.name)
    pump(qapp, 0.1)
    items = [window.chat.selector.itemText(i) for i in range(window.chat.selector.count())]
    assert "Local · Tiny-Q4_K_M" in items
    services.config.set("reasoning.mode", "local")
    services.config.set("reasoning.local.model_key", entry["key"])
    window.show_page("chat")                       # the chat pane opens beside Arnold's stage
    pump(qapp, 0.1)
    assert window.chat.btn_load.isVisible() and "Tiny-Q4_K_M is not loaded" in window.chat.status_detail.text()


def test_discover_shows_real_results_or_an_honest_error(qapp, app_window, monkeypatch):
    window, services = app_window
    window.show_page("models")
    window.models.q.setText("qwen")
    window.models.search()
    assert wait_until(qapp, lambda: len(window.models.tiles) > 0, 20)
    assert window.models.tiles[0].view["model"]["id"] == "owner/qwen-GGUF"
    monkeypatch.setenv("FAKE_HUB_MODE", "garbage")
    window.models.search()
    assert wait_until(qapp, lambda: "Search failed" in window.models.search_status.text(), 20)
    assert window.models.tiles == []
    assert "nothing is shown instead of real results" in window.models.search_status.text()


def test_settings_follow_config_changes_made_elsewhere(qapp, app_window):
    from PySide6.QtWidgets import QCheckBox

    window, services = app_window
    boxes = {b.text(): b for b in window.settings.findChildren(QCheckBox)}
    enable = boxes["Enable the decision model"]
    assert not enable.isChecked()
    services.config.set("decision.enabled", True)
    assert enable.isChecked()
    services.config.set("browser.headless", True)
    assert boxes["Run the browser headless (no window)"].isChecked() and window.browser.headless.isChecked()
    window.browser.headless.setChecked(False)
    assert services.config.get("browser.headless") is False
    assert not boxes["Run the browser headless (no window)"].isChecked()


def test_diagnostics_never_contain_a_key(qapp, app_window):
    window, services = app_window
    profile = services.config.upsert_api_profile({"name": "P", "base_url": "https://api.example.com/v1",
                                                  "model": "m"})
    services.credentials.remember(profile["id"], profile["base_url"], SECRET)
    services.credentials.set_session(profile["id"], profile["base_url"], SECRET)
    window.settings.show_section("Diagnostics")
    pump(qapp, 0.1)
    text = window.settings.diag.toPlainText()
    report = json.loads(text)
    assert SECRET not in text and report["config"]["reasoning"]["api_profiles"][0]["name"] == "P"
    assert report["credential_store"].endswith("FakeKeyring")


def test_closing_the_window_shuts_services_down_once(qapp, app_window):
    window, services = app_window
    calls = []
    original = services.shutdown
    services.shutdown = lambda: calls.append(1) or original()
    window.close()
    window.close()
    pump(qapp, 0.1)
    assert len(calls) == 1


def test_a_repository_with_files_renders_its_download_buttons(qapp, app_window):
    """More info lists the repository's files, each with its verdict and a Download button at its
    natural size; rendering a real listing exercises it (it once crashed on a missing import while no
    test rendered files)."""
    from PySide6.QtWidgets import QPushButton

    window, services = app_window
    window.show_page("models")
    pump(qapp, 0.05)
    window.models.open_details({"id": "org/model-GGUF"}, "Back to Discover")
    page = window.models.detail
    page._repo_seq = 7
    files = [{"path": f"m-{q}.gguf", "name": f"m-{q}.gguf", "size": size, "size_text": "x", "sha256": "",
              "quant": q, "bits": 4.5, "recommended": q == "Q4_K_M"}
             for q, size in (("Q4_K_M", 2_500_000_000), ("Q8_0", 4_300_000_000))]
    page._on_repo(7, {"ok": True, "id": "org/model-GGUF", "repo_id": "org/model-GGUF", "revision": "a" * 40,
                      "architecture": "qwen3", "has_chat_template": True, "files": files, "skipped": {},
                      "total_files": 2, "disclaimer": ""})
    pump(qapp, 0.1)
    assert window.models.stack.currentWidget() is page
    buttons = [b for b in page.findChildren(QPushButton) if "Download" in b.text() and b.isVisible()]
    assert len(buttons) == 2
    for b in buttons:                                   # natural size, not stretched over the row
        assert 0 < b.width() < 220 and b.height() < 60
