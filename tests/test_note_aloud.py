"""0.96: a note is read aloud, or only what is chosen; the page shows how far the voice is, and one button ends it."""
from types import SimpleNamespace

import pytest
from helpers import pump, wait_until
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest

from arnold.knowledge import aloud
from arnold.ui.prose import Prose
from test_knowledge import folder  # noqa: F401 - the made-up vault
from test_knowledge_page import page  # noqa: F401
from test_voice import fake_worker, talk  # noqa: F401 - the director with a stand-in voice

NOTE = """---
type: note
secret: hidden words
---
# A walk

%% nobody hears this %%
The first sentence is about the road. The second one names [[Career|the plan]].

> [!tip] Take water
- [x] Shoes
- [ ] Map ^list1

```python
print("never said")
```
<!-- nor this -->
The ==last== line. Olá 🌍 end.
"""


def test_what_a_reader_does_not_see_is_not_said():
    text = aloud.spoken(NOTE)
    assert len(text) == len(NOTE) and [i for i, c in enumerate(text) if c == "\n"] == [i for i, c in enumerate(NOTE) if c == "\n"]
    for hidden in ("secret", "nobody", "nor this", "[!tip]", "[x]", "[ ]", "^list1", "=="):
        assert hidden not in text
    for said in ("# A walk", "Take water", "Shoes", "Map", " last "):
        assert text.index(said.strip()) == NOTE.index(said.strip())


def test_a_long_note_is_cut_at_empty_lines_and_never_in_a_listing():
    para = "A sentence of a few words. " * 20 + "\n\n"
    text = para * 12 + "```\n" + "x = 1\n\n" * 900 + "```\n\n" + para * 4
    cut = list(aloud.pieces(text, 0, len(text)))
    assert len(cut) >= 4 and "".join(w for _a, w in cut) == text and all(text[a:a + len(w)] == w for a, w in cut)
    assert all(w.count("```") % 2 == 0 for _a, w in cut)
    assert list(aloud.pieces(text, 10, 20)) == [(10, text[10:20])] and list(aloud.pieces("  \n ", 0, 4)) == []


@pytest.fixture
def said(talk, monkeypatch):  # noqa: F811
    """What is sent to the voice, in order."""
    out, real = [], talk.s.voice.speak
    monkeypatch.setattr(talk.s.voice, "speak", lambda text, *a: out.append((text, a[1])) or real(text, *a))
    return SimpleNamespace(s=talk.s, words=out, events=talk.events)


def over(said):
    return not said.s.speech.reading


def test_a_text_is_said_a_few_sentences_ahead(qapp, said):
    d, text = said.s.speech, "One short line. " * 30
    assert d.read("k", aloud.pieces(text, 0, len(text))) and d.reading == "k"
    assert wait_until(qapp, lambda: said.events, 10)
    assert len(said.words) <= 6                                                              # not thirty at once
    assert wait_until(qapp, lambda: d.said() is not None, 5) and text[slice(*d.said())].strip() == "One short line."
    d.stop_speaking()
    made = len(said.words)
    pump(qapp, 0.3)
    assert len(said.words) == made and d.reading == "" and d.said() is None and said.events[-1][0] == "end"


def test_it_ends_by_itself_and_each_language_has_its_voice(qapp, said):
    d = said.s.speech
    parts = [(0, "This is a short one."), (100, "Esta \u00e9 uma frase em portugu\u00eas, para voc\u00ea ouvir.")]
    assert d.read("k", parts)
    assert wait_until(qapp, lambda: over(said), 20)
    assert [e[0] for e in said.events] == ["start", "end"] and len({lang for _t, lang in said.words}) == 2


def test_nothing_to_say_and_a_voice_that_is_off(qapp, said):
    d, wrong = said.s.speech, []
    d.voice_error.connect(wrong.append)
    assert not d.read("k", [(0, "```\ncode\n```")]) and d.reading == "" and not wrong
    said.s.config.set("voice.output", False)
    assert not d.read("k", [(0, "Words.")]) and "off or not ready" in wrong[0]


def test_a_voice_that_fails_is_not_asked_for_ever(qapp, said):
    d, wrong = said.s.speech, []
    d.voice_error.connect(wrong.append)
    assert d.read("k", [(0, "One short line. " * 50)])
    for _ in range(12):
        if d.reading:
            d._on_failed(next(iter(d.utterance.pending)), "broken")
    assert not d.reading and len(wrong) == 1 and len(said.words) < 12


# -- on the page -----------------------------------------------------------------------------------------------------------
@pytest.fixture
def reading(qapp, page, said):  # noqa: F811
    (page.root / "Walk.md").write_text(NOTE, encoding="utf-8")
    assert wait_until(qapp, lambda: "Walk.md" in page.k.index.notes, 5)
    page.note.use_voice(said.s.speech)
    page.open_note("Walk.md")
    pump(qapp, 0.1)
    return SimpleNamespace(p=page, note=page.note, d=said.s.speech, words=said.words)


def test_the_button_reads_the_note_and_ends_it(qapp, reading):
    r = reading
    assert r.note.speak.isVisible() and r.note.speak.icon_name == "speaker"
    QTest.mouseClick(r.note.speak, Qt.MouseButton.LeftButton)
    assert r.d.reading == "note:Walk.md" and r.note.speak.icon_name == "stop"
    assert wait_until(qapp, lambda: any(v.heard for v in r.note.reader._views), 10)          # the words brighten with the voice
    QTest.mouseClick(r.note.speak, Qt.MouseButton.LeftButton)
    assert not r.d.reading and r.note.speak.icon_name == "speaker" and all(v.heard is None for v in r.note.reader._views)


def test_all_of_it_is_said_and_the_page_is_as_before(qapp, reading):
    r = reading
    r.note.read_aloud()
    assert wait_until(qapp, lambda: not r.d.reading, 40)
    pump(qapp, 0.2)
    told = " ".join(t for t, _l in r.words)
    assert told.startswith("A walk") and "names the plan" in told and "Take water" in told and "last line" in told
    assert not any(x in told for x in ("hidden", "nobody", "never said", "nor this", "tip"))
    assert r.note.speak.icon_name == "speaker" and all(v.heard is None for v in r.note.reader._views) and not r.note._voice_timer.isActive()


def test_a_place_in_the_note_is_found_on_the_page(qapp, reading):
    reader = reading.note.reader
    view = reader._views[0]
    for words in ("second one", "Take water", "end."):
        reader.set_heard(NOTE.index(words), False)
        assert view.raw[view.heard:].startswith(words)
    reader.set_heard(NOTE.index("Career"), False)                                            # inside the link
    assert view.raw[:view.heard].rstrip().endswith(")") or "[" in view.raw[view.heard - 12:view.heard]
    reader.set_heard(None)
    assert view.heard is None


def test_only_what_is_chosen_while_writing(qapp, reading):
    r = reading
    r.note.modes.select("edit")
    t = r.note.text
    c = t.document().find("The second one")
    c.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
    t.setTextCursor(c)
    r.note.read_aloud()
    assert wait_until(qapp, lambda: t.extraSelections(), 10)
    assert t.extraSelections()[0].cursor.selectedText().startswith("The second one names")
    assert wait_until(qapp, lambda: not r.d.reading, 20)
    pump(qapp, 0.2)
    assert [w for w, _l in r.words] == ["The second one names the plan."] and t.extraSelections() == []
    c = t.document().find("end.")                                                            # after a letter that is two in Qt
    t.setTextCursor(c)
    r.note.read_aloud()
    assert r.words[-1][0] == "end."


def test_only_what_is_chosen_while_reading(qapp, reading):
    r = reading
    prose = next(x for x in r.note.reader.findChildren(Prose) if "first sentence" in x.text())
    prose.select_all()
    chosen = prose.chosen_text()
    QTest.mouseClick(r.note.speak, Qt.MouseButton.LeftButton)                                # the button does not take the choice away
    assert prose.chosen_text() == chosen and r.d.reading == "words"
    pump(qapp, 0.2)
    assert all(v.heard is None for v in r.note.reader._views)                                # the rest of the note does not turn pale
    r.note.read_aloud()
    assert not r.d.reading


def test_another_note_or_a_change_does_not_confuse_the_page(qapp, reading):
    r = reading
    r.note.read_aloud()
    assert wait_until(qapp, lambda: any(v.heard for v in r.note.reader._views), 10)
    r.p.open_note("Home.md")
    pump(qapp, 0.2)
    assert r.d.reading and all(v.heard is None for v in r.note.reader._views) and r.note.speak.icon_name == "stop"
    r.note.read_aloud()
    assert not r.d.reading


def test_without_a_voice_there_is_no_button(page):  # noqa: F811
    assert not page.note.speak.isVisible()
