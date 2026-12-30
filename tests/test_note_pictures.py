"""0.95: pictures in the notes: made anew, named, found again, and never leaving the vault or loading anything."""
import json

import pytest
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QColor, QImage

from arnold.knowledge import pictures as P
from arnold.knowledge.files import Files, VaultError
from arnold.visual import images
from test_knowledge import folder, index, vault  # noqa: F401 - the made-up vault


def picture(w=60, h=40, color="#3388cc", form="PNG", note="") -> bytes:
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(QColor(color))
    if note:
        img.setText("Comment", note)
    buf = QByteArray()
    dev = QBuffer(buf)
    dev.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(dev, form)
    return bytes(buf.data())


def test_a_picture_is_made_anew(qapp):
    data, mime, w, h = images.redraw(picture(note="taken at a secret place"))
    assert mime == "image/png" and (w, h) == (60, 40) and b"secret place" not in data
    assert images.redraw(picture(form="JPEG"))[1] == "image/jpeg"
    assert images.redraw(b"<svg onload=x>") is None and images.redraw(b"") is None and images.redraw(picture(4, 4)) is None
    big = images.redraw(picture(4000, 1000, form="JPEG"))
    assert big[2:] == (2560, 640)
    assert images.redraw(QImage(30, 30, QImage.Format.Format_RGB32))[1] == "image/png"                # the clipboard


def test_a_photo_taken_sideways_stands_upright(qapp):
    raw = picture(60, 40, form="JPEG")
    turn = b"\xff\xe1\x00\x22Exif\x00\x00II*\x00\x08\x00\x00\x00\x01\x00\x12\x01\x03\x00\x01\x00\x00\x00\x06\x00\x00\x00\x00\x00\x00\x00"
    data, _mime, w, h = images.redraw(raw[:2] + turn + raw[2:])
    assert (w, h) == (40, 60) and b"Exif" not in data


def test_it_is_kept_once_and_replaces_nothing(vault):  # noqa: F811
    one = vault.keep_picture(picture(), "Eiffel Tower.jpg", "Home.md", "The tower in Paris", "Wikimedia Commons")
    assert one == "![[Eiffel Tower.png]]\n*The tower in Paris. Wikimedia Commons.*"
    assert vault.keep_picture(picture(), "Eiffel Tower") == "![[Eiffel Tower.png]]"                    # the same one again
    assert vault.keep_picture(picture(color="#cc3333"), "Eiffel Tower") == "![[Eiffel Tower 2.png]]"
    assert sorted(p.name for p in (vault.files.root / "Pictures").iterdir()) == ["Eiffel Tower 2.png", "Eiffel Tower.png"]
    with pytest.raises(VaultError):
        vault.keep_picture(b"not a picture", "x")


@pytest.mark.parametrize("name", ["../../evil", "C:\\x\\y", "a<b>|c?.png", "", "...", "x" * 300, "[[note]]#1"])
def test_no_name_leads_out_of_the_vault(vault, name):  # noqa: F811
    said = vault.keep_picture(picture(), name)
    kept = list((vault.files.root / "Pictures").iterdir())
    assert len(kept) == 1 and kept[0].suffix == ".png" and len(kept[0].name) <= 70 and P.of_line(said) is not None


def test_a_picture_cannot_be_kept_as_something_else(folder):  # noqa: F811
    files = Files(folder)
    for rel in ("x.exe", "Home.md", ".obsidian/x.png", "../x.png"):
        with pytest.raises(VaultError):
            files.add_picture(rel, picture())


def test_the_folder_obsidian_uses_is_used(folder):  # noqa: F811
    files, told = Files(folder), folder / ".obsidian" / "app.json"
    assert P.home(files) == "Pictures"
    (folder / "Assets").mkdir()
    assert P.home(files) == "Assets"
    for said, want in (("Media/In", "Media/In"), ("./", "Projects"), ("./img", "Projects/img"), ("/", ""), ("../../out", "Assets")):
        told.write_text(json.dumps({"attachmentFolderPath": said}), encoding="utf-8")
        assert P.home(files, "Projects/Rocket.md") == want, said
    told.write_text("{broken", encoding="utf-8")
    assert P.home(files) == "Assets"


@pytest.mark.parametrize("line, want", [
    ("![[Tower.png]]", ("Tower.png", "", 0)), ("  ![[Pictures/Tower.png|300]] ", ("Pictures/Tower.png", "", 300)), ("![[a b.jpg|The tower]]", ("a b.jpg", "The tower", 0)),
    ("![A view](Pictures/a%20b.jpg)", ("Pictures/a b.jpg", "A view", 0)), ("![A view](https://example.org/a.jpg)", None), ("![x](//host/a.png)", None), ("![x](file:///c:/a.png)", None),
    ("see ![[Tower.png]]", None), ("[[Tower.png]]", None), ("![[Note]]", None)])
def test_what_a_line_shows(line, want):
    assert P.of_line(line) == want


def test_a_picture_is_found_where_the_note_says(folder):  # noqa: F811
    files = Files(folder)
    files.add_picture("Projects/near.png", picture())
    files.add_picture("Pictures/far.png", picture())
    assert P.where(files, "near.png", "Projects/Rocket.md") == "Projects/near.png"
    assert P.where(files, "../Pictures/far.png", "Projects/Rocket.md") == P.where(files, "far.png", "Home.md") == "Pictures/far.png"
    assert P.where(files, "../../far.png", "Projects/Rocket.md") == "Pictures/far.png"                     # (by its name; never above the vault)
    assert P.where(files, "gone.png") == P.where(files, "*.png") == ""


def test_pictures_are_found_by_what_they_show(vault):  # noqa: F811
    vault.create("Paris", "", "# Paris\n\nA city.\n")
    vault.add_pictures("Paris.md", [(picture(), "Eiffel Tower", "An iron tower", "Wikimedia Commons"), (picture(color="#aa2211"), "Louvre", "A museum", "")])
    text = vault.read("Paris.md").text
    assert text.count("![[") == 2 and "*An iron tower. Wikimedia Commons.*" in text and text.startswith("# Paris\n\nA city.\n")
    assert [p.path for p in P.find(vault.index, "the Eiffel Tower")] == ["Pictures/Eiffel Tower.png"]
    assert {p.path for p in P.find(vault.index, "Paris")} == {"Pictures/Eiffel Tower.png", "Pictures/Louvre.png"}
    assert P.find(vault.index, "Berlin") == [] and P.find(vault.index, "a picture") == []
    assert vault.written()[0]["how"] == "picture"


# -- on the page and in the chat -----------------------------------------------------------------------------------------
from helpers import pump, wait_until  # noqa: E402
from PySide6.QtCore import QMimeData, QSize, Qt, QUrl  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget  # noqa: E402

from arnold.ui import blocks, keep_picture, note_editor, picture_search  # noqa: E402
from arnold.ui.picture import Picture  # noqa: E402
from arnold.ui.visual_cards import PictureCard, VisualCard, VisualStrip  # noqa: E402
from arnold.visual.spec import checked_proposal  # noqa: E402
from arnold.voice.segmenter import SpeechSegmenter, speakable  # noqa: E402
from test_knowledge_page import page  # noqa: E402,F401


def shown(p):
    return p.note.reader.findChildren(Picture)


def mime(**what) -> QMimeData:
    m = QMimeData()
    if "image" in what:
        m.setImageData(what["image"])
    if "files" in what:
        m.setUrls([QUrl.fromLocalFile(str(f)) for f in what["files"]])
    if "text" in what:
        m.setText(what["text"])
    return m


def on_disk(path) -> str:
    """The note as it stands in its file; "" in the instant in which Windows puts the new one in its place and lets nobody read."""
    try:
        return path.read_text(encoding="utf-8")
    except PermissionError:
        return ""


def test_a_pasted_picture_stands_where_the_cursor_is(qapp, page):  # noqa: F811
    p = page
    p.open_note("Home.md")
    p.note.modes.select("edit")
    t = p.note.text
    t.setPlainText("First line\nLast line")
    c = t.textCursor()
    c.setPosition(3)
    t.setTextCursor(c)
    t.insertFromMimeData(mime(image=QImage.fromData(picture())))
    assert wait_until(qapp, lambda: "![[" in t.toPlainText(), 5)
    lines = t.toPlainText().split("\n")
    assert lines[:2] == ["First line", ""] and P.of_line(lines[2]) and lines[-1] == "Last line"
    assert wait_until(qapp, lambda: "![[" in on_disk(p.root / "Home.md"), 5)
    t.undo()
    assert t.toPlainText() == "First line\nLast line"


def test_dropped_files_go_to_the_end_of_a_note_that_is_read(qapp, page, tmp_path):  # noqa: F811
    p = page
    p.open_note("Home.md")
    p.note.modes.select("read")
    (tmp_path / "A red door.jpg").write_bytes(picture(300, 200, form="JPEG"))
    (tmp_path / "list.txt").write_text("x", encoding="utf-8")
    found = note_editor.brought(mime(files=[tmp_path / "A red door.jpg", tmp_path / "list.txt"]))
    assert [n for _f, n in found] == ["A red door"]
    p.note.add_pictures(found)
    assert wait_until(qapp, lambda: len(shown(p)) == 1 and shown(p)[0].image is not None, 5)
    assert p.note.text.toPlainText().rstrip().endswith("![[A red door.jpg]]") and (p.root / "Pictures" / "A red door.jpg").exists()
    seen = []
    p.on_stage.connect(seen.append)
    QTest.mouseClick(shown(p)[0], Qt.MouseButton.LeftButton, pos=shown(p)[0].place().center().toPoint())
    assert wait_until(qapp, lambda: seen, 5) and seen[0]["kind"] == "image" and seen[0]["images"][0]["credit"] == "From your note Home"


def test_cells_of_a_table_are_pasted_as_words():
    assert note_editor.brought(mime(image=QImage(20, 20, QImage.Format.Format_RGB32), text="a\tb")) == []
    assert note_editor.brought(mime(text="words")) == []


def test_a_picture_that_comes_late_goes_to_the_note_it_was_meant_for(qapp, page):  # noqa: F811
    p = page
    p.open_note("Home.md")
    p.note.add_pictures([(picture(), "Late")])
    other = next(x for x in p.k.index.notes if x != "Home.md")
    p.open_note(other)
    assert wait_until(qapp, lambda: "![[Late.png]]" in on_disk(p.root / "Home.md"), 5)
    assert "Late" not in p.note.text.toPlainText()


def test_a_broken_file_is_said_and_changes_nothing(qapp, page):  # noqa: F811
    p = page
    p.open_note("Home.md")
    before = p.note.text.toPlainText()
    p.note.add_pictures([(b"no picture at all", "x")])
    assert wait_until(qapp, lambda: p.note.bar.isVisible(), 5)
    pump(qapp, 0.2)
    assert p.note.text.toPlainText() == before and not (p.root / "Pictures").exists()


def test_a_piece_of_the_screen_comes_through_the_clipboard(qapp, page, monkeypatch):  # noqa: F811
    p, opened = page, []
    p.open_note("Home.md")
    p.note.modes.select("edit")
    monkeypatch.setattr(note_editor.QDesktopServices, "openUrl", staticmethod(lambda u: opened.append(u.toString())))
    clip = QApplication.clipboard()
    p.note.take_shot()
    clip.setText("only words")
    pump(qapp, 0.05)
    assert opened == ["ms-screenclip:"] and p.note._shot == "Home.md"
    clip.setImage(QImage.fromData(picture()))
    assert wait_until(qapp, lambda: "![[" in p.note.text.toPlainText(), 5) and p.note._shot is None
    clip.setImage(QImage.fromData(picture(color="#112233")))                                               # a later picture is not taken
    pump(qapp, 0.2)
    assert p.note.text.toPlainText().count("![[") == 1


def test_the_page_still_fits_a_small_window(qapp, page):  # noqa: F811
    page.open_note("Home.md")
    page.note.modes.select("edit")
    page.resize(876, 564)
    pump(qapp, 0.2)
    assert page.width() == 876 and page.minimumSizeHint().width() <= 876
    assert page.note.picture_button.geometry().right() <= page.note.picture_button.parentWidget().width()


class Web:
    web_search = False

    def __init__(self, config):
        self.config = config

    def set_web_search(self, on):
        self.web_search = on


def test_the_web_is_asked_only_when_told_to(qapp):
    from arnold.core.config import ConfigStore

    asked, picked = [], []

    def look(words, lang, most):
        asked.append(words)
        return [{"bytes": picture(300, 200), "title": "Red door", "caption": "Red door: a door", "credit": "Wikimedia"}, {"bytes": b"broken", "title": "", "caption": "", "credit": ""}], ""

    d = picture_search.PictureSearch(Web(ConfigStore()), "A door", look=look)
    d.show()
    d.search()
    pump(qapp, 0.1)
    assert asked == [] and d.allow.isVisible() and not d.go.isEnabled()
    d.allow.click()
    assert wait_until(qapp, lambda: d.findChildren(Picture), 5) and asked == ["A door"] and len(d.found) == 1
    d.picked.connect(lambda *x: picked.append(x))
    d.findChildren(Picture)[0].opened.emit()
    assert picked[0][1:] == ("Red door", "Red door: a door", "Wikimedia") and not d.isVisible()


def test_a_reply_shows_only_what_is_in_the_vault(qapp, vault):  # noqa: F811
    vault.keep_picture(picture(300, 200), "Red door")
    asked = []

    def where(name):
        asked.append(name)
        rel = P.where(vault.files, name)
        return vault.files.full(rel) if rel else None

    v = blocks.BlockView()
    v.resize(400, 300)
    v.look_in(where)
    v.set_text("Look:\n![[Red door.png]]\n![[../../secret.png]]\n![x](https://example.com/a.png)\nDone.")
    v.show()
    pump(qapp, 0.1)
    assert [b.kind for b, _w in v.shown] == ["text", "picture", "picture", "text"]
    assert len(v.findChildren(Picture)) == 1 and asked == ["Red door.png", "../../secret.png"]
    assert any("No picture called" in w.text() for w in v.findChildren(QLabel))


def test_a_picture_waits_until_its_name_is_written():
    assert [b.kind for b in blocks.split("Look:\n![[Red do", True)] == ["text"]
    assert [b.kind for b in blocks.split("Look:\n![[Red door.png]]\nIt is", True)] == ["text", "picture", "text"]


def test_a_picture_is_not_read_aloud():
    assert speakable("See [[Career plan|the plan]] and [[Skills]].") == "See the plan and Skills."
    said = [c.text for c in SpeechSegmenter().feed("Here it is.\n![[Red door.png]]\n![[Blue.png|300]]\nA door.", True)]
    assert said == ["Here it is.", "A door."]


def test_a_picture_keeps_its_shape(qapp):
    p = Picture(lambda: QImage.fromData(picture(600, 300)), QSize(600, 300), tall=200)
    assert p.shown(1000) == QSize(400, 200) and p.shown(300) == QSize(300, 150) and p.minimumSizeHint().width() <= 40
    small = Picture(lambda: QImage(), QSize(80, 40))
    assert small.shown(1000) == QSize(80, 40)                                                              # never blown up


def image_visual(n):
    made = [dict(images.put(images.redraw(picture(300, 200 + 30 * k, color=f"#33{k}{k}cc"))[0]), caption=f"Door {k}", credit="Wikimedia Commons") for k in range(n)]
    return checked_proposal(images.image_spec("Doors", "Doors.", made, "Wikimedia Commons"))


def test_photographs_are_shown_in_the_reply(qapp):
    host, opened, kept = QWidget(), [], []
    s = VisualStrip()
    QVBoxLayout(host).addWidget(s)
    host.resize(420, 500)
    s.opened.connect(lambda v, k: opened.append((v, k)))
    s.keep.connect(kept.append)
    s.set_visuals([{"id": "a", "rev": 1, "spec": image_visual(1)}, {"id": "b", "rev": 1, "spec": image_visual(3)}])
    host.show()
    assert wait_until(qapp, lambda: all(p.image is not None for p in s.findChildren(Picture)), 5)
    assert all(isinstance(c, PictureCard) and not isinstance(c, VisualCard) for c in s.cards.values()) and len(s.cards["b"].pictures) == 3
    pump(qapp, 0.1)
    tall = [round(p.place().height()) for p in s.cards["b"].pictures]
    assert max(tall) - min(tall) <= 3                                                                      # one height side by side
    s.cards["b"].pictures[1].opened.emit()
    s.cards["a"].keep.emit()
    assert opened == [("b", -1)] and kept == ["a"]


def test_choosing_a_note(qapp, vault):  # noqa: F811
    name = next(iter(vault.index.notes.values())).name
    d, got = keep_picture.KeepInNote(vault, "Something quite new"), []
    d.chosen.connect(lambda *x: got.append(x))
    assert d.list.item(0).text() == "New note: Something quite new"                                       # never some other note by accident
    d.q.setText(name)
    d.yes.click()
    assert got == [(next(iter(vault.index.notes)), "")]

