"""The brain keeps what is crucial and stays under its size (0.42).

The owner: "Brain file can have a max size of 10GB for now, it stores sort of everything that is crucial, and
dynamically deletes non used or non important information." ``.Brain`` holds the identity and ``arnold.db``
(the event log and the memories). When it nears its cap it forgets, least needed first: memories the user
already forgot or replaced, then the events that matter least (a failed reply before a task's start, a reply
before what the user said), the least used and the oldest first. It never forgets what the user's facts and
rules came from, those facts and rules, the memories awaiting review, its own version record, or the last day."""
from __future__ import annotations

import datetime as dt
import sqlite3

import pytest

from arnold.core import memory as M
from arnold.core.memory import MemoryStore

KB = 1024


def _ago(days: float) -> str:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).replace(microsecond=0).isoformat()


def _fill(store: MemoryStore, count: int, days: float = 60, kind: str = "chat.assistant", size: int = 1500,
          conversation: str = "c-old") -> list[int]:
    ids = []                                                            # oldest first, as they happened
    for i in range(count):
        ids.append(store.append_event(kind, f"reply {i} " + "lorem ipsum dolor sit amet " * (size // 27),
                                      conversation_id=conversation, ts=_ago(days - i / 100_000)))
    return ids


def _alive(store: MemoryStore, ids) -> set[int]:
    marks = ",".join("?" * len(ids))
    return {r[0] for r in store._db.execute(f"SELECT id FROM events WHERE id IN ({marks})", list(ids))}


@pytest.fixture
def small(tmp_path):
    store = MemoryStore(tmp_path / "arnold.db", max_bytes=0)         # no cap while it is filled
    yield store
    store.close()


def test_the_brain_is_capped_at_ten_gigabytes_by_default(tmp_path):
    from arnold.core.config import ConfigStore

    assert M.BRAIN_MAX_BYTES == 10 * 1024 ** 3 and 0.8 <= M.PRUNE_TO < M.PRUNE_AT <= 1
    store = MemoryStore(tmp_path / "arnold.db")
    assert store.max_bytes == M.BRAIN_MAX_BYTES
    assert 0 < store.brain_bytes() < 1024 ** 2
    store.close()
    assert ConfigStore().get("memory.brain_max_gb") == 10


def test_only_the_brains_own_files_count(tmp_path):
    store = MemoryStore(tmp_path / "arnold.db", max_bytes=0)
    alone = store.brain_bytes()
    (tmp_path / "arnold.brain").write_bytes(b"x" * 5000)                 # the identity counts
    (tmp_path / "holiday-backup.zip").write_bytes(b"x" * 300_000)        # a file the user put there does not
    (tmp_path / "arnold.db.bak").write_bytes(b"x" * 300_000)
    assert store.brain_bytes() == alone + 5000
    store.close()


def test_arnold_starts_with_the_cap_from_the_settings(qapp, keyring_backend):
    import arnold.services as services_mod
    from arnold.core.config import ConfigStore
    from arnold.core.credentials import CredentialStore

    ConfigStore().set("memory.brain_max_gb", 2)
    s = services_mod.Services(credentials=CredentialStore(backend=keyring_backend))
    try:
        assert s.memory.max_bytes == 2 * 1024 ** 3
    finally:
        s.shutdown()


def test_the_cap_is_set_in_settings_and_applies_at_once(qapp, keyring_backend):
    from PySide6.QtWidgets import QSpinBox

    import arnold.services as services_mod
    from arnold.core.credentials import CredentialStore
    from arnold.ui.settings_page import SettingsPage
    from helpers import pump

    s = services_mod.Services(credentials=CredentialStore(backend=keyring_backend))
    try:
        page = SettingsPage(s)
        spin = next(sp for sp in page.findChildren(QSpinBox) if sp.suffix() == " GB")
        assert spin.value() == 10 and spin.minimum() >= 1
        spin.setValue(3)
        assert s.config.get("memory.brain_max_gb") == 3 and s.memory.max_bytes == 3 * 1024 ** 3
        page.deleteLater()
    finally:
        s.cortex.server._set_state("stopped")
        s.shutdown()
        pump(qapp, 0.1)


def test_a_brain_over_its_cap_forgets_until_it_fits(small):
    _fill(small, 600)
    full = small.brain_bytes()
    small.max_bytes = int(full / 0.95)                                  # 95% full: under 98%, nothing to do
    assert small.forget_to_fit() == {}
    small.max_bytes = int(full * 0.6)
    done = small.forget_to_fit(time_budget=30)
    assert done["events"] > 0 and done["before"] == full
    assert small.brain_bytes() <= small.max_bytes * M.PRUNE_TO
    assert done["after"] == small.brain_bytes()
    assert small.stats()["events"] >= 600 * 0.4                         # it forgot what it had to, not all


def test_it_forgets_least_needed_first_and_never_more_than_it_must(small):
    ids = _fill(small, 400)
    small.max_bytes = int(small.brain_bytes() * 0.9)
    small.forget_to_fit(time_budget=30)
    left = sorted(_alive(small, ids))
    assert left and left == ids[-len(left):]                            # the oldest replies went first
    assert len(left) > 400 * 0.7                                         # about 10-20% of them, not half


def test_what_matters_least_goes_first(small):
    same_age = 75                                                       # mid-month: one age bucket
    failed = [small.append_event("chat.assistant", "", conversation_id="c", ts=_ago(same_age), ref=f"f{i}",
                                 payload={"status": "error"}) for i in range(80)]
    started = _fill(small, 80, same_age, kind="task.created", size=300)
    replies = _fill(small, 80, same_age, kind="chat.assistant", size=300)
    said = _fill(small, 80, same_age, kind="chat.user", size=300)
    small.max_bytes = int(small.brain_bytes() * 0.93)
    small.forget_to_fit(time_budget=30)
    assert not _alive(small, failed)                                     # a failed reply keeps nothing
    assert _alive(small, said) == set(said)                              # what the user said stays longest
    assert len(_alive(small, started)) <= len(_alive(small, replies))


def test_a_used_record_outlives_an_unused_one(small):
    unused = _fill(small, 200, 100)
    used = _fill(small, 200, 100)
    small.mark_used(events=used)
    small.max_bytes = int(small.brain_bytes() * 0.8)
    small.forget_to_fit(time_budget=30)
    assert len(_alive(small, used)) == 200 and len(_alive(small, unused)) < 200


def test_it_never_forgets_what_is_crucial(small):
    told = small.append_event("chat.user", "My name is Sam and I live in Lisbon.", conversation_id="c-old",
                              ts=_ago(400))
    fact = small.add_memory("The user lives in Lisbon.", sources=[told], status="accepted")
    asked = small.append_event("chat.user", "Remember that I like tea.", conversation_id="c-old", ts=_ago(400))
    pending = small.add_memory("The user likes tea.", sources=[asked], status="proposed")
    small.note_version("0.41")
    today = _fill(small, 20, days=0.01, conversation="c-now")
    _fill(small, 300, 200)
    small.max_bytes = 4 * KB                                             # far below what is crucial
    small.forget_to_fit(time_budget=30)
    assert _alive(small, [told, asked]) == {told, asked}
    assert small.memory(fact)["status"] == "accepted" and small.memory(pending)["status"] == "proposed"
    assert small.versions()[0][0] == "0.41"
    assert _alive(small, today) == set(today)                            # the last day is never forgotten
    assert small.stats()["events"] == 2 + 1 + 20                         # everything else went


def test_forgotten_and_replaced_memories_go_before_any_event(small):
    gone = [small.add_memory(f"The user likes coffee {i}. " + "a long forgotten note " * 70, status="rejected")
            for i in range(150)]                                         # enough that forgetting them is enough
    old = small.add_memory("The user lives in Porto.", status="accepted")
    new = small.add_memory("The user lives in Lisbon.", status="accepted", supersedes=old)
    events = _fill(small, 50, 300)
    small.max_bytes = int(small.brain_bytes() / 0.985)                   # just past 98%: one small step
    small.forget_to_fit(time_budget=30)
    assert all(small.memory(m) is None for m in gone) and small.memory(old) is None
    assert small.memory(new)["supersedes"] is None and small.memory(new)["status"] == "accepted"
    assert _alive(small, events) == set(events)                          # no event had to go


def test_a_big_brain_forgets_what_one_pass_needs_and_holds_its_cap(small, monkeypatch):
    # past VACUUM_UP_TO the file is not compacted, and scattered deletes free pages late (0.32x at first):
    # a pass that went by the measure would forget about three times too much
    monkeypatch.setattr(M, "VACUUM_UP_TO", 0)

    def talk(i, days):
        small.append_event("chat.user", f"q{i} " + "a question in words " * 6, conversation_id="c", ts=_ago(days))
        small.append_event("chat.assistant", f"a{i} " + "a longer reply in words " * 50, conversation_id="c",
                           ts=_ago(days))

    for i in range(1500):
        talk(i, 200 - i / 10)                                            # a conversation, as it happens
    small.max_bytes = int(small.brain_bytes() / 0.99)                    # about 9% over PRUNE_TO
    done = small.forget_to_fit(time_budget=30)
    assert 0 < done["events"] <= 3000 * 0.15
    for i in range(1500, 1800):
        talk(i, 30 - (i - 1500) / 20)
        assert small.brain_bytes() <= small.max_bytes, i
    assert small.stats()["events"] >= 3600 * 0.6                         # no spiral of forgetting


def test_appending_past_the_cap_forgets_by_itself(tmp_path):
    store = MemoryStore(tmp_path / "arnold.db", max_bytes=400 * KB)
    for i in range(900):
        store.append_event("chat.assistant", f"reply {i} " + "x y z " * 250, conversation_id="c", ts=_ago(30 - i / 100))
        assert store.brain_bytes() <= store.max_bytes, i
    assert store.stats()["events"] < 900
    store.close()


def test_the_tidy_up_is_remembered_and_shown(qapp, tmp_path):
    from types import SimpleNamespace

    from arnold.core.config import ConfigStore
    from arnold.ui.memory_page import MemoryPage

    store = MemoryStore(tmp_path / "arnold.db", max_bytes=0)
    _fill(store, 300)
    store.max_bytes = int(store.brain_bytes() * 0.7)
    done = store.forget_to_fit(time_budget=30)
    last = store.last_tidy()
    assert last["events"] == done["events"] and last["ts"][:10] == dt.datetime.now(dt.timezone.utc).date().isoformat()
    page = MemoryPage(SimpleNamespace(memory=store, config=ConfigStore()))
    page.refresh()
    text = page.summary.text()
    assert "of " in text and M.human_bytes(store.max_bytes) in text
    assert f"forgot {done['events']} old records" in text
    store.close()


def test_the_memory_page_says_how_full_the_brain_is(qapp, tmp_path):
    from types import SimpleNamespace

    from arnold.core.config import ConfigStore
    from arnold.ui.memory_page import MemoryPage

    store = MemoryStore(tmp_path / "arnold.db")
    page = MemoryPage(SimpleNamespace(memory=store, config=ConfigStore()))
    page.refresh()
    assert f"of {M.human_bytes(M.BRAIN_MAX_BYTES)}" in page.summary.text() and "forgot" not in page.summary.text()
    store.close()


def test_the_memory_page_counts_in_words_that_agree(qapp, tmp_path):
    from types import SimpleNamespace

    from arnold.core.config import ConfigStore
    from arnold.ui.memory_page import MemoryPage

    store = MemoryStore(tmp_path / "arnold.db")
    store.note_version("0.44")                                           # one event ("1 events" before 0.44)
    store.add_memory("Never use emojis.", kind="procedural", status="accepted")
    page = MemoryPage(SimpleNamespace(memory=store, config=ConfigStore()))
    page.refresh()
    assert page.summary.text().startswith("1 rule · 0 memories · 1 event · since ")
    store.close()


@pytest.mark.parametrize("n, text", [(0, "0 B"), (900, "900 B"), (316 * KB, "316 KB"), (5 * 1024 ** 2, "5.0 MB"),
                                     (10 * 1024 ** 3, "10 GB"), (int(1.5 * 1024 ** 3), "1.5 GB")])
def test_sizes_read_plainly(n, text):
    assert M.human_bytes(n) == text


# -- what "used" means -------------------------------------------------------------------------------------------
def test_a_memory_given_to_the_model_counts_as_used(tmp_path):
    from arnold.core import learn

    store = MemoryStore(tmp_path / "arnold.db")
    lisbon = store.add_memory("The user lives in Lisbon.", status="accepted")
    tea = store.add_memory("The user likes green tea.", status="accepted")
    rule = store.add_memory("Never use emojis.", kind="procedural", status="accepted")
    learn.prompt_section(store, asked="what's the weather like?")
    assert store.memory(lisbon)["uses"] == 1 and store.memory(rule)["uses"] == 1
    assert store.memory(tea)["uses"] == 0 and store.memory(tea)["last_used"] is None
    store.close()


def test_a_record_found_on_the_memory_page_counts_as_used(qapp, tmp_path):
    from types import SimpleNamespace

    from arnold.core.config import ConfigStore
    from arnold.ui.memory_page import MemoryPage

    store = MemoryStore(tmp_path / "arnold.db")
    found = store.append_event("chat.user", "the lighthouse on the cliff", conversation_id="c")
    other = store.append_event("chat.user", "something else entirely", conversation_id="c")
    page = MemoryPage(SimpleNamespace(memory=store, config=ConfigStore()))
    page.q.setText("lighthouse")
    page.refresh()
    uses = dict(store._db.execute("SELECT event_id, uses FROM event_use").fetchall())
    assert uses.get(found) == 1 and other not in uses
    store.close()


# -- a brain from before 0.42 ----------------------------------------------------------------------------------------------
def test_a_brain_from_before_is_given_use_counts_and_keeps_everything(tmp_path):
    path = tmp_path / "arnold.db"
    db = sqlite3.connect(str(path))
    db.executescript("BEGIN;" + M._SCHEMA_V1 + "PRAGMA user_version = 1; COMMIT;")
    db.execute("INSERT INTO events(ts, kind, source, text) VALUES (?, 'chat.user', 'chat', 'hello there')", (_ago(3),))
    db.execute("INSERT INTO memories(created, updated, kind, text, status) VALUES (?, ?, 'semantic', "
               "'The user lives in Lisbon.', 'accepted')", (_ago(3), _ago(3)))
    db.commit()
    db.close()
    store = MemoryStore(path)
    assert store.schema_version == M.SCHEMA_VERSION == 1                 # 0.41 and earlier still open it
    assert [e["text"] for e in store.events()] == ["hello there"]
    assert store.memories()[0]["text"] == "The user lives in Lisbon." and store.memories()[0]["uses"] == 0
    store.mark_used(memories=[store.memories()[0]["id"]])
    assert store.memories()[0]["uses"] == 1
    store.close()
