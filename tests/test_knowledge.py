"""The knowledge vault without its page: notes, files, index, links, watching, and that nobody's words are ever lost."""
import datetime as dt
import os
import threading
import time
from pathlib import Path

import pytest
from helpers import pump, wait_until

from arnold.core.config import ConfigStore
from arnold.knowledge import graph as G
from arnold.knowledge import note as N
from arnold.knowledge.files import Conflict, Files, VaultError, clean
from arnold.knowledge.index import Index, query
from arnold.knowledge.service import Knowledge, default_folder

HOME = """---
type: index
tags: [home]
updated: 2026-12-28
---
# Home

## Work
- [[Career]] and [[Projects/Rocket|the rocket]]

## Life
- [[Food#Bread]]
- [[Nobody wrote this]]
"""
CAREER = """---
type: career
confidence: dated-and-recurring
updated: 2026-01-02
tags: [career, goals]
---
# Career goals

Wants a remote role with a good team.

## Money
Expects 9000 a month.
- [ ] Confirm the salary
"""


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "vault"
    (root / "Projects").mkdir(parents=True)
    (root / ".obsidian").mkdir()
    (root / ".obsidian" / "hidden.md").write_text("secret", encoding="utf-8")
    for name, text in {"Home.md": HOME, "Career.md": CAREER, "Food.md": "# Food\n\n## Bread\nSourdough with rye. #baking\n",
                       "Projects/Rocket.md": "---\nconfidence: confirmed\naliases: [The Big One]\n---\nBurns methane. See [[Career]].\n"}.items():
        (root / name).write_bytes(text.encode())
    return root


@pytest.fixture
def index(folder, tmp_path):
    i = Index(Files(folder, tmp_path / "history"), tmp_path / "index.db")
    i.sync()
    yield i
    i.close()


@pytest.fixture
def vault(qapp, folder, tmp_path):
    cfg = ConfigStore()
    cfg.set("knowledge.path", str(folder))
    k = Knowledge(cfg, data=tmp_path / "data")
    k.seen = []
    k.changed.connect(k.seen.append)
    assert k.start() and wait_until(qapp, lambda: len(k.index.notes) == 4, 5)
    pump(qapp, 0.3)
    k.seen.clear()
    yield k
    k.stop()


# -- a note ---------------------------------------------------------------------------------------------------------
def test_a_note_is_read():
    n = N.parse("a/Career.md", CAREER)
    assert (n.name, n.title, n.folder, n.tags, n.updated) == ("Career", "Career goals", "a", ("career", "goals"), "2026-01-02")
    assert n.confidence == N.DATED and [s.heading for s in n.sections] == ["Career goals", "Money"] and n.todos == ("Confirm the salary",)
    assert n.stale(dt.date(2026, 12, 28)) and not n.stale(dt.date(2026, 1, 20))


@pytest.mark.parametrize("said, kind", [("confirmed", N.CONFIRMED), ("recurring-preference", N.PREFERENCE), ("recurring_preference", N.PREFERENCE), ("inference", N.INFERRED), ("synthesized", N.INFERRED),
                                        ("dated-snapshots", N.DATED), ("recurring-patterns-and-inference", N.MIXED), ("explicit-design-guidance", N.CONFIRMED), ("", N.UNKNOWN), (None, N.UNKNOWN)])
def test_how_sure_a_note_is(said, kind):
    assert N.confidence(said) == kind


def test_links_and_tags_in_code_are_none():
    n = N.parse("a.md", "`[[no]]` [[yes|x]] ![[pic.png]] [md](b%20c.md#h) [web](https://x.org)\n```\n[[no]] #no\n# no heading\n```\n#yes/sub a#b\n")
    assert [(k.target, k.embed, k.wiki) for k in n.links] == [("yes", False, True), ("pic.png", True, True), ("b c.md", False, False)]
    assert n.tags == ("yes/sub",) and [s.heading for s in n.sections] == [""]


def test_broken_front_matter_is_said_and_left_alone():
    n = N.parse("a.md", "---\nfoo: [1, 2\n---\nwords")
    assert n.front == {} and n.front_error and n.sections[0].text == "words"
    assert N.parse("a.md", "---\nx: !!python/object/apply:os.system ['dir']\n---\n").front_error


def test_setting_a_property_changes_one_line():
    assert N.set_front(CAREER, "updated", "2027-01-01") == CAREER.replace("2026-01-02", "2027-01-01")
    assert N.set_front("words", "updated", "x").endswith("words") and N.split_front(N.set_front("words", "updated", "x"))[0] == {"updated": "x"}


# -- files ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("bad", ["../x.md", "/x.md", "C:/x.md", "a/../../x.md", "a\\..\\..\\x.md", ".obsidian/x.md", "con.md", "a//b.md", "x\x00.md", "", " ", "a./b.md", "x.md:stream"])
def test_no_path_leaves_the_vault(folder, bad):
    with pytest.raises(VaultError):
        Files(folder).read(bad)
    with pytest.raises(VaultError):
        Files(folder).write(bad, "x", None)


def test_a_link_that_leads_outside_is_not_followed(folder, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.md").write_text("private", encoding="utf-8")
    import _winapi

    _winapi.CreateJunction(str(outside), str(folder / "door"))
    with pytest.raises(VaultError):
        Files(folder).read("door/x.md")
    assert not any(p.startswith("door") for p, _s in Files(folder).walk())


def test_only_notes_are_written(folder):
    with pytest.raises(VaultError):
        Files(folder).write("run.bat", "x", None)


def test_a_write_that_would_lose_words_is_refused(folder, tmp_path):
    f = Files(folder, tmp_path / "history")
    mine = f.read("Food.md")
    (folder / "Food.md").write_text("# Food\nchanged elsewhere\n", encoding="utf-8")
    with pytest.raises(Conflict) as e:
        f.write("Food.md", "my words", mine.digest)
    assert "changed elsewhere" in e.value.current.text and "changed elsewhere" in f.read("Food.md").text
    f.write("Food.md", "both", e.value.current.digest)
    assert "changed elsewhere" in f.versions("Food.md")[0][1].read_text(encoding="utf-8")          # what it replaced is kept
    with pytest.raises(Conflict):
        f.write("Food.md", "new", None)                                                               # "new" onto one that exists
    (folder / "Food.md").unlink()
    with pytest.raises(Conflict):
        f.write("Food.md", "after a delete", f"{mine.digest}")


def test_line_endings_and_letters_stay_as_they_were(folder):
    raw = b"\xef\xbb\xbf# T\xc3\xadtulo\r\numa linha\r\n"
    (folder / "w.md").write_bytes(raw)
    f = Files(folder)
    t = f.read("w.md")
    assert t.text == "# Título\numa linha\n"
    f.write("w.md", t.text + "mais\n", t.digest)
    assert (folder / "w.md").read_bytes() == raw + b"mais\r\n"
    (folder / "old.md").write_bytes(b"caf\xe9\n")
    t = f.read("old.md")
    f.write("old.md", t.text + "x", t.digest)
    assert (folder / "old.md").read_bytes() == b"caf\xe9\nx"


def test_a_failed_write_leaves_the_note_whole(folder, monkeypatch):
    f = Files(folder)
    t = f.read("Food.md")
    monkeypatch.setattr(os, "replace", lambda *_a: (_ for _ in ()).throw(PermissionError()))
    monkeypatch.setattr(time, "sleep", lambda _s: None)
    with pytest.raises(VaultError):
        f.write("Food.md", "half", t.digest)
    assert f.read("Food.md") == t and not list(folder.glob(".*.tmp"))


def test_deleting_is_moving_to_the_trash(folder):
    f = Files(folder)
    assert f.trash("Food.md") == "Food.md"
    (folder / "Food.md").write_text("again", encoding="utf-8")
    assert f.trash("Food.md") == "Food 2.md" and (folder / ".trash" / "Food.md").exists()
    assert not any("rash" in p for p, _s in f.walk())


# -- index --------------------------------------------------------------------------------------------------------------
def test_links_back_and_forth(index):
    assert index.outgoing("Home.md") == (["Career.md", "Projects/Rocket.md", "Food.md"], ["Nobody wrote this"])
    assert index.backlinks("Career.md") == ["Home.md", "Projects/Rocket.md"]
    assert index.resolve("the big one") == "Projects/Rocket.md" and index.resolve("CAREER") == "Career.md" and index.resolve("nope") == ""


def test_search(index):
    def found(q):
        return [h.path for h in index.search(q)]

    assert found("sourdough") == ["Food.md"] and found("career")[0] == "Career.md"
    assert found("remote salary") == ["Career.md"]                                 # in two sections of one note
    assert found('"good team"') == ["Career.md"] and found('"team good"') == []
    assert found("tag:baking") == ["Food.md"] == found("#baking") and found("folder:projects") == ["Projects/Rocket.md"]
    assert found("confidence:confirmed") == ["Projects/Rocket.md"] and found("career -money") == ["Home.md", "Projects/Rocket.md"][:len(found("career -money"))]
    assert set(found("is:stale")) == {"Career.md"} and found("is:open") == ["Career.md"]
    assert found('") OR (') == [] and found("secret") == []                          # no syntax of the database gets through
    hit = index.search("methane")[0]
    assert "\x02methane\x03" in hit.excerpt.lower()


def test_the_index_is_only_a_copy(folder, tmp_path):
    path = tmp_path / "i.db"
    a = Index(Files(folder), path)
    assert len(a.sync().added) == 4 and not a.sync()
    a.close()
    b = Index(Files(folder), path)                                                   # known at once, nothing read again
    b.load()
    assert len(b.notes) == 4 and not b.sync()
    b.close()
    path.write_bytes(b"no database" * 99)
    c = Index(Files(folder), path)
    assert len(c.sync().added) == 4 and c.search("methane")
    c.close()


def test_a_note_made_during_the_look_is_not_lost(index, folder, monkeypatch):
    real = index.files.walk

    def walk():
        found = list(real())
        (folder / "Late.md").write_text("late", encoding="utf-8")
        index.touch("Late.md")
        return found

    monkeypatch.setattr(index.files, "walk", walk)
    assert not index.sync().removed and "Late.md" in index.notes


def test_only_what_changed_is_read(index, folder, monkeypatch):
    read = []
    real = index.files.read
    monkeypatch.setattr(index.files, "read", lambda rel: read.append(rel) or real(rel))
    (folder / "Food.md").write_text("# Food\nPizza\n", encoding="utf-8")
    assert index.sync().changed == ["Food.md"] and read == ["Food.md"]
    assert index.search("pizza") and not index.search("sourdough")


def test_a_thousand_notes_stay_quick(tmp_path):
    root = tmp_path / "big"
    root.mkdir()
    for i in range(1000):
        (root / f"n{i}.md").write_text(f"# Note {i}\n[[n{(i * 7) % 1000}]] [[n{(i + 1) % 1000}]] word{i % 50} common\n", encoding="utf-8")
    x = Index(Files(root), tmp_path / "i.db")
    x.sync()
    began = time.perf_counter()
    for _ in range(5):
        x.search("common word7")
        x.sync()
    assert (time.perf_counter() - began) / 5 < 0.5
    assert len(x.backlinks("n1.md")) >= 1
    x.close()


# -- a living folder -----------------------------------------------------------------------------------------------------
def test_changes_from_outside_arrive_by_themselves(qapp, vault, folder):
    def heard(what):
        return [x for c in vault.seen for x in getattr(c, what)]

    (folder / "New.md").write_text("Fresh, see [[Career]].", encoding="utf-8")
    assert wait_until(qapp, lambda: "New.md" in heard("added"), 3)
    assert "New.md" in vault.index.backlinks("Career.md") and vault.search("fresh")
    (folder / "New.md").write_text("Other words.", encoding="utf-8")
    assert wait_until(qapp, lambda: "New.md" in heard("changed"), 3) and not vault.search("fresh")
    (folder / "New.md").rename(folder / "Projects" / "Newer.md")
    assert wait_until(qapp, lambda: ("New.md", "Projects/Newer.md") in heard("renamed"), 3) and "New.md" not in heard("removed")
    (folder / "Projects" / "Newer.md").unlink()
    assert wait_until(qapp, lambda: "Projects/Newer.md" in heard("removed"), 3)
    (folder / "Empty").mkdir()
    assert wait_until(qapp, lambda: "Empty" in vault.index.folders, 3)


def test_an_editor_that_writes_beside_and_renames_is_one_change(qapp, vault, folder):
    tmp = folder / "Food.md.tmp"
    tmp.write_text("# Food\nCake\n", encoding="utf-8")
    os.replace(tmp, folder / "Food.md")
    assert wait_until(qapp, lambda: vault.seen, 3)
    pump(qapp, 0.4)
    assert [c.changed for c in vault.seen] == [["Food.md"]]


def test_what_arnold_writes_is_told_once_and_not_echoed(qapp, vault):
    t = vault.read("Food.md")
    vault.write("Food.md", t.text + "Honey.\n", t.digest)
    assert len(vault.seen) == 1 and vault.search("honey")
    pump(qapp, 0.6)
    assert len(vault.seen) == 1


def test_a_rename_takes_the_links_along(qapp, vault, folder):
    assert vault.rename("Career.md", "Projects/My work.md") == 2
    assert "[[My work]]" in (folder / "Home.md").read_text(encoding="utf-8") and "[[My work]]" in (folder / "Projects/Rocket.md").read_text(encoding="utf-8")
    assert set(vault.index.backlinks("Projects/My work.md")) == {"Home.md", "Projects/Rocket.md"}
    vault.rename("Projects", "Work")
    assert "[[Work/Rocket|the rocket]]" in (folder / "Home.md").read_text(encoding="utf-8")
    pump(qapp, 0.5)
    assert len(vault.index.notes) == 4 and "Work" in vault.index.folders
    with pytest.raises(VaultError):
        vault.rename("Food.md", "Home.md")


def test_two_writers_at_once_lose_nothing(vault, folder):
    """Ten threads add a line each and try again after a conflict: every line is there in the end."""
    def add(i):
        while True:
            t = vault.files.read("Food.md")
            try:
                vault.files.write("Food.md", t.text + f"line {i}\n", t.digest)
                return
            except Conflict:
                pass

    threads = [threading.Thread(target=add, args=(i,)) for i in range(10)]
    [t.start() for t in threads]
    [t.join(20) for t in threads]
    text = (folder / "Food.md").read_text(encoding="utf-8")
    assert all(f"line {i}\n" in text for i in range(10))


def test_making_and_deleting(vault, folder):
    rel = vault.create("Ideas", "Projects")
    assert rel == "Projects/Ideas.md" and "# Ideas" in vault.read(rel).text
    with pytest.raises(VaultError):
        vault.create("ideas.md", "Projects")
    vault.delete(rel)
    assert vault.note(rel) is None and (folder / ".trash" / "Ideas.md").exists()


def test_a_missing_folder_is_said(qapp, tmp_path):
    k = Knowledge(ConfigStore(), data=tmp_path)
    assert default_folder() is None and not k.start() and not k.error             # tests never see the real vault
    k.config.set("knowledge.path", str(tmp_path / "nowhere"))
    assert not k.start() and "cannot be found" in k.error


# -- the picture ----------------------------------------------------------------------------------------------------------
def test_the_graph_is_the_vault(index):
    g = G.build(index)
    names = [d.name for d in g.dots]
    assert sorted(names) == ["Career", "Food", "Home", "Nobody wrote this", "Rocket"]
    lines = {(names[a], names[b]) for a, b in g.lines}
    assert lines == {("Home", "Career"), ("Home", "Rocket"), ("Home", "Food"), ("Home", "Nobody wrote this"), ("Rocket", "Career")}
    assert g.groups and G.build(index, missing=False).dots[-1].name == "Rocket"
    spots = G.places(g)
    assert spots == G.places(g) and len(spots) == 5
    assert min(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 for i, a in enumerate(spots) for b in spots[i + 1:]) > 0.4


def test_a_flat_vault_is_grouped_by_its_index_note(tmp_path):
    (tmp_path / "v").mkdir()
    for name, text in {"Home": "---\ntype: index\n---\n# H\n## Work\n[[A]] [[B]]\n## Life\n[[C]]", "A": "a", "B": "b", "C": "c", "D": "d"}.items():
        (tmp_path / "v" / f"{name}.md").write_text(text, encoding="utf-8")
    i = Index(Files(tmp_path / "v"))
    i.sync()
    owner = {"Home.md": "Index", "A.md": "Work", "B.md": "Work", "C.md": "Life", "D.md": "Other notes"}
    assert G.groups(i) == owner
    (tmp_path / "v" / "From Arnold").mkdir()                                         # Arnold's first note, in a folder of its own ...
    (tmp_path / "v" / "From Arnold" / "E.md").write_text("---\nauthor: arnold\n---\n[[A]]", encoding="utf-8")
    i.sync()
    assert G.groups(i) == {**owner, "From Arnold/E.md": G.WROTE}                     # ... leaves the others sorted as they were
    g = G.build(i, facts=[(1, "one", "A.md"), (2, "two", ""), (3, "three", "gone.md")])
    assert [g.dots[f.at].name for f in g.facts] == ["A", "Arnold", "Arnold"] and [d.name for d in g.dots if d.own] == ["E", "Arnold"]
    assert len(G.places(g)) == len(g.dots) and all(g.arnold not in line for line in g.lines)      # its ties are no links of the vault
    i.close()


def test_the_graph_of_many_notes_is_laid_out_in_time():
    g = G.Graph([G.Dot(f"{i}.md", str(i), f"g{i % 6}", 2) for i in range(300)], [(i, (i * 7 + 1) % 300) for i in range(300)], [f"g{k}" for k in range(6)])
    began = time.perf_counter()
    assert len(G.places(g)) == 300 and time.perf_counter() - began < 12


def test_nothing_of_the_vault_can_reach_the_repository():
    root = Path(__file__).resolve().parents[1]
    assert "/Arnold_Personal_Knowledge_Vault/" in (root / ".gitignore").read_text(encoding="utf-8")


def test_paths_are_kept_one_way():
    assert clean("a\\b.md") == "a/b.md"
