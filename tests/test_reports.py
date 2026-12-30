"""Every version since 0.70 has a report (record/reports/): what was done, why, how it was checked, and pictures to explain it with."""
from pathlib import Path

import pytest

from arnold.core import about
from arnold.record import anatomy, entries, reports, speak
from arnold.record.library import Library
from arnold.visual.spec import checked_proposal

ROOT = Path(__file__).resolve().parents[1]
WANTED = [v for v, _d, _n in about.CHANGELOG if anatomy.key(v) >= anatomy.key(reports.FIRST)]


def test_every_version_since_the_first_report_has_one():
    """Write it with the project's skill ``version-report`` (.claude/skills/version-report/SKILL.md)."""
    assert set(reports.every()) == set(WANTED), "missing or left over: " + ", ".join(set(reports.every()) ^ set(WANTED))


@pytest.mark.parametrize("ver", WANTED)
def test_a_report_is_complete(ver):
    r = reports.every()[ver]
    assert r.version == ver and len(r.deep) >= 400 and r.before and r.why and r.cost and r.checked
    assert r.files and all((ROOT / f).exists() for f in r.files)
    assert "://" not in r.deep + r.checked


@pytest.mark.parametrize("ver", WANTED)
def test_a_report_has_pictures_that_explain_it(ver):
    made = [make() for make in reports.every()[ver].draw]
    assert len(made) >= 3 and len({s["kind"] for s in made}) >= 2                # not the same picture three times
    assert made[0]["kind"] == "system"                                              # first how it works, with a walk through it
    assert made[0].get("modes") and all(len(m["steps"]) >= 3 for m in made[0]["modes"])
    assert all(checked_proposal(s) == s for s in made)
    titles = [s["title"] for s in entries.by_id()[f"version.{ver}"].visuals]
    assert len(set(titles)) == len(titles) == len(made) + 2                         # with what it changed, and all of Arnold on that day


@pytest.mark.parametrize("ver", WANTED)
def test_arnold_explains_a_version_from_its_report(ver):
    library = Library()
    try:
        r = reports.every()[ver]
        assert speak.find(f"what changed in {ver}?", library).entries[0].id == f"version.{ver}"
        told = speak.for_core(f"what changed in {ver}, technically?", library)
        assert r.deep[:80] in told and "How it was checked" in entries.by_id()[f"version.{ver}"].deep
        drawn = [v["title"] for v in speak.views(f"what changed in {ver}?", library)]
        assert drawn[0] == r.draw[0]()["title"]
    finally:
        library.close()


def test_an_older_version_is_as_it_was():
    e = entries.by_id()["version.0.33"]
    assert not e.deep and len(e.draw) == 2
