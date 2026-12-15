"""The chat's Markdown renderer (spoken highlight) and the stage's diagrams (untrusted input)."""
from __future__ import annotations

import re

import pytest

from arnold.ui import mdlite


def visible_runs(html: str) -> list[tuple[str, str]]:
    """(colour, text) of every coloured span."""
    return re.findall(r'<span style="color:(#[0-9A-Fa-f]+)">(.*?)</span>', html)


def test_text_is_split_exactly_at_the_heard_offset():
    raw = "Hello there, **friend**. More text."
    heard = raw.index("friend") + 3          # in the middle of a bold word
    runs = visible_runs(mdlite.render(raw, heard, "#F1F4F7", 0.5))
    full = "".join(t for c, t in runs if c == "#F1F4F7")
    dim = "".join(t for c, t in runs if c == "#80F1F4F7")
    assert full == "Hello there, fri" and dim == "end. More text."


def test_no_voice_means_everything_at_full_opacity():
    html = mdlite.render("Plain **bold** text.", None)
    assert "#80" not in html and "<b>bold</b>" in html


def test_markup_is_escaped_and_links_are_not_live():
    html = mdlite.render("<script>alert(1)</script> [site](http://example.com)", None)
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "<a " not in html and 'title="http://example.com"' in html


def test_diagram_fences_are_hidden_and_extracted():
    raw = 'Look.\n```diagram\n{"title": "Map", "root": "A", "branches": ["B"]}\n```\nDone.'
    html = mdlite.render(raw)
    assert "branches" not in html and "Done." in html
    assert mdlite.extract_diagrams(raw) == [{"title": "Map", "root": "A", "branches": ["B"]}]
    assert mdlite.extract_diagrams("```diagram\n{not json}\n```") == []


def test_lists_and_code():
    html = mdlite.render("- one\n- two\n\n```\ncode <x>\n```")
    assert html.count("<li") == 2 and "&lt;x&gt;" in html and "<pre" in html


def test_older_diagram_blocks_become_validated_graphs():
    from arnold.visual.spec import VisualError, from_legacy_diagram

    g = from_legacy_diagram({"title": "T", "root": "Arnold",
                             "branches": [{"label": "Voice", "leaves": ["a", "b", 3]}, "Memory"]})
    labels = {n["id"]: n["label"] for n in g["nodes"]}
    assert labels["root"] == "Arnold" and set(labels.values()) == {"Arnold", "Voice", "a", "b", "Memory"}
    assert {(e["source"], e["target"]) for e in g["edges"]} == {("root", "b0"), ("b0", "b0l0"), ("b0", "b0l1"),
                                                                 ("root", "b1")}
    big = from_legacy_diagram({"title": "x" * 200, "root": "r", "branches": [{"label": f"b{i}", "leaves": ["l"] * 9}
                                                                              for i in range(20)]})
    assert len(big["title"]) == 72 and len(big["nodes"]) <= 20 and len(big["edges"]) <= 36
    for bad in (None, [], {"title": "t", "root": "r"}, {"title": "t", "root": "r", "branches": [{"x": 1}]},
                {"title": "t", "root": "<b>", "branches": ["b"]}):
        with pytest.raises(VisualError):
            from_legacy_diagram(bad)


def test_stage_failure_keeps_the_current_view(qapp):
    from arnold.ui.stage import Stage
    from helpers import wait_until

    stage = Stage(seed=1)
    stage.resize(900, 700)
    stage.show()
    errors = []
    stage.graphic_failed.connect(errors.append)
    assert stage.show_diagram({"title": "ok", "root": "r", "branches": ["a"]}, "m1")
    assert wait_until(qapp, lambda: stage.graphic_visible, 2)
    first = stage.owner
    assert not stage.show_diagram({"title": "broken"}, "m2")             # invalid before reaching the page
    stage.host.fail_next = "Duplicate node"                              # rejected by the page itself
    assert stage.show_diagram({"title": "ok2", "root": "r", "branches": ["b"]}, "m3")
    assert wait_until(qapp, lambda: len(errors) == 2, 2)
    assert stage.owner is first and stage.graphic_visible and not stage.preparing
    stage.close_graphic()
    assert not stage.graphic_visible
    stage.close()