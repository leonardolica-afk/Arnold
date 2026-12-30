"""What the user sees of background work: cards on their way, the light on a new one, the bell, Settings."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QVBoxLayout, QWidget

from arnold.llm.endpoints import PROVIDERS, chat_models
from arnold.ui.visual_cards import VisualStrip, written_by
from arnold.visual import records
from arnold.visual.studio import WORKING, Piece
from helpers import FakeOpenAI, pump, wait_until
from test_visual_ui import add_visual_message, fixture, win  # noqa: F401 (the window fixture)

MADE = {"by": "frontier", "model": "API · Gemini (gemini-pro)", "level": 3, "why": "a whole design~um projeto inteiro", "seconds": 14.2, "remote": True}


@pytest.fixture
def strip(qapp):
    host = QWidget()
    QVBoxLayout(host).addWidget(s := VisualStrip())
    host.resize(420, 300)
    host.show()
    yield s
    host.close()


def test_a_card_says_what_is_new_and_what_left_this_computer(qapp, strip):
    record = {**records.new(fixture("graph"), "model", "v1"), "new": True, "made": MADE}
    strip.set_visuals([record, records.new(fixture("chart"), "model", "v2")])
    card, plain = strip.cards["v1"], strip.cards["v2"]
    assert card.new and "new" in card.meta.split(" · ") and "Gemini (gemini-pro)" in card.meta
    assert card.toolTip() == "Written by Gemini (gemini-pro) in 14 s (a whole design)"
    assert not plain.new and "new" not in plain.meta and plain.toolTip() == ""
    record.pop("new")
    strip.set_visuals([record, records.new(fixture("chart"), "model", "v2")])
    assert strip.cards["v1"] is card and not card.new and "new" not in card.meta.split(" · ")      # the same card, its light out


def test_who_wrote_it_in_words():
    assert written_by({}) == "" and written_by({"by": "none"}) == ""
    assert written_by(dict(MADE, model="Local · Qwen3.8 27B", seconds=0.4), True) == "Escrito por Qwen3.8 27B (um projeto inteiro)"


def test_a_prepared_visual_can_be_sent_away(qapp, strip):
    gone = []
    strip.dismissed.connect(lambda: gone.append(1))
    strip.set_pending("Drawing a visual…", "Flow chart")
    assert not strip.pending.dismissable
    strip.set_pending("Preparing a lesson", "3 so far", True)
    pump(qapp, 0.05)
    spot = strip.pending._cross().center().toPoint()
    QTest.mouseMove(strip.pending, spot)
    QTest.mouseClick(strip.pending, Qt.MouseButton.LeftButton, pos=QPoint(60, 20))
    assert not gone
    QTest.mouseClick(strip.pending, Qt.MouseButton.LeftButton, pos=spot)
    assert gone == [1]
    assert strip.pending._cross().contains(QPointF(spot))


def test_the_reply_shows_how_far_its_background_work_is(qapp, win):
    message = add_visual_message(win, fixture("graph"))
    chat, desk = win.s.chat, win.s.chat.desk
    chat.message_added.emit(message)
    strip = win.w.chat._bubbles[message["id"]].visuals
    desk.quiet = lambda _p=None: False
    piece = Piece(chat.conversation.id, message["id"], "motion", "How do tides work?", "…")
    desk.studio.pieces.append(piece)
    desk.studio.changed.emit(message["id"])
    assert strip.pending.text() == "Next: an animation In the background, when the model is free"
    piece.state, piece.written, piece.last = WORKING, 4, "The Moon pulls"
    desk.studio.changed.emit(message["id"])
    assert strip.pending.text() == "Preparing an animation 4 so far · The Moon pulls"
    win.w.chat._rebuild()                                                        # the conversation was opened again
    strip = win.w.chat._bubbles[message["id"]].visuals
    assert strip.pending is not None and strip.pending.dismissable
    strip.pending.dismissed.emit()
    assert strip.pending is None and desk.studio.pieces == []


def test_the_drawing_card_counts_what_is_written(qapp, win):
    message = add_visual_message(win, fixture("graph"))
    chat = win.s.chat
    chat.message_added.emit(message)
    chat._visual_job = {"conversation_id": chat.conversation.id, "message_id": message["id"], "plan": None}
    chat.visual_busy.emit(True)
    pending = win.w.chat._bubbles[message["id"]].visuals.pending
    before = pending.text()
    chat.composer.written.emit(message["id"], 5, "Condenser")
    assert "5 so far · Condenser" not in before and pending.text().endswith("5 so far · Condenser")
    chat._end_visual_job()
    assert win.w.chat._bubbles[message["id"]].visuals.pending is None


def test_the_bell_opens_a_finished_visual_in_its_conversation(qapp, win):
    message = add_visual_message(win, fixture("graph"))
    message["visual"]["new"] = True
    chat = win.s.chat
    chat._save()
    first = chat.conversation.id
    chat.new_conversation()
    chat.desk.finished.emit(first, message["id"], "v1", "Why the tides come twice", True)
    notice = win.s.notices.items()[-1]
    assert notice.title == "Ready: Why the tides come twice" and notice.target["action"] == "Open it"
    win.w.show_page("settings")
    assert win.w.open_target(notice.target)
    assert chat.conversation.id == first and win.w.stack.currentWidget() is win.w.home
    assert wait_until(qapp, lambda: win.stage.graphic_visible, 3)
    assert not records.find(chat.conversation.find(message["id"]), "v1").get("new")          # looked at
    chat.delete_current()
    assert win.w.open_target(notice.target) is False


def test_a_visual_made_unasked_moves_nothing_on_the_stage(qapp, win):
    message = add_visual_message(win, fixture("graph"))
    win.s.chat.visual_waiting.emit(win.s.chat.conversation.id, message["id"], "v1")
    pump(qapp, 0.1)
    assert not win.stage.graphic_visible and not win.stage.preparing


# -- Settings ----------------------------------------------------------------------------------------------------------
def test_the_writer_of_complex_visuals_is_chosen_from_the_profiles(qapp, win):
    page, cfg = win.w.settings, win.s.config
    assert page.frontier.count() == 1 and page.frontier.currentData() == ""
    profile = cfg.upsert_api_profile({"name": "Gemini", "base_url": PROVIDERS[0][1], "model": "gemini-pro"})
    assert page.frontier.count() == 2
    page.frontier.setCurrentIndex(1)
    assert cfg.get("visual.frontier_profile") == profile["id"]
    assert "without your name" in page.frontier_note.text() and "Gemini" in page.frontier_note.text()
    cfg.remove_api_profile(profile["id"])
    assert page.frontier.count() == 1 and page.frontier.currentIndex() == 0 and cfg.get("visual.frontier_profile") == ""


def test_a_provider_fills_in_its_address_and_lists_its_models(qapp, win):
    page, server = win.w.settings, FakeOpenAI()
    try:
        page._new_profile()
        page.p_provider.setCurrentIndex(1)
        page.p_provider.activated.emit(1)
        assert page.p_url.text() == PROVIDERS[0][1] and page.p_name.text() == "Google"
        page.p_url.setText(server.url)
        assert page.p_provider.currentIndex() == 0                               # another server
        page.p_key.setText("k-123")
        page._list_models()
        assert wait_until(qapp, lambda: page.p_models.count() == 1, 5)
        asked = server.requests[-1]
        assert asked["method"] == "GET" and asked["headers"]["Authorization"] == "Bearer k-123" and server.posts() == []
        page.p_model.textEdited.emit("other")
        assert page.p_models.item(0).isHidden()
        page.p_model.textEdited.emit("FAKE")
        assert not page.p_models.item(0).isHidden() and not page.p_models.isHidden()
        page.p_models.itemClicked.emit(page.p_models.item(0))
        assert page.p_model.text() == "fake-model" and page.p_models.isHidden()
    finally:
        server.close()


def test_only_models_that_chat_are_offered():
    listing = {"data": [{"id": "models/gemini-3.8-flash"}, {"id": "models/gemini-embedding-001"}, {"id": "models/imagen-4"}, {"id": "gpt-x"},
                        {"id": "whisper-1"}, {}, "?"]}
    assert chat_models(listing) == ["gemini-3.8-flash", "gpt-x"]
    assert chat_models(None) == [] and chat_models({"data": "?"}) == []
