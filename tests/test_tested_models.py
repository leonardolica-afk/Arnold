"""The models tested with Arnold (models/tested.py): the roster of real-model checks, found by file name, and its
pill on a model's tile in Models."""
from __future__ import annotations

import pytest

from arnold.models import tested


@pytest.mark.parametrize("filename,role", [
    ("Muse-Glimmer-1.5-30B-GSQ-RCO-IQ2_XS.gguf", "reasoning"),
    ("Huihui-Qwen3.8-27B-abliterated-Underdog-Saluki-Swift-1.5-IQ2.gguf", "reasoning"),
    ("Qwen3-4B-Instruct-2507-Q4_K_M.gguf", "reasoning"),
    ("qwen2.5-1.5b-instruct-q4_k_m.gguf", "cortex"),
])
def test_the_tested_models_are_found_by_file_name(filename, role):
    entry = tested.tested_for(filename)
    assert entry is not None and entry.role == role
    assert entry.result and entry.version


@pytest.mark.parametrize("filename", ["Muse-Glimmer-1.5-30B-GSQ-RCO-Q4_K.gguf",          # too slow on 12 GB: not adopted
                                      "Llama-3.1-8B-Instruct-Q4_K_M.gguf", ""])
def test_other_files_are_not_called_tested(filename):
    assert tested.tested_for(filename) is None


def test_every_reasoning_model_in_the_roster_passed_the_model_checks():
    for entry in tested.TESTED:
        if entry.role == "reasoning":
            passed, of = entry.checks
            assert of == 21 and passed >= 20, entry


def view(**extra):
    return {"model": {"filename": "Muse-Glimmer-1.5-30B-GSQ-RCO-IQ2_XS.gguf"}, "cat": "chat", "cat_color": "#38BDF8",
            "cat_label": "Chat", "installed": True, "name": "Muse Glimmer 1.5 30B",
            "verdict": {"label": "Fits", "color": "#22C55E", "why": "fits", "tier": "fits"}, "estimated_at": "",
            "active": False, "ready": False, "params": None, "quant": "IQ2_XS", "size": None, "downloads": None,
            "on_disk": True, **extra}


def test_a_tested_model_shows_its_pill_with_the_result(qapp):
    from PySide6.QtWidgets import QLabel

    from arnold.ui.model_detail import ModelTile

    entry = tested.tested_for("Muse-Glimmer-1.5-30B-GSQ-RCO-IQ2_XS.gguf")
    tile = ModelTile(view(tested=entry))
    pills = [w for w in tile.findChildren(QLabel) if w.text() == "Tested with Arnold"]
    assert len(pills) == 1 and entry.result in pills[0].toolTip()
    plain = ModelTile(view(tested=None))
    assert not [w for w in plain.findChildren(QLabel) if w.text() == "Tested with Arnold"]
