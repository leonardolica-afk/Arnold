"""0.118: from a line of Arnold's own notes to the talk it came from; the logs inside Arnold Updates; a rail of icons alone; only a page's name is white."""
import re
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from arnold.core import learn
from arnold.knowledge import aloud
from arnold.knowledge import note as N
from arnold.ui import boot, main_window, palette, theme
from arnold.ui import knowledge_page as KP
from arnold.ui.memory_page import OPEN
from arnold.ui.note_editor import Reader
from helpers import pump, wait_until
from test_home import home  # noqa: F401 - the real window on a folder of its own
from test_knowledge import folder  # noqa: F401 - the made-up vault
from test_knowledge_map import alive  # noqa: F401
from test_knowledge_page import mapped, page  # noqa: F401

MINE = ("---\nkeeper: arnold\n---\n# Favorites\n\nWhat you told me, see [[Home]].\n\n- Favorite drink: cocoa *(told, 2026-12-28)* ^m12\n"
        "- Likes rowing *(from what you said, 2026-12-28)* ^m7\n- Finish the boat *(told)* ^t4\n")


# -- the link in a note ----------------------------------------------------------------------------------------------------
def test_when_something_was_told_is_a_link_to_that_memory():
    places = []
    words = "\n".join(w for _k, w in Reader._parts(N.parse("Arnold/Favorites.md", MINE), MINE, places))
    assert "Favorite drink: cocoa [told, 2026-12-28](memory:m12)" in words
    assert "Likes rowing [from what you said, 2026-12-28](memory:m7)" in words and "[told](memory:t4)" in words
    assert "^m" not in words and "](note:" in words                             # the link to a note is still one


def test_in_a_note_of_the_owner_the_same_words_stay_words():
    text = MINE.replace("keeper: arnold", "keeper: me")
    assert "memory:" not in "\n".join(w for _k, w in Reader._parts(N.parse("Favorites.md", text), text, []))


def test_the_places_for_reading_aloud_stay_right():
    places = []
    (_kind, words), = Reader._parts(N.parse("Arnold/Favorites.md", MINE), MINE, places)
    for shown, there in places[0]:
        if there:
            assert MINE[there:there + 6] == words[shown:shown + 6]
    assert aloud                                                               # (the voice reads the file itself, not the links)


@pytest.mark.parametrize("target, memory", [("memory:m12", 12), ("memory:t4", f"{OPEN}4")])
def test_the_page_passes_the_link_on(page, target, memory):  # noqa: F811
    asked = []
    page.navigate.connect(asked.append)
    page.follow(target)
    page.follow("memory:m12; drop table")                                      # not a mark: nothing is opened in Memory by it
    assert asked == [{"page": "memory", "memory": memory}]


def test_from_the_memory_to_the_chat(qapp, home):  # noqa: F811
    window, services = home
    chat = services.chat
    said = chat.conversation.add("user", "My favorite drink is cocoa.", status="ok")
    chat.conversation.add("assistant", "Noted.", status="ok")
    event = services.memory.append_event("chat.user", said["content"], conversation_id=chat.conversation.id, ref=said["id"])
    learn.learn(services.memory, said["content"], event)
    number = services.memory.memories()[0]["id"]
    assert window.open_target({"page": "memory", "memory": number})
    page = window.memory  # noqa: F811
    assert window.stack.currentWidget() is page and page.memories.currentItem().data(Qt.ItemDataRole.UserRole) == number
    assert page.btn_chat.isEnabled() and "My favorite drink is cocoa." in page.said.text() and not page.said.isHidden()
    page.btn_chat.click()
    assert wait_until(qapp, lambda: window.home.chat_open, 2) and window.stack.currentWidget() is window.home
    assert window.chat._place == said["id"] or said["id"] in window.chat._bubbles


def test_a_memory_written_by_hand_has_no_chat(qapp, home):  # noqa: F811
    window, services = home
    number = services.memory.add_memory("The user likes maps.", status="accepted")
    window.open_target({"page": "memory", "memory": number})
    assert not window.memory.btn_chat.isEnabled() and window.memory.said.isHidden()


# -- the logs and the rail ---------------------------------------------------------------------------------------------------
def test_the_logs_are_a_tab_of_updates(qapp, home):  # noqa: F811
    window, _services = home
    assert "logs" not in window.rail.buttons and "logs" not in window.pages
    window.show_page("logs", animated=False)
    updates = window.updates
    assert window.stack.currentWidget() is updates and window.rail.current == "updates" and updates.tabs.current == "logs"
    assert updates.logs.isVisible() and not updates.record.isVisible()
    updates.q.setText("voice")                                                  # a search looks through the record, from here too
    updates.refresh()
    assert updates.record.isVisible() and updates.list.count() > 1 and not updates.logs.isVisible()
    updates.q.setText("")
    updates.refresh()
    assert updates.logs.isVisible()
    window.open_target({"page": "updates", "entry": "version.0.117"})
    assert updates.record.isVisible() and updates.tabs.current == "version" and updates.entry.version == "0.117"
    assert window.open_target({"page": "logs"}) and updates.logs.isVisible()


def test_the_names_under_the_icons_can_go(qapp, home):  # noqa: F811
    window, services = home
    rail = window.rail
    wide = rail.width()
    assert rail.buttons["home"].label == "Home" and rail.words.isVisible()
    rail.words.click()
    assert rail.width() < wide and not any(b.label for b in rail.buttons.values())
    assert services.config.get("ui.rail_labels") is False and rail.words.toolTip() == "Show the names"
    assert all(b.toolTip() and b.accessibleName() for b in rail.buttons.values())      # the name is still there for the pointer and a reader
    window.resize(1300, 660)
    pump(qapp, 0.05)
    assert rail.compact and rail.words.isHidden()                              # too low for names: nothing to choose
    window.resize(1300, 820)
    pump(qapp, 0.05)
    assert rail.compact and rail.words.isVisible()
    rail.words.click()
    assert rail.width() == wide and rail.buttons["home"].label == "Home"


def test_the_outline_has_the_rail_of_the_window(qapp):
    assert boot.RAIL == tuple(icon for _key, icon, _name in main_window.NAV)
    wide, slim = boot.BootWindow(), boot.BootWindow(names=False)
    for o in (wide, slim):
        o.resize(1300, 820)
    assert wide.rail() > slim.rail()
    wide.resize(1300, 660)
    assert wide.rail() == slim.rail()


# -- the ink -----------------------------------------------------------------------------------------------------------------
def test_only_the_name_of_a_page_is_white():
    assert theme.TITLE_INK == "#FFFFFF"
    grays = [theme.TEXT, theme.TEXT_2, theme.MUTED, theme.FAINT]
    for ink in grays:
        r, g, b = (int(ink[i:i + 2], 16) for i in (1, 3, 5))
        assert max(r, g, b) - min(r, g, b) <= 14                               # a gray, not a tint
    strong = [palette.contrast(x, theme.CANVAS) for x in grays]
    assert strong == sorted(strong, reverse=True) and strong[0] < 13
    for ground in (theme.CANVAS, theme.CHAT, theme.INPUT, theme.BUTTON):
        assert palette.contrast(theme.TEXT, ground) >= 7 and palette.contrast(theme.TEXT_2, ground) >= 4.5
    white = re.findall(r"[^{}]*\{[^{}]*(?<!-)color: #fff(?:fff)?\b", theme.STYLESHEET, re.I)
    assert white
    assert all('role="title"' in rule for rule in white)


def test_the_visual_page_has_the_same_ink():
    css = (Path(main_window.__file__).parents[1] / "visual" / "web" / "board.css").read_text(encoding="utf-8")
    for name, ink in (("title", "#fff"), ("text", theme.TEXT), ("soft", theme.TEXT_2), ("dim", theme.MUTED)):
        assert f"--{name}:{ink.lower()};" in css
    assert not re.search(r"[{;]color:#(?:fff(?:fff)?|f[0-9a-f]f[0-9a-f]f[0-9a-f])\b", css)


# -- the open note on the map --------------------------------------------------------------------------------------------------
def test_the_open_note_keeps_its_links(qapp, alive, page):  # noqa: F811
    m = alive
    i = m._at_path["Career.md"]
    m.choose("Career.md")
    assert m.held == i and m._focus == i and m._links == m.graph.around(i) and m.anim.track("lit").target == 1.0
    other = m._at_path["Food.md"]
    m._enter(other)
    assert m._focus == other                                                   # the pointer comes first ...
    m._enter(-1)
    assert m._focus == i and m.anim.track("lit").target == 1.0                  # ... and then it is the open note's turn again


def test_a_click_on_the_ground_lets_the_links_go_and_brings_them_back(qapp, alive):
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest

    m = alive
    m.choose("Career.md")
    ground = next(QPoint(x, y) for x in range(4, m.width(), 9) for y in range(4, m.height() // 2, 9) if m.hit(QPoint(x, y).toPointF()) < 0)
    QTest.mouseClick(m, Qt.MouseButton.LeftButton, pos=ground)
    assert m.held == -1 and m.anim.track("lit").target == 0.0
    QTest.mouseClick(m, Qt.MouseButton.LeftButton, pos=ground)
    assert m.held == m._at_path["Career.md"] and m.anim.track("lit").target == 1.0
    assert KP
