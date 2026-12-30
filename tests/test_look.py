"""0.65: the interface's own letters, one scale of corners and colours, settings as rows, placeholders where
things will be, and the outline that stands on screen while Arnold starts."""
from __future__ import annotations

import base64
import re
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QFontInfo, QFontMetricsF, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QComboBox, QLabel, QLineEdit, QListWidget, QPlainTextEdit, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

from arnold.ui import boot, forms, lists, skeleton, theme, typeface
from arnold.ui.kit import Segmented
from arnold.ui.widgets import Choice, OneLine, flow, label
from helpers import pump, wait_until

UI = Path(theme.__file__).parent


@pytest.fixture
def dressed(qapp):
    theme.apply(qapp)
    return qapp


@pytest.fixture
def window(dressed, keyring_backend):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services
    from arnold.ui.main_window import MainWindow

    services = Services(credentials=CredentialStore(backend=keyring_backend))
    services.start(scan_cache=False)
    win = MainWindow(services)
    win.resize(960, 620)                                  # the smallest the window goes
    win.show()
    pump(dressed, 0.1)
    yield win, services
    win.close()
    pump(dressed, 0.1)


# -- letters ----------------------------------------------------------------------------------------------
def test_words_and_code_have_their_own_letters(dressed):
    assert typeface.install() == [typeface.WORDS, typeface.CODE]
    assert QFontInfo(theme.ui_font(14)).family() == "Hubot Sans"
    assert QFontInfo(theme.mono_font(13)).family() == "JetBrains Mono"
    assert QFontInfo(dressed.font()).family() == "Hubot Sans"
    code = QFontMetricsF(theme.mono_font(20))
    assert code.horizontalAdvance("iiii") == pytest.approx(code.horizontalAdvance("WWWW"), abs=0.1)


def test_live_numbers_do_not_wobble(dressed):
    m = QFontMetricsF(theme.number_font(20))
    assert m.horizontalAdvance("1111") == pytest.approx(m.horizontalAdvance("8888"), abs=0.1)


def test_missing_letters_leave_the_systems_own(dressed, monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(typeface, "_read", {})
    assert typeface.install(tmp_path) == []
    assert "not usable" in caplog.text
    assert theme.FONT_FAMILIES[1:] and theme.MONO_FAMILIES[1:]            # what stands in for them


def test_the_name_of_the_settings_is_as_large_as_that_of_any_page(window):
    win, _s = window
    names = {w.text(): w for w in win.settings.findChildren(QLabel) if w.text() == "Settings"}
    assert names["Settings"].property("role") == "title" and names["Settings"].fontInfo().pixelSize() == theme.TITLE


def test_a_thing_arnold_learned_opens_in_memory(window):
    win, s = window
    s.memory.add_memory("The user plays the cello.", status="accepted")
    number = s.memory.add_memory("The user bakes bread.", status="accepted")
    s.memory.add_memory("The user has a grey cat.", status="accepted")
    win.knowledge.navigate.emit({"page": "memory", "memory": number if isinstance(number, int) else number["id"]})
    assert win.stack.currentWidget() is win.memory and "bakes bread" in win.memory.memories.currentItem().text()


# -- one scale ---------------------------------------------------------------------------------------------
STOCK = {  # the default colours of a well-known web toolkit: what made the interface look like every generated page
    "#34D399", "#FBBF24", "#F87171", "#38BDF8", "#A78BFA", "#22D3EE", "#60A5FA", "#818CF8", "#F472B6", "#4ADE80", "#FB923C",
    "#C084FC", "#E879F9", "#2DD4BF", "#94A3B8", "#64748B", "#0EA5E9", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6", "#6366F1"}


def test_no_stock_web_colours_and_only_the_four_corners():
    allowed = {0, 2, 3, 4, theme.R_MARK, theme.R_CONTROL, theme.R_CARD, theme.R_SHEET}
    round_ends = {("chat_page.py", 11), ("kit.py", 13), ("theme.py", 10), ("theme.py", 7)}      # half their height
    assert (theme.R_MARK, theme.R_CONTROL, theme.R_CARD, theme.R_SHEET) == (6, 8, 12, 16)
    odd = []
    for path in sorted(UI.glob("*.py")) + [UI.parent / "models" / "fit.py"]:
        source = path.read_text(encoding="utf-8")
        found = {c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}\b", source)} & STOCK
        assert not found, f"{path.name}: {sorted(found)}"
        for r in re.findall(r"border-radius: (\d+)px", source):
            if int(r) not in allowed and (path.name, int(r)) not in round_ends:
                odd.append((path.name, int(r)))
    assert odd == []


def test_no_shouting_in_the_popups():
    from arnold.ui import kit

    assert all(not heading.isupper() for _, heading in kit.DISCOVER_GROUPS)


# -- rows of settings --------------------------------------------------------------------------------------
def held(widget: QWidget, width: int = 600) -> QWidget:
    holder = QWidget()
    box = QVBoxLayout(holder)
    box.setContentsMargins(0, 0, 0, 0)
    box.addWidget(widget)
    box.addStretch(1)
    holder.resize(width, 500)
    holder.show()
    return holder


def test_a_row_goes_with_its_control_and_a_note_with_its_words(dressed):
    box = forms.Group("Voice")
    name, note = QLineEdit(), label("why", "faint")
    row, told = box.add("Name", name), box.add("", note)
    keep = held(box)
    pump(dressed, 0.02)
    assert row.isVisible() and told.kind == "note"
    name.hide()
    note.setText("")
    pump(dressed, 0.02)
    assert not row.isVisible() and not told.isVisible() and box.first_shown() is None
    name.show()
    note.setText("back")
    pump(dressed, 0.02)
    assert row.isVisible() and told.isVisible() and box.first_shown() is row
    keep.close()


def test_a_switch_turns_wherever_its_row_is_clicked_and_with_the_keyboard(dressed):
    switch = forms.SwitchRow("Speak replies aloud")
    keep = held(switch)
    pump(dressed, 0.02)
    turned = []
    switch.toggled.connect(turned.append)
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton, pos=QPoint(6, switch.height() // 2))           # on the words
    QTest.mouseClick(switch, Qt.MouseButton.LeftButton, pos=QPoint(switch.width() - 6, switch.height() // 2))
    switch.setFocus()
    QTest.keyClick(switch, Qt.Key.Key_Space)
    assert turned == [True, False, True]
    keep.close()


def test_controls_end_on_one_edge(dressed):
    box = forms.Group("Backend")
    choice, number, line = Choice(), QSpinBox(), QLineEdit()
    choice.addItems(["Automatic", "Graphics card only"])
    rows = [box.add(name, field) for name, field in (("Device", choice), ("Threads", number), ("Address", line))]
    keep = held(box, 760)
    pump(dressed, 0.02)
    edge = {w.mapTo(row, QPoint(w.width(), 0)).x() for row, w in zip(rows, (choice, number, line))}
    assert edge == {rows[0].width() - forms.SIDE}
    keep.close()


def test_something_tall_stands_under_its_name(dressed):
    box = forms.Group("Identity")
    notes = QPlainTextEdit()
    row = box.add("Notes", notes)
    keep = held(box)
    pump(dressed, 0.02)
    assert row.kind == "wide" and notes.y() > row.name.y() and notes.width() == row.width() - 2 * forms.SIDE
    keep.close()


def test_every_settings_page_fits_the_smallest_window(dressed, window):
    from arnold.ui.settings_page import SECTIONS

    win, _ = window
    win.show_page("settings", animated=False)
    for i, name in enumerate(SECTIONS):
        win.settings.show_section(name)
        pump(dressed, 0.03)
        page = win.settings.stack.widget(i)
        room = page.viewport().width()
        wide = [(r.name.text() if r.name else "", r.minimumSizeHint().width()) for r in page.body.findChildren(forms.Row)
                if r.minimumSizeHint().width() > room]
        assert not wide and page.body.minimumSizeHint().width() <= room, (name, wide)
        assert page.body.width() <= room, name


def test_a_word_without_an_end_does_not_widen_the_page(dressed):
    box = forms.Group("Files")
    row = box.add("", label("Kept in " + "C:/a-folder-with-a-long-name" * 12, "faint"))
    value = box.add("File", label("x" * 400, "muted"))
    assert row.minimumSizeHint().width() < 450 and value.minimumSizeHint().width() < 450


def test_the_choices_of_the_settings_are_not_cut_in_a_normal_window(dressed, window):
    from arnold.ui.settings_page import SECTIONS

    win, _ = window
    win.resize(1280, 820)
    win.show_page("settings", animated=False)
    for i, name in enumerate(SECTIONS):
        win.settings.show_section(name)
        pump(dressed, 0.03)
        for combo in win.settings.stack.widget(i).findChildren(QComboBox):
            if combo.isVisible() and combo.maximumWidth() == forms.FIELD:
                need = QFontMetricsF(combo.font()).horizontalAdvance(combo.currentText())
                assert need <= combo.width() - 36 or combo.width() >= forms.FIELD - 4, (name, combo.currentText())


# -- small pieces -------------------------------------------------------------------------------------------
def test_a_long_path_gives_way_in_its_middle_and_a_click_copies_all_of_it(dressed):
    path = "C:\\Users\\someone\\AppData\\Local\\Arnold\\models\\a-very-long-folder-name\\model.gguf"
    line = OneLine(path)
    keep = held(line, 260)
    pump(dressed, 0.02)
    shown = QLabel.text(line)
    assert "…" in shown and shown.startswith("C:") and shown.endswith("gguf")
    assert path in line.toolTip() and line.accessibleName() == path
    QTest.mouseClick(line, Qt.MouseButton.LeftButton)
    assert dressed.clipboard().text() == path
    keep.resize(1200, 100)
    pump(dressed, 0.02)
    assert QLabel.text(line) == path
    keep.close()


def test_buttons_break_into_a_second_line(dressed):
    holder = QWidget()
    outer = QVBoxLayout(holder)
    buttons = [QPushButton(t) for t in ("Save profile", "Test connection", "New profile", "Forget stored key")]
    outer.addLayout(flow(*buttons))
    outer.addStretch(1)
    holder.resize(900, 300)
    holder.show()
    pump(dressed, 0.02)
    assert len({b.y() for b in buttons}) == 1
    holder.resize(300, 300)
    pump(dressed, 0.02)
    assert len({b.y() for b in buttons}) > 1
    assert all(b.geometry().right() <= 300 for b in buttons)
    places = [b.geometry() for b in buttons]
    assert not any(a.intersects(b) for i, a in enumerate(places) for b in places[i + 1:])
    buttons[0].hide()                                       # and a hidden one leaves no hole
    pump(dressed, 0.02)
    assert buttons[1].x() == places[0].x()
    holder.close()


def test_a_list_draws_two_lines_and_keeps_plain_text(dressed):
    names = QListWidget()
    names.addItem("Never use emojis.\nlearned · accepted")
    names.addItem("Short")
    lists.two_lines(names)
    names.resize(260, 200)
    names.show()
    pump(dressed, 0.02)
    assert names.item(0).text() == "Never use emojis.\nlearned · accepted"
    assert names.sizeHintForRow(0) > names.sizeHintForRow(1) + 10
    names.close()


# -- placeholders --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("shape", sorted(skeleton.SHAPES))
@pytest.mark.parametrize("width", [240, 640, 1500])
def test_placeholders_stay_inside_their_place(shape, width):
    frames, blocks, height = skeleton.SHAPES[shape](width, 5)
    assert blocks and height > 0
    for x, y, w, h, _r in frames + blocks:
        assert x >= 0 and y >= 0 and w > 0 and h > 0 and y + h <= height + 1
        assert x + w <= width + 1 or width < 400               # at 240 a name may reach past the edge, never at 400


def test_a_placeholder_moves_only_while_it_is_seen(dressed):
    s = skeleton.Skeleton("tiles", 3)
    keep = held(s)
    pump(dressed, 0.02)
    assert s._token is not None and s.height() == s.heightForWidth(s.width())
    s.hide()
    assert s._token is None
    s.show()
    assert s._token is not None
    keep.close()
    pump(dressed, 0.02)
    assert s._token is None


def test_a_placeholder_is_still_with_reduced_motion(dressed, monkeypatch):
    monkeypatch.setattr(skeleton, "reduced_motion", lambda: True)
    s = skeleton.Skeleton("lines", 3)
    keep = held(s)
    pump(dressed, 0.02)
    assert s._token is None
    keep.close()


def placeholders(root: QWidget) -> list:
    return [s for s in root.findChildren(skeleton.Skeleton) if s.isVisibleTo(root)]


def test_discover_shows_placeholders_until_the_answer_comes(dressed, window, monkeypatch):
    win, services = window
    monkeypatch.setattr(services.hub, "search", lambda *a, **k: 7)
    win.show_page("models", animated=False)
    win.models.show_tab("Discover")
    win.models.search()
    pump(dressed, 0.03)
    assert placeholders(win.models)
    services.registry.changed.emit()                             # something else changed meanwhile: they stay
    pump(dressed, 0.03)
    assert placeholders(win.models)
    win.models._on_search(7, {"ok": True, "results": [{"id": "a/b-GGUF", "downloads": 5, "has_chat_template": True}]})
    pump(dressed, 0.03)
    assert not placeholders(win.models) and len(win.models.tiles) == 1
    win.models.search()
    pump(dressed, 0.03)
    assert placeholders(win.models) and not win.models.tiles
    win.models._on_search(7, {"ok": False, "message": "no connection"})
    pump(dressed, 0.03)
    assert not placeholders(win.models) and "no connection" in win.models.search_status.text()


def test_the_list_of_an_apis_models_waits_with_placeholders(dressed, window, monkeypatch):
    win, _ = window
    page = win.settings
    win.show_page("settings", animated=False)
    page.show_section("Reasoning")
    page.p_url.setText("https://api.example.com/v1")
    page.p_key.setText("k" * 12)
    answers = []
    monkeypatch.setattr(page, "_ask_models", lambda url, key, then: answers.append(then))
    page._list_models()
    pump(dressed, 0.02)
    assert not page.p_wait.isHidden() and page.p_models.isHidden()
    answers[0](["big", "small"], None, "")
    pump(dressed, 0.02)
    assert page.p_wait.isHidden() and not page.p_models.isHidden()
    page._list_models()
    answers[1]([], None, "refused")
    pump(dressed, 0.02)
    assert page.p_wait.isHidden() and page.p_models.isHidden() and page.p_test_result.text() == "refused"


# -- the outline while Arnold starts ------------------------------------------------------------------------
def test_the_outline_stands_where_the_window_was(dressed):
    there = QWidget()
    there.setGeometry(60, 50, 700, 480)
    there.show()
    pump(dressed, 0.02)
    saved = base64.b64encode(bytes(there.saveGeometry())).decode()
    there.close()
    o = boot.BootWindow.open({"general": {"geometry": saved, "remember_window": True, "startup_page": "models"}})
    assert o is not None and o.isVisible() and o.size() == QSize(700, 480) and o.page == "models"
    assert not o.testAttribute(Qt.WidgetAttribute.WA_QuitOnClose)
    o.leave()
    assert wait_until(dressed, lambda: not o.isVisible(), 3)


@pytest.mark.parametrize("config", [{}, {"general": None}, {"general": {"geometry": "not a place", "startup_page": 7}},
                                    {"general": {"remember_window": False, "geometry": "AAAA"}}])
def test_the_outline_comes_whatever_the_settings_say(dressed, config):
    o = boot.BootWindow.open(config)
    assert o is not None and o.width() >= 600
    o.grab()
    o.leave()
    assert wait_until(dressed, lambda: not o.isVisible(), 3)


def test_a_failing_outline_never_stops_the_start(dressed, monkeypatch):
    monkeypatch.setattr(boot.BootWindow, "show", lambda self: 1 / 0)
    assert boot.BootWindow.open({}) is None


def test_the_outlines_line_stands_for_work_done(dressed):
    o = boot.BootWindow("home", chat=True)
    o.resize(1200, 760)

    def reach() -> int:
        image = QImage(1200, 760, QImage.Format.Format_RGB32)
        o.render(image)
        y = boot.T.layout.header_h - 1
        return sum(1 for x in range(0, 1200, 4) if image.pixelColor(x, y).lightness() > 120)

    o.show()
    seen = [reach()]
    for _ in range(boot.STEPS * 2):
        o.step()
        seen.append(reach())
    assert seen[0] == 0 and seen == sorted(seen) and seen[1] > 0
    assert seen[boot.STEPS - 1] < 300                       # never full by itself
    o.leave()
    assert wait_until(dressed, lambda: not o.isVisible(), 3)


def test_the_window_reports_its_parts(dressed, keyring_backend):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services
    from arnold.ui.main_window import MainWindow

    services = Services(credentials=CredentialStore(backend=keyring_backend))
    done = []
    win = MainWindow(services, lambda: done.append(1))
    assert 4 <= len(done) <= boot.STEPS
    win.close()


# -- the pages at the smallest window -----------------------------------------------------------------------
def test_the_browser_form_is_not_squeezed(dressed, window):
    win, _ = window
    win.show_page("browser", animated=False)
    pump(dressed, 0.05)
    page = win.browser_page if hasattr(win, "browser_page") else win.stack.currentWidget()
    stack = [page.goal, page.start_url, page.mode, page.router, page.models_line, page.btn_run]
    rects = [QRect(w.mapTo(page, QPoint(0, 0)), w.size()) for w in stack]
    assert all(a.bottom() < b.top() for a, b in zip(rects, rects[1:]))
    assert page.goal.height() >= 70


def test_the_runtime_log_opens_on_request(dressed, window):
    win, _ = window
    win.show_page("models", animated=False)
    win.models.show_tab("Downloaded")
    pump(dressed, 0.03)
    assert not win.models.rt_log.isVisible() and win.models.library.height() > 60
    win.models.rt_log_toggle.click()
    pump(dressed, 0.03)
    assert win.models.rt_log.isVisible()


def test_a_toast_says_what_happened_and_then_the_details(dressed, window):
    win, services = window
    long = "llama-server ended with code 1 while loading. " * 6
    services.notices.post("error", "runtime", "The local model stopped", long, {"page": "models"})
    assert wait_until(dressed, lambda: win.toast.isVisible(), 3)
    assert win.toast.text.text() == "The local model stopped"
    pump(dressed, 0.5)
    assert QLabel.text(win.toast.detail).endswith("…") and win.toast.detail.whole == long.strip()
    assert win.toast.geometry().right() <= win.content.width()


def test_the_kinds_of_picks_are_never_cut(dressed, window):
    win, _ = window
    win.show_page("models", animated=False)
    win.models.open_showcase()
    pump(dressed, 0.05)
    tabs = win.models.findChild(Segmented)
    assert tabs.isVisible()
    for b in tabs.buttons.values():
        assert b.width() >= b.sizeHint().width() and b.geometry().right() <= tabs.width() and b.geometry().bottom() <= tabs.height()
