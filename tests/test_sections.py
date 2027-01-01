"""Every change belongs to a section (0.84): the Updates page, both minds and the diagrams read the same table."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from arnold.core import about
from arnold.record import entries, sections, speak
from arnold.record.library import Library
from arnold.visual.spec import checked_proposal


@pytest.fixture(scope="module")
def lib():
    library = Library()
    yield library
    library.close()


def test_every_note_of_every_version_has_a_section():
    """A new version adds a line to ``record/sections.py``, one letter per note."""
    assert list(sections.OF) == [v for v, _d, _n in about.CHANGELOG]
    wrong = {v: (len(sections.OF[v]), len(n)) for v, _d, n in about.CHANGELOG if len(sections.OF[v]) != len(n)}
    assert not wrong and set("".join(sections.OF.values())) <= set(sections.SECTIONS)


def test_a_version_is_told_section_by_section_and_loses_nothing():
    for ver, _date, notes in about.CHANGELOG:
        told = sections.grouped(ver, notes)
        assert sorted(n for _name, group in told for n in group) == sorted(notes)
        assert len({name for name, _g in told}) == len(told)
    plain = entries.by_id()["version.0.83"].plain
    assert plain.startswith("Interface:\n- ") and "\nFixes:\n- Moving the pointer" in plain


def test_a_version_nobody_sorted_is_still_told():
    assert sections.grouped("9.99", ["one", "two"]) == [("Changes", ["one", "two"])]


@pytest.mark.parametrize("text, ident", [
    ("what changed in your interface lately?", "ui"), ("show me your latest UI improvements", "ui"), ("what are your newest core function updates?", "core"),
    ("which bugs were fixed recently?", "fix"), ("quais as novidades da sua interface?", "ui"), ("what performance improvements did you get?", "speed"),
    ("show the latest updates of your visual engine", "visual"), ("what security updates did you get?", "guard")])
def test_a_question_about_the_changes_of_one_section_is_understood(text, ident):
    assert sections.asked(text) == ident


@pytest.mark.parametrize("text", ["what changed in 0.80?", "tell me about your latest updates", "how does your interface work?", "what is a security update?",
                                  "fix the chart", "why was the bridge fixed?", "show me the performance of tesla stock"])
def test_other_questions_name_no_section(text):
    assert sections.asked(text) == ""


def test_the_minds_are_told_the_newest_changes_of_the_section(lib):
    told = speak.for_core("show me your latest UI improvements", lib)
    newest = [(v, n) for v, _d, notes in about.CHANGELOG for n, letter in zip(notes, sections.OF[v]) if letter == "U"][:8]       # (0.83 was written here and became too old for the room)
    assert "Interface" in told and all(f"- {v} (" in told and n[:60] in told for v, n in newest)
    assert len(told) <= speak.CORE_ROOM


def test_the_sections_draw_themselves(lib):
    line, share = sections.timeline("ui"), sections.chart()
    assert checked_proposal(line) == line and checked_proposal(share) == share and len(line["events"]) <= about.TIMELINE_MAX
    assert line["title"] in [v["title"] for v in speak.views("show me your latest UI improvements", lib)]
    for ident in sections.IDS:
        spec = sections.timeline(ident)
        assert spec is None or checked_proposal(spec) == spec


def test_the_newest_version_is_drawn_by_section():
    spec = about.visual_spec("show me more about your latest updates")
    names = [n["label"] for n in spec["nodes"]]
    first = sections.grouped(about.VERSION, about.CHANGELOG[0][2])
    assert checked_proposal(spec) == spec and all(name in names for name, _g in first)


def test_the_updates_page_shows_one_section_at_a_time(qapp, isolated_data_dir):
    from arnold.ui.updates_page import UpdatesPage
    from arnold.core.config import ConfigStore

    page = UpdatesPage(SimpleNamespace(config=ConfigStore(), record=None))
    page.refresh()                                        # as when it is first looked at; versions are its first shelf
    everything = page.list.count()
    page.section.setCurrentIndex(page.section.findData("guard"))
    shown = [page.list.item(i).text().split(":")[0] for i in range(page.list.count())]
    assert 0 < len(shown) < everything and all("G" in sections.OF[v] for v in shown)
    page.open_entry("version.0.83")                       # from the chat: whatever was filtered, it is found
    assert page.entry.id == "version.0.83" and page.section.currentData() == ""
    page.tabs.select("decision")
    assert page.section.isHidden()
    page.deleteLater()
