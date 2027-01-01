"""The 0.05 overhaul: shared hardware-fit engine, Overview topology, Models list and drawer, quick
check, chat debug export and regenerate, floating chat, and notices that deep-link to the fix."""
from __future__ import annotations

import json
import math
import re

import pytest

from arnold.core.hardware import GpuInfo, HardwareInfo
from arnold.models import bench, fit
from helpers import pump

GB = 10**9
HW_4070TI = {"vram_mb": 12282, "ram_mb": 32768, "ram_free_mb": 24000, "gpu": "NVIDIA GeForce RTX 4070 Ti"}


# -- the fit engine (pure) ------------------------------------------------------------------------------
@pytest.mark.parametrize("size_gb, tier", [(9.0, "full"), (11.5, "ram"), (19.0, "slow"), (120.0, "beyond")])
def test_tiers_follow_gpu_memory_then_system_ram(size_gb, tier):
    assert fit.model_compatibility({"size": int(size_gb * GB)}, HW_4070TI)["tier"] == tier


def test_a_hub_pick_that_fits_is_recommended_but_a_pick_that_spills_is_not():
    assert fit.model_compatibility({"size": 9 * GB}, HW_4070TI, recommended=True)["tier"] == "recommended"
    assert fit.model_compatibility({"size": 19 * GB}, HW_4070TI, recommended=True)["tier"] == "slow"


def test_unknown_size_or_hardware_gives_no_verdict_and_every_tier_has_its_colour():
    assert fit.model_compatibility({}, HW_4070TI)["tier"] == "unknown"
    assert fit.model_compatibility({"size": GB}, None)["tier"] == "unknown"
    colours = {t: fit.TIERS[t][1] for t in fit.TIER_ORDER}
    assert colours["recommended"] == "#8FD3F4" and colours["full"] == "#5FD39A" and colours["ram"] == "#E3B26A"
    assert colours["slow"] == "#E98A55" and colours["beyond"] == "#FF8F8F" and len(set(colours.values())) == len(colours)


def test_the_profile_splits_the_model_between_vram_and_ram():
    v = fit.model_compatibility({"size": 13 * GB}, HW_4070TI)
    assert 0 < v["gpu_share"] < 1 and v["ram_gb"] > 0
    assert math.isclose(v["vram_gb"] + v["ram_gb"], v["need_gb"], rel_tol=1e-6)
    full = fit.model_compatibility({"size": 5 * GB}, HW_4070TI)
    assert full["gpu_share"] == 1.0 and full["ram_gb"] == 0.0


def test_parameters_and_quantization_stand_in_for_a_missing_file_size():
    small = fit.weights_bytes({"parameters": 14_000_000_000, "quant": "Q4_K_M"})
    big = fit.weights_bytes({"parameters": 14_000_000_000, "quant": "Q8_0"})
    assert 7 * GB < small < 10 * GB and big > small * 1.6


def test_without_a_gpu_models_run_from_ram():
    hw = HardwareInfo("cpu", 8, 16384, 12000, [])
    assert fit.model_compatibility({"size": 2 * GB}, hw)["tier"] == "ram"
    assert fit.model_compatibility({"size": 7 * GB}, hw)["tier"] == "slow"
    assert fit.model_compatibility({"size": 40 * GB}, hw)["tier"] == "beyond"


def test_speed_estimates_only_for_known_gpus_and_spilling_is_slower():
    full = fit.estimate_speed({"size": 9 * GB}, HW_4070TI)
    spill = fit.estimate_speed({"size": 19 * GB}, HW_4070TI)
    assert full and 20 < full < 60
    assert spill and spill < full / 3
    assert fit.estimate_speed({"size": 9 * GB}, dict(HW_4070TI, gpu="Mystery GPU 9000")) is None
    assert fit.gpu_bandwidth("NVIDIA GeForce RTX 4070 Ti SUPER") == 672      # the longest name wins


@pytest.mark.parametrize("model, cat", [
    ({"filename": "Qwen2.5-Coder-14B-Instruct-Q4_K_M.gguf"}, "coder"),
    ({"filename": "Qwen2-VL-7B.gguf", "architecture": "qwen2vl"}, "multimodal"),
    ({"id": "NousResearch/Hermes-3-Llama-3.1-8B-GGUF"}, "agentic"),
    ({"id": "city96/FLUX.1-dev-gguf", "pipeline_tag": "text-to-image"}, "image"),
    ({"filename": "Qwen3-14B-Q4_K_M.gguf"}, "conversational"),
])
def test_categories_come_from_metadata_and_names(model, cat):
    assert fit.category(model) == cat


def test_an_abliterated_variant_is_paired_with_its_standard_model_both_ways():
    std = {"key": "a", "filename": "Qwen3-14B-Q4_K_M.gguf"}
    abl = {"key": "b", "filename": "Huihui-Qwen3-14B-abliterated.Q4_K_M.gguf"}
    other = {"key": "c", "filename": "Llama-3.1-8B-abliterated.Q4_K_M.gguf"}
    entries = [std, abl, other]
    assert fit.family_of(std) == fit.family_of(abl) == "qwen3-14b"
    assert fit.abliterated_pair(std, entries)["key"] == "b"
    assert fit.abliterated_pair(abl, entries)["key"] == "a"
    assert fit.abliterated_pair({"key": "d", "filename": "Gemma-3-12B.gguf"}, entries) is None


def test_measured_records_are_kept_per_model():
    records = fit.upsert([], {"key": "m", "tok_s": 10})
    records = fit.upsert(records, {"key": "m", "tok_s": 12})
    assert len(records) == 1 and fit.measured(records, "m")["tok_s"] == 12


# -- the quick check ----------------------------------------------------------------------------------
def test_answers_are_checked_on_the_final_line_without_thinking():
    assert bench.is_right(r"\b391\b", "<think>17*23... maybe 400</think>\n391")
    assert not bench.is_right(r"\b391\b", "I think it is 400")
    assert bench.is_right(r"\bbob\b", "Bob.")
    scores = bench.score([("math", True), ("math", False), ("coding", True), ("logic", True)])
    assert scores == {"math": 50, "coding": 100, "logic": 100, "score": 83}
    assert len(bench.QUESTIONS) == 12 and {a for a, _q, _p in bench.QUESTIONS} == set(bench.AREAS)


# -- the window ---------------------------------------------------------------------------------------
@pytest.fixture
def window(qapp, keyring_backend):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services
    from arnold.ui import theme
    from arnold.ui.main_window import MainWindow

    theme.apply(qapp)
    services = Services(credentials=CredentialStore(backend=keyring_backend))
    services.start(scan_cache=False)
    services.hardware = HardwareInfo("cpu", 16, 32768, 24000, [GpuInfo("NVIDIA GeForce RTX 4070 Ti", 12282, 11000)])
    for i, (name, size) in enumerate([("Qwen3-14B-Q4_K_M.gguf", 9 * GB),
                                      ("Huihui-Qwen3-14B-abliterated.Q4_K_M.gguf", 9 * GB),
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


def test_quick_check_refuses_without_a_loaded_local_model(qapp, window):
    _win, services = window
    ok, message = services.bench.start()
    assert not ok and "Load the model first" in message and not services.bench.running


def test_overview_is_first_in_the_rail_and_shows_every_real_subsystem(qapp, window):
    from arnold.ui.main_window import NAV

    win, services = window
    assert NAV[0][0] == "overview"
    win.show_page("overview")
    pump(qapp, 0.05)
    ids = {n.id for n in win.overview.canvas.nodes}
    assert ids == {"visual", "auditory", "motor", "hippocampus", "meaning", "brainstem", "prefrontal", "cortex", "record", "knowledge"}
    by_id = {n.id: n for n in win.overview.canvas.nodes}
    assert by_id["auditory"].state in ("off", "warn")              # no voice runtime in tests: never "ok"
    assert re.search(r"^\d+ memor(y|ies) \u00b7 \d+ events?$", by_id["hippocampus"].status)   # 0.53: "1 event"
    assert win.overview.canvas.core["title"] == "Reasoning off"


def test_links_end_on_the_core_rim_and_follow_a_dragged_node(qapp, window):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from arnold.ui import overview_page
    from arnold.ui.overview_page import CORE_R

    win, services = window
    win.show_page("overview")
    pump(qapp, 0.05)
    canvas = win.overview.canvas
    node = next(n for n in canvas.nodes if n.id == "motor")
    c = canvas.center()
    end = canvas.link_path(node).pointAtPercent(1.0)
    assert math.isclose(math.hypot(end.x() - c.x(), end.y() - c.y()), CORE_R + 6, abs_tol=0.5)
    before = canvas.link_path(node).pointAtPercent(0.0)
    start = canvas.node_rect(node).center().toPoint()
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    QTest.mouseMove(canvas, start + QPoint(-60, 40))
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start + QPoint(-60, 40))
    assert canvas.link_path(node).pointAtPercent(0.0) != before
    saved = services.config.get("overview.layout")
    assert any(d["id"] == "motor" for d in saved) and not win.overview.inspector.is_open   # a drag is not a click
    win.overview.reset_layout()
    assert services.config.get("overview.layout") == []
    assert next(n for n in canvas.nodes if n.id == "motor").pos == overview_page.DEFAULT_POS["motor"]


def test_clicking_a_node_opens_the_inspector_and_its_action_deep_links(qapp, window):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton

    win, _services = window
    win.show_page("overview")
    pump(qapp, 0.05)
    canvas = win.overview.canvas
    node = next(n for n in canvas.nodes if n.id == "auditory")
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     canvas.node_rect(node).center().toPoint())
    pump(qapp, 0.4)
    assert win.overview.inspector.is_open and canvas.selected == "auditory"
    fix = next(b for b in win.overview.inspector.findChildren(QPushButton) if b.text().startswith("Fix in Settings"))
    fix.click()
    pump(qapp, 0.05)
    assert win.stack.currentWidget() is win.settings
    assert win.settings._anchors["voice"][1].property("attention") == "true"


def test_a_voice_problem_raises_a_toast_that_opens_the_setting(qapp, window):
    win, services = window
    win.show_page("models")
    services.speech.voice_error.emit("The voice is off")
    pump(qapp, 0.4)
    notice = services.notices.items()[0]
    assert notice.target["section"] == "Voice & appearance"
    assert win.toast.isVisible() and win.toast.button.text() == "Fix in Settings →"
    win.toast.button.click()
    pump(qapp, 0.05)
    box = win.settings._anchors["voice"][1]
    assert win.stack.currentWidget() is win.settings and "Needs adjustment" in box.title()
    assert win.settings.stack.currentWidget().isAncestorOf(box)


def test_the_bell_shows_the_action_of_a_notice_with_a_target(qapp, window):
    from PySide6.QtWidgets import QPushButton

    win, services = window
    services.chat.send("hello")                    # reasoning is off: a notice that points at Reasoning
    pump(qapp, 0.05)
    win.header.bell.click()
    pump(qapp, 0.1)
    go = [b for b in win.notices_panel.body.findChildren(QPushButton) if b.text() == "Configure →"]
    assert go
    go[0].click()
    pump(qapp, 0.05)
    assert win.stack.currentWidget() is win.settings
    assert win.settings._anchors["reasoning"][1].property("attention") == "true"


def test_models_lists_installed_models_with_their_verdict_and_filters(qapp, window):
    win, _services = window
    win.show_page("models")
    pump(qapp, 0.1)
    lib = win.models.library_view
    tiers = {r.view["name"]: r.view["verdict"]["tier"] for r in lib.rows}
    assert tiers["Qwen3-14B-Q4_K_M"] == "full" and tiers["Qwen2.5-Coder-32B-Instruct-Q4_K_M"] == "slow"
    lib.set_filters({"cat": {"coder"}})
    assert [r.view["name"] for r in lib.rows] == ["Qwen2.5-Coder-32B-Instruct-Q4_K_M"]
    assert lib.btn_filter.text().strip() == "Filter (1)" and lib.chips.isVisibleTo(lib)
    lib.chips.reset.emit()
    lib.search.setText("abliterated")
    assert [r.view["name"] for r in lib.rows] == ["Huihui-Qwen3-14B-abliterated.Q4_K_M"]


def test_more_info_opens_the_page_with_real_or_labelled_figures(qapp, window):
    from PySide6.QtWidgets import QLabel

    from arnold.ui.model_detail import Switch

    win, services = window
    key = f"org/r0@{'a' * 40}:Qwen3-14B-Q4_K_M.gguf"
    assert not win.models.open_model("org/missing@x:nothing.gguf")
    win._open_model_info(key)                                     # Overview's "More info →"
    pump(qapp, 0.5)
    drawer = win.models.detail
    texts = " ".join(lab.text() for lab in drawer.findChildren(QLabel))
    assert win.models.stack.currentWidget() is drawer
    assert "Estimated from GPU memory bandwidth" in texts and "Not checked yet" in texts
    switch = drawer.findChildren(Switch)[0]
    assert switch.isEnabled() and not switch.isChecked()          # the abliterated twin is installed
    services.config.set("models.bench", [{"key": key, "math": 100, "coding": 75, "logic": 50, "score": 75,
                                          "right": 9, "total": 12, "tok_s": 38.5, "date": "2026-12-23"}])
    pump(qapp, 0.05)
    texts = " ".join(lab.text() for lab in drawer.findChildren(QLabel))
    assert "Measured by Arnold's quick check" in texts and "Logic 50 • Math 100 • Code 75" in texts


def test_regenerate_takes_out_the_latest_exchange_only(qapp, window):
    _win, services = window
    chat = services.chat
    conv = chat.conversation
    conv.add("user", "first")
    old = conv.add("assistant", "one", status="ok")
    conv.add("user", "second")
    last = conv.add("assistant", "two", status="ok")
    assert chat.prepare_regenerate(old["id"]) == ""                 # not the latest reply
    assert chat.prepare_regenerate(last["id"]) == "second"
    assert [m["content"] for m in conv.messages] == ["first", "one"]


def test_the_debug_copy_has_a_json_header_and_every_message(qapp, window):
    from arnold.core import about
    from arnold.core.debuglog import conversation_debug

    _win, services = window
    conv = services.chat.conversation
    conv.add("user", "why is the sky blue?")
    conv.add("assistant", "Rayleigh scattering.", status="ok", tokens_per_s=40.2, backend="local")
    text = conv and conversation_debug(services, conv)
    head = json.loads(text.split("```json\n", 1)[1].split("\n```", 1)[0])
    assert head["arnold"] == about.version_label() and head["core"]["mode"] == "disabled"
    assert "RTX 4070 Ti" in head["hardware"] and set(head["auxiliary"]) >= {"decision", "voice", "browser"}
    assert "why is the sky blue?" in text and "40.2 tok/s" in text


def test_the_floating_chat_lives_on_every_page_but_home(qapp, window):
    win, _services = window
    win.show_page("home", animated=False)
    pump(qapp, 0.05)
    assert not win.bubble.isVisible()
    win.show_page("models", animated=False)
    pump(qapp, 0.05)
    assert win.bubble.isVisible()
    win.bubble.click()
    pump(qapp, 0.6)
    assert win.float_chat.isVisible() and win.float_chat.is_open
    win.float_chat.btn_home.click()
    pump(qapp, 0.6)
    assert win.stack.currentWidget() is win.home and not win.float_chat.is_open


def test_the_popover_spring_overshoots_a_little_and_settles():
    from arnold.ui.floating_chat import spring_step

    x, v, peak = 0.0, 0.0, 0.0
    for _ in range(2000):
        x, v = spring_step(x, v, 1.0, 0.001)
        peak = max(peak, x)
    assert 1.0 < peak < 1.15 and abs(x - 1.0) < 1e-3


def test_new_config_lists_survive_a_reload(tmp_path):
    from arnold.core.config import ConfigStore

    cfg = ConfigStore(tmp_path / "config.json")
    cfg.set("models.bench", [{"key": "k", "score": 80}])
    cfg.set("overview.layout", [{"id": "motor", "x": 0.7, "y": 0.4}])
    again = ConfigStore(tmp_path / "config.json")
    assert again.get("models.bench")[0]["score"] == 80 and again.get("overview.layout")[0]["id"] == "motor"


def test_delayed_clean_ups_die_with_the_window(qapp, keyring_backend, monkeypatch):
    # "clear the voice error in 6 s" was a timer owned by nobody: with the window gone it still ran and
    # touched the deleted header (found once the suite started deleting its closed windows)
    import shiboken6
    from PySide6.QtCore import QTimer

    from arnold.core.credentials import CredentialStore
    from arnold.services import Services
    from arnold.ui import activity
    from arnold.ui.main_window import MainWindow
    from helpers import flush_deletes, pump

    services = Services(credentials=CredentialStore(backend=keyring_backend))
    services.start(scan_cache=False)
    win = MainWindow(services)
    win.show()
    pump(qapp, 0.1)
    real = QTimer.singleShot
    soon = lambda msec, *rest: real(min(msec, 30), *rest)       # noqa: E731 - the same timer, 30 ms
    monkeypatch.setattr(activity.QTimer, "singleShot", soon)
    win.activity._on_voice_error("The microphone is not available")
    assert win.header.activity.text() == "The microphone is not available"
    win.close()
    header = win.header
    win.deleteLater()
    flush_deletes()
    assert not shiboken6.isValid(header)
    pump(qapp, 0.1)                     # the timer's moment passes: nothing runs on the deleted header
