"""The chat section, refined (0.36): what the owner sees in the chat panel reads as intended.

Fixture evidence only (offscreen window, a temporary data dir, no model)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument

from test_cortex_ui import TS, services  # noqa: F401  (Services on a temporary data dir)
from test_overhaul_07 import window  # noqa: F401  (the shared window fixture)


def shown(label) -> str:
    """The text a label shows: its markup rendered when it is rich text, as it is when plain."""
    if label.textFormat() == Qt.TextFormat.PlainText:
        return label.text()
    doc = QTextDocument()
    doc.setHtml(label.text())
    return doc.toPlainText()


def test_the_chat_status_shows_its_models_link_as_a_link(qapp, window):  # noqa: F811
    # offscreen snapshot, 0.35: the hint read 'to chat: <a href="models" style="color:#9BDFFF; ...">Open Models</a>'
    win, services = window
    services.config.set("reasoning.mode", "disabled")
    win.chat._update_status()
    detail = win.chat.status_detail
    assert detail.textFormat() == Qt.TextFormat.RichText
    assert shown(detail).endswith("to chat: Open Models") and "<a" not in shown(detail)


def test_the_chat_status_shows_names_as_text(qapp, window):  # noqa: F811
    win, services = window
    services.config.set("reasoning.mode", "api")
    services.config.set("reasoning.api_profiles", [{"id": "p1", "name": "Lab <b>box</b>", "base_url":
                                                    "http://127.0.0.1:8080/v1", "model": "m<1>"}])
    services.config.set("reasoning.active_api_profile", "p1")
    win.chat._update_status()
    text = shown(win.chat.status_detail)
    assert "Lab <b>box</b>" in text and "m<1>" in text


LINES = ["Ice floating, good one.", "I'm on the hydrogen bonds now.", "Now the open lattice."]


def test_each_line_of_the_cortex_is_shown_on_a_line_of_its_own(qapp):
    # 0.35 glued the lines said seconds apart into one italic paragraph
    from arnold.ui.chat_page import MessageBubble

    msg = {"id": "a1", "role": "assistant", "content": "", "status": "streaming", "ts": TS,
           "opener": " ".join(LINES), "opener_lines": LINES, "opener_s": 0.7}
    bubble = MessageBubble(msg, "Arnold")
    assert bubble.opener.text().split("\n") == LINES
    old = MessageBubble({"id": "a2", "role": "assistant", "content": "Hi.", "status": "ok", "ts": TS,
                         "opener": "Let me look that up."}, "Arnold")      # saved before 0.35: no list
    assert old.opener.text() == "Let me look that up."


def test_the_floating_chat_shows_each_line_of_the_cortex_on_a_line_of_its_own(qapp, services):  # noqa: F811
    from PySide6.QtWidgets import QWidget

    from arnold.ui.floating_chat import FloatingChat

    host = QWidget()
    chat = FloatingChat(host, services, lambda _text: True)
    html = chat._html({"id": "a1", "role": "assistant", "content": "", "status": "streaming",
                       "opener": " ".join(LINES), "opener_lines": LINES + ["<b>x</b>"]})
    doc = QTextDocument()
    doc.setHtml(html)
    assert doc.toPlainText().split("\n")[:4] == LINES + ["<b>x</b>"]
    host.deleteLater()


def test_the_debug_copy_shows_what_the_cortex_said_and_when(qapp, window):  # noqa: F811
    # 0.35's "Copy full conversation (debug)" left the Cortex out: no state, no lines, no route
    import json

    from arnold.core.debuglog import conversation_debug

    _win, services = window
    conv = services.chat.conversation
    conv.add("user", "why does ice float?")
    conv.add("assistant", "Ice is less dense.", status="ok", backend="local", opener=" ".join(LINES),
             opener_lines=LINES, opener_times=[0.9, 4.1, 7.0], opener_s=0.9,
             route={"by": "model", "why": "a slow turn (thinking): the Cortex opens", "opener_s": 0.9,
                    "first_word_s": 8.2})
    conv.add("user", "thanks!")
    conv.add("assistant", "You're welcome!", status="ok", by="cortex",
             route={"by": "cortex", "why": "small talk", "opener_s": None, "first_word_s": 0.4})
    text = conversation_debug(services, conv)
    head = json.loads(text.split("```json\n", 1)[1].split("\n```", 1)[0])
    cortex = head["auxiliary"]["cortex"]
    assert cortex["state"] == "no_model" and cortex["enabled"] is True and cortex["narrate"] is True
    assert "  Cortex 0.9 s: Ice floating, good one." in text and "  Cortex 7.0 s: Now the open lattice." in text
    assert "route model: a slow turn (thinking): the Cortex opens" in text and "first word 8.2 s" in text
    assert "answered by the Conversational Cortex (small talk)" in text
