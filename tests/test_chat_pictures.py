"""0.95: pictures of the vault in a conversation: shown without web or model, named to the model, taken along by "note this"."""
import json
from types import SimpleNamespace

import pytest
from helpers import wait_until
from PySide6.QtGui import QImage, QPixmap
from test_cortex_chat import cortex_server, world  # noqa: F401
from test_knowledge_mind import index, known, mind, say, vault  # noqa: F401
from test_note_pictures import image_visual, picture
from test_overhaul_07 import window  # noqa: F401

from arnold.knowledge import recall, scribe
from arnold.visual import records


@pytest.fixture
def drawn(mind, known, vault):  # noqa: F811
    mind.s.config.set("visual.mode", "auto")
    note = vault / "Skills.md"
    known.add_pictures("Skills.md", [(picture(300, 200), "Paper lantern", "A paper lantern lit from inside", "Drawn for a test")])
    assert "![[Paper lantern.png]]" in note.read_text(encoding="utf-8")
    return mind


def test_my_own_picture_is_shown_without_web_or_model(qapp, drawn, known):  # noqa: F811
    assert wait_until(qapp, lambda: "Paper lantern" in known.index.text("Skills.md"), 5)
    drawn.s.web_search = False                                                  # it is not asked to be switched on either
    before = len(drawn.model.posts())
    reply, _ = say(qapp, drawn, "show me a picture of a paper lantern")
    assert reply["content"].startswith("From your notes: A paper lantern lit from inside") and len(drawn.model.posts()) == before
    assert reply["knowledge"][0]["path"] == "Skills.md"
    assert wait_until(qapp, lambda: records.of(drawn.chat.conversation.messages[-1]), 5)
    spec = records.of(drawn.chat.conversation.messages[-1])[0]["spec"]
    assert spec["kind"] == "image" and spec["images"][0]["credit"] == "From your note Skills"


def test_the_web_is_meant_when_it_is_named(drawn, known, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(drawn.chat, "_vault_picture", lambda *a: asked.append(a) or True)
    drawn.s.web_search = False
    drawn.chat.send("show me a picture of a paper lantern from the web")
    assert asked == []


def test_a_model_is_told_how_a_picture_is_shown(qapp, drawn, known):  # noqa: F811
    assert wait_until(qapp, lambda: "Paper lantern" in known.index.text("Skills.md"), 5)
    line = "Light it from inside.\n![[Paper lantern.png]]\n[[Career|my work]] ![[Career]]"
    assert recall.tidy(line, 500, True) == "Light it from inside.\n![[Paper lantern.png]]\nmy work Career"
    assert recall.tidy(line, 500) == "Light it from inside.\nPaper lantern.png\nmy work Career"
    given = recall.Passage("a.md", "A", "", "![[Paper lantern.png]]", "confirmed")
    assert "copy that line exactly" in recall.for_core([given]) and "![[" not in recall.for_cortex([given])
    assert "copy that line" not in recall.for_core([recall.Passage("a.md", "A", "", "words", "confirmed")])


def test_note_this_takes_the_pictures_along(qapp, mind, vault):  # noqa: F811
    good = {"title": "Doors", "summary": "Doors are for going through.", "points": ["A door has a frame."], "open": [], "tags": []}
    mind.model.script = ["A door has a frame and two sides.", json.dumps(good)]
    reply, _ = say(qapp, mind, "Explain why a door needs a frame, in detail")
    records.add(reply, records.new(image_visual(2), "web pictures"))
    reply, _ = say(qapp, mind, "note this")
    made = next((vault / scribe.FOLDER).glob("*.md"))
    assert wait_until(qapp, lambda: "![[" in made.read_text(encoding="utf-8"), 5)
    text = made.read_text(encoding="utf-8")
    assert "![[Door 0.jpg]]\n*Door 0. Wikimedia Commons.*" in text and "![[Door 1.jpg]]" in text and "A door has a frame." in text


def test_a_picture_of_a_reply_is_kept_in_a_note(qapp, window, vault):  # noqa: F811
    from arnold.ui.keep_picture import KeepInNote

    win, services = window
    chat = services.chat
    reply = chat.conversation.add("assistant", "Two doors.", status="ok")
    records.add(reply, dict(records.new(image_visual(2), "web pictures"), id="doors"))
    win.chat.keep_requested.emit(reply["id"], "doors")
    assert not win.findChildren(KeepInNote) and services.notices.items()[-1].title.startswith("There is no folder")
    services.config.set("knowledge.path", str(vault))
    services.knowledge.start()
    assert wait_until(qapp, lambda: services.knowledge.ready and services.knowledge.index.notes, 5)
    win.chat.keep_requested.emit(reply["id"], "doors")
    ask = win.findChildren(KeepInNote)[0]
    assert ask.list.item(0).text() == "New note: Doors"
    ask.yes.click()
    assert wait_until(qapp, lambda: any(n.title == "Kept in \u201cDoors\u201d" for n in services.notices.items()), 5)
    text = (vault / "Doors.md").read_text(encoding="utf-8")
    assert "![[Door 0.jpg]]\n*Door 0. Wikimedia Commons.*" in text and "![[Door 1.jpg]]" in text


def test_a_drawing_is_kept_as_it_stands_on_the_stage(qapp, window, monkeypatch):  # noqa: F811
    win, _services = window
    stage = win.stage
    assert stage.picture_of("m", "v") is None                                                # nothing is there
    img = QImage(200, 100, QImage.Format.Format_RGB32)
    img.fill(0x101010)

    class View:                                                                              # a stand-in for the page
        def grab(self):
            return QPixmap.fromImage(img)

    stage.owner, stage.host = {"message_id": "m", "visual_id": "v"}, SimpleNamespace(view=View())
    try:
        monkeypatch.setattr(type(stage), "graphic_visible", True)
        assert stage.picture_of("m", "v") is None                                            # one colour only: no picture came back
        for x in range(100):
            for y in range(100):
                img.setPixel(x, y, 0xffcc00)
        assert stage.picture_of("m", "v").width() >= 200 and stage.picture_of("m", "other") is None
    finally:
        stage.owner = stage.host = None
