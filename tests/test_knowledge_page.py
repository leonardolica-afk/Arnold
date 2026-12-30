"""The Knowledge page: the folder on screen, the editor that loses nothing, links, search and the map."""
import os

import pytest
from helpers import pump, wait_until
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from arnold.core.config import ConfigStore
from arnold.knowledge.service import Knowledge
from arnold.ui import knowledge_page as KP
from arnold.ui import note_editor, theme
from test_knowledge import folder  # noqa: F401 - the made-up vault


class Stub:
    pass


@pytest.fixture
def page(qapp, folder, tmp_path, monkeypatch):  # noqa: F811
    theme.apply(qapp)
    monkeypatch.setattr(note_editor, "SAVE_MS", 60)
    s = Stub()
    s.config = ConfigStore()
    s.config.set("knowledge.path", str(folder))
    s.knowledge = Knowledge(s.config, data=tmp_path / "data")
    s.knowledge.start()
    p = KP.KnowledgePage(s)
    p.resize(1200, 700)
    p.show()
    assert wait_until(qapp, lambda: len(s.knowledge.index.notes) == 4 and rows(p), 5)
    pump(qapp, 0.3)
    p.root = folder
    yield p
    s.knowledge.stop()
    p.close()


def rows(p, kind=None):
    return [(i.data(0, KP.KIND), i.text(0)) for i in p._rows() if kind is None or i.data(0, KP.KIND) == kind]


def words_of(path):
    try:
        return path.read_text(encoding="utf-8")
    except PermissionError:                                             # Windows, in the instant the file is replaced
        return ""


def yes(monkeypatch, answer=QMessageBox.StandardButton.Yes):
    asked = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda _w, _t, words, *a: asked.append(words) or answer))
    return asked


def test_the_folder_is_on_screen(page):
    assert rows(page, KP.FOLDER) == [("folder", "Projects")] and {t for _k, t in rows(page, KP.NOTE)} == {"Home", "Career", "Food", "Rocket"}
    assert page.about.text().startswith("4 notes, 4 links")


def test_open_read_and_follow(qapp, page, monkeypatch):
    assert page.open_note("Home.md") and page.note.title.text() == "Home"
    assert "the rocket" in page.note.reader._views[0].text()
    page.follow("Food#Bread")
    assert page.note.path == "Food.md"
    asked = yes(monkeypatch)
    page.follow("Nobody wrote this")
    assert asked and page.note.path == "Nobody wrote this.md" and (page.root / "Nobody wrote this.md").exists()
    opened = []
    monkeypatch.setattr(KP.QDesktopServices, "openUrl", staticmethod(lambda u: opened.append(u.toString())))
    for bad in ("file:///C:/Windows/system32/calc.exe", "javascript:alert(1)", "https://example.org/x"):
        page.follow(bad)
    assert opened == ["https://example.org/x"] and len(asked) == 1


def test_a_click_on_a_link_in_the_text_follows_it(qapp, page):
    page.open_note("Projects/Rocket.md")
    pump(qapp, 0.05)
    prose = page.note.reader.findChildren(note_editor.Prose)[0]
    spot = next(QPoint(x, y) for y in range(4, prose.height(), 4) for x in range(0, prose.width(), 4) if prose._link_at(QPointF(x, y)))
    QTest.mouseClick(prose, Qt.MouseButton.LeftButton, pos=spot)
    assert page.note.path == "Career.md"


def test_words_are_saved_by_themselves(qapp, page):
    page.open_note("Food.md")
    page.note.modes.select("edit")
    page.note.text.moveCursor(page.note.text.textCursor().MoveOperation.End)
    QTest.keyClicks(page.note.text, "Honey")
    assert "Not saved" in page.note.where.text()
    assert wait_until(qapp, lambda: "Honey" in words_of(page.root / "Food.md"), 3)
    assert wait_until(qapp, lambda: "Saved" in page.note.where.text(), 3)
    pump(qapp, 0.4)
    assert not page.note.bar.isVisible() and page.k.search("honey")                 # its own echo is no news


def test_a_save_that_ends_after_the_window_is_gone_disturbs_nobody(qapp, page):
    """Arnold is closed while a note is being saved: the words are in the file, and nothing speaks to a window that is no more."""
    import shiboken6

    page.open_note("Food.md")
    page.note.modes.select("edit")
    page.note.text.moveCursor(page.note.text.textCursor().MoveOperation.End)
    QTest.keyClicks(page.note.text, "Honey")
    page.note.save()
    job, note = page.note._job, page.note
    assert job is not None and job.done.wait(5)
    shiboken6.delete(note.text)
    note._saved(job)
    note._job = None
    assert "Honey" in words_of(page.root / "Food.md")


def test_a_change_elsewhere_is_shown(qapp, page):
    page.open_note("Food.md")
    (page.root / "Food.md").write_text("# Food\nOnly soup\n", encoding="utf-8")
    assert wait_until(qapp, lambda: "Only soup" in page.note.text.toPlainText(), 3) and "Only soup" in page.note.reader._views[0].text()


def conflict(qapp, page):
    page.open_note("Food.md")
    page.note.text.setPlainText("my words")
    page.note._save.stop()
    (page.root / "Food.md").write_text("their words", encoding="utf-8")
    assert wait_until(qapp, page.note.bar.isVisible, 3)
    assert (page.root / "Food.md").read_text(encoding="utf-8") == "their words" and page.note.text.toPlainText() == "my words"


def test_two_versions_ask_and_mine_can_win(qapp, page):
    conflict(qapp, page)
    assert not page.open_note("Home.md") and page.note.path == "Food.md"             # not put away without a decision
    page.note.compare()
    page.note.keep_mine()
    assert (page.root / "Food.md").read_text(encoding="utf-8") == "my words"
    assert page.k.files.versions("Food.md")[0][1].read_text(encoding="utf-8") == "their words"
    assert page.open_note("Home.md")


def test_two_versions_can_both_be_kept(qapp, page):
    conflict(qapp, page)
    page.note.keep_both()
    assert page.note.text.toPlainText() == "their words" and [p.read_text(encoding="utf-8") for p in page.root.glob("Food (my text*.md")] == ["my words"]


def test_theirs_can_be_taken_and_undone(qapp, page):
    conflict(qapp, page)
    page.note.take_theirs()
    assert page.note.text.toPlainText() == "their words"
    page.note.text.undo()
    assert page.note.text.toPlainText() == "my words"


def test_words_survive_a_closing_window_and_a_deleted_note(qapp, page):
    conflict(qapp, page)
    page.note.rescue()
    assert [p.read_text(encoding="utf-8") for p in page.root.glob("Food (my text*.md")] == ["my words"]
    page.note.take_theirs()
    page.note.text.setPlainText("more")
    page.note._save.stop()
    (page.root / "Food.md").unlink()
    assert wait_until(qapp, page.note.bar.isVisible, 3) and page.note.keep.text() == "Save it again"
    page.note.keep_mine()
    assert (page.root / "Food.md").read_text(encoding="utf-8") == "more"


def test_a_locked_file_keeps_the_words(qapp, page, monkeypatch):
    page.open_note("Food.md")
    real = os.replace
    monkeypatch.setattr(os, "replace", lambda *_a: (_ for _ in ()).throw(PermissionError()))
    page.note.text.setPlainText("patient words")
    assert wait_until(qapp, page.note.bar.isVisible, 8) and page.note.text.toPlainText() == "patient words"
    monkeypatch.setattr(os, "replace", real)
    assert page.note.flush() and (page.root / "Food.md").read_text(encoding="utf-8") == "patient words"


def test_a_new_note_a_name_and_the_trash(qapp, page, monkeypatch):
    page.new_note("Projects")
    assert page.note.path == "Projects/Untitled.md" and page.note.modes.current == "edit"
    item = page.tree.currentItem()
    assert item.text(0) == "Untitled"
    page.tree.closePersistentEditor(item)
    item.setText(0, "Idea")
    assert wait_until(qapp, lambda: page.note.path == "Projects/Idea.md", 3) and page.note.title.text() == "Idea"
    page.move_to("Projects/Idea.md", "")
    assert (page.root / "Idea.md").exists() and page.note.path == "Idea.md"
    asked = yes(monkeypatch)
    page.delete("Career.md")
    assert "2 other notes link to it" in asked[0] and (page.root / ".trash" / "Career.md").exists()
    page.delete("Idea.md")
    pump(qapp, 0.2)
    assert page.note.path == "" and page.middle.currentIndex() == 0


def test_a_no_deletes_nothing(page, monkeypatch):
    yes(monkeypatch, QMessageBox.StandardButton.No)
    page.delete("Career.md")
    assert (page.root / "Career.md").exists()


def test_search_tags_pins_and_recent(qapp, page):
    page.q.setText("sourdough")
    assert wait_until(qapp, lambda: rows(page) == [("hit", "Food")], 2) and page.map.found == {"Food.md"}
    page._open_first()
    assert page.note.path == "Food.md"
    page.q.setText("nothing at all like this")
    assert wait_until(qapp, lambda: rows(page) == [("empty", "Nothing matches.")], 2)
    page.q.clear()
    page.shelf.select("tags")
    assert ("tag", "#career") in rows(page)
    page.pin("Food.md")
    page.shelf.select("pinned")
    assert rows(page) == [("note", "Food")]
    page.k.rename("Food.md", "Meals.md")
    page.shelf.select("recent")
    pump(qapp, 0.2)
    assert ("note", "Meals") in rows(page)


def test_a_pin_follows_a_rename(qapp, page):
    page.pin("Food.md")
    page._rename("Food.md", "Meals.md")
    assert page.pins == ["Meals.md"]


def test_what_is_joined_is_beside_the_note(qapp, page):
    page.open_note("Career.md")
    pump(qapp, 0.1)
    names = [b.accessibleName() for b in page.info.body.findChildren(KP.QWidget) if b.accessibleName() and not b.isHidden()]
    assert page.info.isVisible() and names[:2] == ["Home", "Rocket"] and "#career" in names
    page.resize(840, 540)
    pump(qapp, 0.05)
    assert not page.info.isVisible() and page.minimumSizeHint().width() <= 876


def test_the_map(qapp, page):
    assert page.map.isVisible() and page.right.isVisible() and page.map_button.isChecked()            # there without being asked for
    assert wait_until(qapp, lambda: len(page.map.spots) == 5, 5)
    pump(qapp, 0.6)
    page.grab()
    i = next(n for n, d in enumerate(page.map.graph.dots) if d.name == "Career")
    spot = page.map.at(i)
    assert page.map.hit(spot) == i
    QTest.mouseMove(page.map, spot.toPoint())
    QTest.mouseClick(page.map, Qt.MouseButton.LeftButton, pos=spot.toPoint())
    assert page.note.path == "Career.md" and page.map.chosen == "Career.md"
    (page.root / "Extra.md").write_text("[[Career]]", encoding="utf-8")
    assert wait_until(qapp, lambda: len(page.map.spots) == 6, 5)
    page.map.off.add(page.map.graph.dots[i].group)
    assert not page.map.lit(next(n for n, d in enumerate(page.map.graph.dots) if d.name == "Career"))


def dot(p, name):
    return next(i for i, d in enumerate(p.map.graph.dots) if d.name == name)


def mapped(qapp, page, dots=5):
    assert wait_until(qapp, lambda: len(page.map.spots) == dots, 5)
    pump(qapp, 0.1)


def test_the_map_takes_the_room_and_gives_it_back(qapp, page):
    mapped(qapp, page)
    page.open_note("Career.md")
    small, home = page.map.width(), page.map.parentWidget()
    page.enlarge(True)
    pump(qapp, 0.6)
    assert page.map.width() > 1.5 * small and not page.middle.isVisible() and page.info.isVisible()
    QTest.keyClick(page.map, Qt.Key.Key_Escape)
    pump(qapp, 0.05)
    assert page.big is False and page.middle.isVisible() and page.map.width() == small
    page.enlarge(True)
    page.open_note("Food.md")                                                        # a note that is opened is seen
    assert page.big is False and page.note.isVisible()
    page.enlarge(True)
    page.view.select("review")                                                       # and so is the review
    assert page.big is False and page.review.isVisible()
    page.view.select("note")
    page.resize(840, 540)
    pump(qapp, 0.05)
    assert page.map.isVisible() and page.map_box.parentWidget() is page._files_side and not page.right.isVisible()
    page.enlarge(True)
    assert page.map.parentWidget() is home and page.right.isVisible() and page.minimumSizeHint().width() <= 876
    page.enlarge(False)
    page.resize(1200, 700)
    pump(qapp, 0.05)
    page.show_map(False)
    assert not page.map.isVisible() and page.s.config.get("knowledge.look.map") is False
    page._keys["Ctrl+G"].activated.emit()                                              # asked for: it is there again, large
    assert page.big and page.map.isVisible()


def test_the_map_keeps_its_width_and_leaves_the_note_room(qapp, page):
    mapped(qapp, page)
    page._widen(420, True)
    pump(qapp, 0.05)
    assert page.s.config.get("knowledge.look.map_width") == 420 and page.right.width() == 420 + 25
    page._widen(5000, True)
    page.resize(1030, 700)
    pump(qapp, 0.05)
    assert page.middle.width() >= KP.NOTE_W and page.minimumSizeHint().width() <= 876


def test_the_map_rests(qapp, page):
    mapped(qapp, page)
    assert wait_until(qapp, lambda: page.map.anim._token is None, 4)
    page.map.point("Food.md")
    assert page.map.over == dot(page, "Food") and page.map.anim._token is not None
    page.map.point("")
    assert page.map.over == -1 and wait_until(qapp, lambda: page.map.anim._token is None, 3)


def test_a_new_note_joins_the_map_where_the_others_stay(qapp, page):
    mapped(qapp, page)
    wait_until(qapp, lambda: page.map.anim._token is None, 4)
    before = page.map.at(dot(page, "Home"))
    (page.root / "Extra.md").write_text("[[Career]]", encoding="utf-8")
    seen = []
    page.map.shown.connect(lambda: seen.append((page.map.at(dot(page, "Home")), set(page.map._born))))
    assert wait_until(qapp, lambda: seen, 5)
    assert seen[0][1] == {dot(page, "Extra")} and (seen[0][0] - before).manhattanLength() < 25        # it glides from where it was


def test_what_arnold_did_looks_different(qapp, page):
    class Store:
        rows = [{"id": 7, "text": "The user bakes bread with rye.", "kind": "semantic"}, {"id": 8, "text": "The user plays the cello.", "kind": "semantic"},
                {"id": 9, "text": "Never use tables.", "kind": "procedural"}]

        def memories(self, _statuses, _limit):
            return self.rows

    page.s.memory = Store()
    (page.root / "Rye.md").write_text("---\nauthor: arnold\n---\n# Rye\n[[Food]]\n", encoding="utf-8")
    assert wait_until(qapp, lambda: any(d.own and d.path for d in page.map.graph.dots) and page.map.graph.facts, 5)
    g = page.map.graph
    assert g.dots[g.arnold].path == "" and g.ties == [(g.arnold, dot(page, "Rye"))]
    assert {f.id: g.dots[f.at].name for f in g.facts} == {7: "Food", 8: "Arnold"}                      # a rule is about nobody
    assert page.map.sign_of("Rye.md") == (KP.theme.FOCUS, True) and page.map.sign_of("Food.md")[1] is False
    went, opened = [], []
    page.navigate.connect(went.append)
    page.map.opened.connect(lambda *a: opened.append(a))
    wait_until(qapp, lambda: page.map.anim._token is None, 4)
    spot = next(c for n, c in page.map._moons() if g.facts[n].id == 7)
    QTest.mouseClick(page.map, Qt.MouseButton.LeftButton, pos=spot.toPoint())
    QTest.mouseClick(page.map, Qt.MouseButton.LeftButton, pos=page.map.at(g.arnold).toPoint())
    assert went == [{"page": "memory", "memory": 7}] and not opened
    page.hide()
    Store.rows = Store.rows[1:]                                                      # forgotten in Memory
    page.show()
    assert wait_until(qapp, lambda: [f.id for f in page.map.graph.facts] == [8], 5)
    page.s.config.set("knowledge.look.learned", False)
    assert wait_until(qapp, lambda: not page.map.graph.facts, 5)


def test_a_group_keeps_its_colour(qapp, page):
    mapped(qapp, page)
    was = page.map.sign_of("Projects/Rocket.md")[0]
    for i in range(6):
        (page.root / "More").mkdir(exist_ok=True)
        (page.root / "More" / f"n{i}.md").write_text("words", encoding="utf-8")
    assert wait_until(qapp, lambda: "More" in page.map.graph.groups, 5)
    assert page.map.graph.groups[0] == "More" and page.map.sign_of("Projects/Rocket.md")[0] == was != page.map.sign_of("More/n1.md")[0]
    assert dict(page.s.config.get("knowledge.look.slots")).keys() == {"Projects", "More"}


def test_the_look_is_chosen_and_kept(qapp, page):
    mapped(qapp, page)
    page._open_look()
    menu = page._menu()
    menu.presets["ember"].picked.emit(-1)
    assert page.s.config.get("knowledge.look.preset") == "ember" and page.map.sign_of("Projects/Rocket.md")[0] == KP.palette.of({"preset": "ember"})[0]
    menu.presets["own"].picked.emit(-1)
    assert menu.base.isVisible() and page.s.config.get("knowledge.look.base") == 48.0                      # it begins where the last one stood
    menu.base.moved.emit(120.0)
    assert page.map.look["base"] == 120.0 and page.s.config.get("knowledge.look.base") == 48.0              # shown at once, saved
    menu.base.dropped.emit()
    assert page.s.config.get("knowledge.look.base") == 120.0                                               # when the hand lets go
    menu.groups["Projects"].picked.emit(3)
    assert page.map.sign_of("Projects/Rocket.md")[0] == KP.palette.of(page.map.look)[3]
    menu.by.select("sure")
    assert page.map.sign_of("Projects/Rocket.md")[0] != page.map.sign_of("Career.md")[0] and not menu.groups["Projects"].isVisible()
    menu.names_switch.click()
    menu.grab()
    menu.reset()
    look = page.s.config.get("knowledge.look")
    assert (look["preset"], look["by"], look["names"], dict(look["slots"])) == ("arnold", "group", True, {"Projects": 0})
    menu.close()


# -- the editor's hands -------------------------------------------------------------------------------------------------------
def test_writing_helpers(qapp, page):
    page.open_note("Food.md")
    page.note.modes.select("edit")
    t = page.note.text
    t.setPlainText("word")
    t.selectAll()
    t.wrap("**")
    assert t.toPlainText() == "**word**"
    t.selectAll()
    t.wrap("**")
    assert t.toPlainText() == "word"
    t.setPlainText("1. one")
    t.moveCursor(t.textCursor().MoveOperation.End)
    QTest.keyClick(t, Qt.Key.Key_Return)
    QTest.keyClicks(t, "two")
    assert t.toPlainText() == "1. one\n2. two"
    QTest.keyClick(t, Qt.Key.Key_Return)
    QTest.keyClick(t, Qt.Key.Key_Return)
    assert t.toPlainText() == "1. one\n2. two\n"
    t.setPlainText("- buy")
    t.task()
    t.task()
    assert t.toPlainText() == "- [x] buy"
    t.setPlainText("a \U0001f680 b")
    t.replace_all("a \U0001f680 big b")
    assert t.toPlainText() == "a \U0001f680 big b"


def test_a_link_is_completed(qapp, page):
    page.open_note("Food.md")
    page.note.modes.select("edit")
    t = page.note.text
    t.setPlainText("")
    t.setFocus()
    QTest.keyClicks(t, "see [[car")
    assert t.offered.isVisible() and t.offered.currentItem().text() == "Career"
    QTest.keyClick(t, Qt.Key.Key_Return)
    assert t.toPlainText() == "see [[Career]]" and not t.offered.isVisible()


def test_a_note_is_data(qapp, page):
    (page.root / "Evil.md").write_text("<script>alert(1)</script> <img src='file:///c:/x'> ![x](../../secret.png)\n\n![[../../../secret.png]]\n", encoding="utf-8")
    assert wait_until(qapp, lambda: page.k.note("Evil.md"), 3)
    page.open_note("Evil.md")
    shown = "\n".join(v.text() for v in page.note.reader._views)
    assert "<script>" in shown                                                       # letters, not a page
    assert all(w.pixmap().isNull() for w in page.note.reader.findChildren(KP.QWidget) if hasattr(w, "pixmap") and w.pixmap() is not None)


def test_without_a_folder_the_page_says_what_to_do(qapp, tmp_path):
    s = Stub()
    s.config = ConfigStore()
    s.knowledge = Knowledge(s.config, data=tmp_path)
    s.knowledge.start()
    p = KP.KnowledgePage(s)
    p.show()
    assert p.whole.currentIndex() == 0 and "Obsidian" in p.why.text()
    p.close()
