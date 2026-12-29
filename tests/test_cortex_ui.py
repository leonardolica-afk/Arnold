"""The Conversational Cortex, visible: the opener line and footer in the bubble, its Overview node and its
Settings group."""
from __future__ import annotations

import pytest

from helpers import pump

TS = "2026-12-24T10:00:00"
QWEN = {"key": "Qwen/Qwen2.5-1.5B-Instruct-GGUF@" + "a" * 40 + ":qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "repo_id": "Qwen/Qwen2.5-1.5B-Instruct-GGUF", "filename": "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "path": "qwen2.5-1.5b-instruct-q4_k_m.gguf", "size": 1_100_000_000, "parameters": 1.5e9,
        "quant": "Q4_K_M", "architecture": "qwen2", "has_chat_template": True, "added": "2026-12-24"}


@pytest.fixture
def services(qapp, keyring_backend):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services

    s = Services(credentials=CredentialStore(backend=keyring_backend))
    yield s
    s.cortex.server._set_state("stopped")
    s.shutdown()
    pump(qapp, 0.1)


# -- the bubble ---------------------------------------------------------------------------------------
def test_the_bubble_shows_the_opener_apart_from_the_reply(qapp):
    from arnold.ui.chat_page import MessageBubble

    msg = {"id": "a1", "role": "assistant", "content": "", "status": "streaming", "ts": TS,
           "opener": "Let me look that up.", "opener_s": 0.7}
    bubble = MessageBubble(msg, "Arnold")
    assert not bubble.opener.isHidden() and bubble.opener.text() == "Let me look that up."
    msg.update(content="Lula is the president of Brazil.", status="ok")
    bubble.update_from(msg)
    assert "Lula" in bubble.body.text() and "look that up" not in bubble.body.text()
    assert not bubble.opener.isHidden()                       # it stays, apart, above the reply
    assert "first take by the Conversational Cortex · 0.7 s" in bubble.footer.text()
    plain = MessageBubble({"id": "a2", "role": "assistant", "content": "Hi.", "status": "ok", "ts": TS}, "Arnold")
    assert plain.opener.isHidden() and "Conversational Cortex" not in plain.footer.text()


def test_the_bubble_keeps_the_cortexs_lines_apart(qapp):
    from arnold.ui.chat_page import MessageBubble

    lines = ["Ice floating, good one.", "I'm on the hydrogen bonds now.", "Now the open lattice."]
    msg = {"id": "a1", "role": "assistant", "content": "Ice is less dense.", "status": "ok", "ts": TS,
           "opener": " ".join(lines), "opener_lines": lines, "opener_s": 0.7}
    bubble = MessageBubble(msg, "Arnold")
    assert bubble.opener.text() == "\n".join(lines)                # one line each, as they were said
    assert "first take by the Conversational Cortex · 0.7 s" in bubble.footer.text()


def test_the_opener_is_plain_text_never_markup(qapp):
    from PySide6.QtCore import Qt

    from arnold.ui.chat_page import MessageBubble

    bubble = MessageBubble({"id": "a1", "role": "assistant", "content": "", "status": "streaming", "ts": TS,
                            "opener": "One <b>moment</b>."}, "Arnold")
    assert bubble.opener.textFormat() == Qt.TextFormat.PlainText


def test_the_footer_names_the_cortex(qapp):
    from arnold.ui.chat_page import MessageBubble

    bubble = MessageBubble({"id": "a1", "role": "assistant", "content": "Hi! How can I help?", "status": "ok",
                            "ts": TS, "by": "cortex"}, "Arnold")
    assert "quick reply · Conversational Cortex" in bubble.footer.text()
    assert bubble.opener.isHidden()


def test_the_floating_chat_shows_the_opener_escaped_above_the_reply(qapp, services):
    from PySide6.QtWidgets import QWidget

    from arnold.ui.floating_chat import FloatingChat, _Reply

    host = QWidget()
    chat = FloatingChat(host, services, lambda _text: True)
    html = chat._head({"id": "a1", "role": "assistant", "content": "", "status": "streaming",
                       "opener": "One <b>moment</b>."})
    assert "One &lt;b&gt;moment&lt;/b&gt;." in html and "<b>" not in html
    reply = _Reply()
    chat._fill(reply, {"id": "a1", "role": "assistant", "content": "Lula is the president.", "status": "ok",
                       "opener": "Let me look that up."})
    assert "Let me look that up." in reply.head.text() and "Lula" in reply.body.text() and "Lula" not in reply.head.text()
    assert reply.layout().indexOf(reply.head) < reply.layout().indexOf(reply.body)
    host.deleteLater()


# -- the Overview node --------------------------------------------------------------------------------
def test_the_overview_has_a_conversational_cortex_node(qapp, services, monkeypatch):
    from arnold.ui import overview_page as O

    calls = []
    monkeypatch.setattr(services.cortex, "start", lambda: calls.append("start") or (True, ""))
    monkeypatch.setattr(services.cortex, "stop", lambda: calls.append("stop"))
    services.cortex._no_model = True                           # started, and no small chat model was found
    node = {n.id: n for n in O.subsystems(services)}["cortex"]
    assert node.title == "Conversational Cortex" and node.pos == O.DEFAULT_POS["cortex"]
    assert node.status == "No model" and node.state == "warn" and node.color == O.STATE_COLORS["warn"]
    assert [t[1] for t in node.toggles] == ["cortex.small_talk", "cortex.answers", "cortex.openers", "cortex.narrate"]
    acts = dict(node.actions)
    assert {"page": "models", "find": "cortex"} in acts.values()

    services.cortex._no_model = False
    services.cortex.model, services.cortex.device_note = dict(QWEN), "CPU (only 900 MB of GPU memory free)"
    services.cortex.last_route = {"by": "cortex", "why": "small talk", "opener_s": None, "first_word_s": 0.42}
    services.cortex.server._set_state("ready")
    node = {n.id: n for n in O.subsystems(services)}["cortex"]
    assert node.status == "Ready" and node.state == "ok"
    assert "qwen2.5-1.5b-instruct-q4_k_m" in node.engine and "CPU" in node.engine
    facts = dict(node.facts)
    assert facts["Last turn"] == "Conversational Cortex" and facts["Why"] == "small talk"
    assert facts["First word"] == "0.42 s" and "Opener" not in facts
    unload = dict(node.actions)["Unload"]
    unload()
    assert services.config.get("cortex.enabled") is False and calls[-1] == "stop"

    services.cortex.server._set_state("stopped")
    node = {n.id: n for n in O.subsystems(services)}["cortex"]
    assert node.status == "Off" and node.state == "off"
    dict(node.actions)["Load"]()
    assert services.config.get("cortex.enabled") is True and calls[-1] == "start"


def test_the_overview_follows_the_cortex_and_its_last_turn(qapp, services):
    from arnold.ui.overview_page import OverviewPage

    page = OverviewPage(services)

    def node():
        return next(n for n in page.canvas.nodes if n.id == "cortex")

    assert node().status == "Off"
    services.cortex.model = dict(QWEN)
    services.cortex.server._set_state("ready")                 # loaded while the page is open
    pump(qapp, 0.4)
    assert node().status == "Ready"
    services.cortex.last_route = {"by": "cortex", "why": "small talk", "opener_s": None, "first_word_s": 0.3}
    services.chat.busy_changed.emit(False)                     # a turn ended
    pump(qapp, 0.4)
    assert dict(node().facts)["Last turn"] == "Conversational Cortex"
    page.deleteLater()


def test_the_overview_cortex_node_does_not_cover_another(qapp):
    from arnold.ui import overview_page as O

    x, y = O.DEFAULT_POS["cortex"]
    for other, (ox, oy) in O.DEFAULT_POS.items():
        if other != "cortex":
            assert abs(ox - x) > 0.25 or abs(oy - y) > 0.12, other
    assert (abs(x - 0.5) > 0.2 or abs(y - 0.5) > 0.2)          # clear of the CORE in the middle


# -- Settings ------------------------------------------------------------------------------------------
def test_settings_has_a_conversational_cortex_group(qapp, services, monkeypatch):
    from PySide6.QtWidgets import QCheckBox, QComboBox

    from arnold.ui.settings_page import SettingsPage

    monkeypatch.setattr(services.cortex, "restart", lambda: None)
    services.registry._entries[QWEN["key"]] = dict(QWEN)
    page = SettingsPage(services)
    section, box = page._anchors["cortex"]
    assert section == "Reasoning" and box.title() == "Conversational Cortex"
    checks = {c.text(): c for c in box.findChildren(QCheckBox)}
    assert {"Enable the Conversational Cortex", "Answer small talk alone",
            "Answer simple questions alone (the big model is not called)",
            "Give a quick first take while the big model thinks",
            "Say what the big model is on when it takes long"} <= set(checks)
    checks["Answer simple questions alone (the big model is not called)"].setChecked(False)
    assert services.config.get("cortex.answers") is False
    checks["Answer small talk alone"].setChecked(False)
    assert services.config.get("cortex.small_talk") is False
    checks["Say what the big model is on when it takes long"].setChecked(False)
    assert services.config.get("cortex.narrate") is False
    combos = box.findChildren(QComboBox)
    device = next(c for c in combos if c.findData("cpu") >= 0)
    assert [device.itemData(i) for i in range(device.count())] == ["auto", "cpu", "gpu"]
    device.setCurrentIndex(device.findData("cpu"))
    assert services.config.get("cortex.device") == "cpu"
    model = next(c for c in combos if c.findData("") >= 0)
    assert model.findData(QWEN["key"]) >= 0                    # a small chat model on disk can be chosen
    model.setCurrentIndex(model.findData(QWEN["key"]))
    assert services.config.get("cortex.model") == QWEN["key"]
    page.deleteLater()


def test_thinking_effort_defaults_to_medium_and_can_be_changed(qapp, services):
    # model checks, 0.35: at "medium" the 27B and Muse scored 21/21 as at their default ("xhigh"), and Muse spoke
    # its first word after 8.4 s instead of 14.6 s (median)
    from PySide6.QtWidgets import QComboBox

    from arnold.ui.settings_page import SettingsPage

    assert services.config.get("reasoning.effort") == "medium"
    page = SettingsPage(services)
    _section, box = page._anchors["reasoning"]
    effort = next(c for c in box.findChildren(QComboBox) if c.findData("xhigh") >= 0)
    assert [effort.itemData(i) for i in range(effort.count())] == ["none", "low", "medium", "xhigh", ""]
    effort.setCurrentIndex(effort.findData("xhigh"))
    assert services.config.get("reasoning.effort") == "xhigh"
    page.deleteLater()
