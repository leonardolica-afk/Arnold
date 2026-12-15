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


def test_diagram_parsing_validates_untrusted_specs(qapp):
    from arnold.ui import graphic as G

    d = G.parse({"title": "T", "root": "Arnold", "branches": [{"label": "Voice", "leaves": ["a", "b", 3]}, "Memory"]})
    assert d.root == "Arnold" and d.branches == [("Voice", ["a", "b"]), ("Memory", [])]
    long = G.parse({"title": "x" * 200, "root": "r", "branches": ["b"] * 20})
    assert len(long.title) == G.MAX_TEXT and len(long.branches) == G.MAX_BRANCHES
    for bad in (None, [], {"title": "t", "root": "r"}, {"title": "t", "root": "r", "branches": [{"x": 1}]},
                {"title": 5, "root": "r", "branches": ["b"]}):
        with pytest.raises(G.DiagramError):
            G.parse(bad)


def test_layout_and_fit_keep_the_diagram_inside_the_target(qapp):
    from PySide6.QtCore import QPointF, QRectF

    from arnold.ui import graphic as G

    view = G.GraphicView(G.project_map())
    target = QRectF(20, 64, 900, 600)
    view.fit(target)
    b = view.layout.bounds
    c = target.center()
    # map the content bounds to the screen the way paint() does: they land inside the target
    left = (b.left() - view.offset.x()) * view.scale + c.x()
    right = (b.right() - view.offset.x()) * view.scale + c.x()
    top = (b.top() - view.offset.y()) * view.scale + c.y()
    bottom = (b.bottom() - view.offset.y()) * view.scale + c.y()
    assert target.left() - 1 <= left and right <= target.right() + 1
    assert target.top() - 1 <= top and bottom <= target.bottom() + 1
    labels = {n.text for n in view.layout.nodes}
    assert {"Arnold", "Voice", "Memory", "Models", "Browser"} <= labels
    # zoom keeps the point under the cursor fixed
    anchor = QPointF(300, 300)
    before = view.to_content(anchor)
    view.zoom(1.5, anchor)
    after = view.to_content(anchor)
    assert (before.x(), before.y()) == pytest.approx((after.x(), after.y()), abs=1e-9)
    assert "Arnold" in G.describe(view.diagram)


def test_stage_failure_keeps_the_current_view(qapp):
    from arnold.ui.stage import Stage

    stage = Stage(seed=1)
    stage.resize(900, 700)
    errors = []
    stage.graphic_failed.connect(errors.append)
    assert stage.show_diagram({"title": "ok", "root": "r", "branches": ["a"]}, "m1")
    first = stage.graphic
    assert not stage.show_diagram({"title": "broken"}, "m2")
    assert errors and stage.graphic is first and stage.graphic_visible
    stage.close_graphic()
    assert not stage.graphic_visible
    stage.close()
