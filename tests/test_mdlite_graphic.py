"""The text of a reply (spoken highlight, nothing live in it) and the stage's diagrams (untrusted input)."""
from __future__ import annotations

import pytest

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from arnold.ui import mdlite


class _Pen:
    """Stands in for QTextLayout.draw's painter call: which letters are painted paler."""

    def __init__(self, para) -> None:
        self.para, self.spans = para, None

    def draw(self, _p, _at, spans) -> None:
        self.spans = spans

    def __getattr__(self, name):
        return getattr(self.__dict__["real"], name)


def painted(raw: str, heard) -> tuple[str, str]:
    """(letters at full strength, paler letters) of a one-paragraph text, from what is handed to the painter."""
    from PySide6.QtGui import QImage, QPainter

    from arnold.ui.prose import Para, paragraphs

    [(spec, base)] = paragraphs(raw)
    para = Para(spec.pieces, 15, "#F1F4F7")
    para.lay(400)
    pen = _Pen(para)
    pen.real, para.layout = para.layout, pen
    image = QImage(420, 80, QImage.Format.Format_ARGB32)
    p = QPainter(image)
    para.paint(p, 0, 0, None if heard is None else heard - base, 0.5)
    p.end()
    pale = "".join(para.text[s.start:s.start + s.length] for s in pen.spans if round(s.format.foreground().color().alphaF(), 1) == 0.5)
    return para.text[:len(para.text) - len(pale)], pale


def test_text_is_split_exactly_at_the_heard_offset(qapp):
    raw = "Hello there, **friend**. More text."
    heard = raw.index("friend") + 3          # in the middle of a bold word
    full, dim = painted(raw, heard)
    assert full == "Hello there, fri" and dim == "end. More text."


def test_no_voice_means_everything_at_full_opacity(qapp):
    from arnold.ui.prose import BOLD, inline

    assert painted("Plain **bold** text.", None) == ("Plain bold text.", "")
    assert [p.text for p in inline("Plain **bold** text.") if p.marks & BOLD] == ["bold"]


def test_markup_is_escaped_and_links_are_not_live(qapp, monkeypatch):
    from PySide6.QtGui import QDesktopServices

    from arnold.ui.blocks import BlockView

    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url))
    view = BlockView()
    view.resize(400, 60)
    view.set_text("<script>alert(1)</script> [site](http://example.com)")
    view.show()
    qapp.processEvents()
    assert view.text() == "<script>alert(1)</script> site"                      # letters, never markup
    prose = view.shown[0][1]
    [(a, b, url)] = prose.rows[0].para.links
    assert prose.rows[0].para.text[a:b] == "site" and url == "http://example.com"
    where = prose.rows[0].para.boxes(a, b)[0].center().toPoint()
    assert prose._link_at(where) == url                                          # its address is shown on hover
    QTest.mouseClick(prose, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, where)
    assert not opened                                                            # and a click opens nothing
    view.hide()


def test_diagram_fences_are_hidden_and_extracted(qapp):
    from arnold.ui.blocks import BlockView

    raw = 'Look.\n```diagram\n{"title": "Map", "root": "A", "branches": ["B"]}\n```\nDone.'
    view = BlockView()
    view.set_text(raw)
    assert "branches" not in view.text() and "Done." in view.text()
    assert mdlite.extract_diagrams(raw) == [{"title": "Map", "root": "A", "branches": ["B"]}]
    assert mdlite.extract_diagrams("```diagram\n{not json}\n```") == []


def test_lists_and_code():
    from arnold.ui.blocks import split
    from arnold.ui.prose import paragraphs

    words, code = split("- one\n- two\n\n```\ncode <x>\n```")
    assert [(s.kind, s.marker, s.pieces[0].text) for s, _b in paragraphs(words.text)] == [("item", "•", "one"), ("item", "•", "two")]
    assert (code.kind, code.text) == ("code", "code <x>")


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