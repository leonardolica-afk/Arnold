"""What is kept of how a reply came about (core/evidence.py): for the one who mends Arnold, on this computer only, in no page of the app.
The models are stand-ins."""
from __future__ import annotations

import json
import logging
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from arnold.core import evidence, vault
from arnold.core.evidence import Evidence
from arnold.core.mind import MindWatcher
from helpers import pump, wait_until
from test_cortex_chat import cortex_server, world  # noqa: F401 - a chat with a big and a small stand-in model

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def w(world):  # noqa: F811
    world.s.config.set("visual.mode", "auto")
    world.s.cortex._ready = False
    world.s.chat, world.s.mind = world.chat, MindWatcher(world.chat)
    world.s.evidence = world.kept = Evidence(world.s)
    yield world
    world.kept.close()


def say(qapp, w, text):
    assert w.chat.send(text)
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    pump(qapp, 0.05)
    return w.chat.conversation.messages[-1]


def lines(w, kind="", conversation=""):
    path = w.kept.path(conversation or w.chat.conversation.id)
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []
    return [r for r in rows if not kind or r["kind"] == kind]


# -- what is kept --------------------------------------------------------------------------------------------------------
def test_a_turn_leaves_its_question_its_request_and_its_reply(qapp, w):
    w.model.reply = "Because of the wind."
    reply = say(qapp, w, "Tell me something about kites")
    asked, turn = lines(w, "request")[-1], lines(w, "turn")[-1]
    assert asked["text"] == "Because of the wind." and asked["for"] == "reply" and asked["who"] == "big"
    assert asked["messages"][0]["role"] == "system" and asked["messages"][-1]["content"].startswith("Tell me something about kites")
    assert turn["asked"] == "Tell me something about kites" and turn["reply"]["id"] == reply["id"] and turn["turn"] == asked["turn"]
    assert turn["settings"]["effort"] == "medium" and turn["version"] and any(e[1] == "call" for e in turn["events"])


def test_a_thought_that_was_given_up_is_kept_too(qapp, w, monkeypatch):
    monkeypatch.setattr(w.chat, "_local_thinks", lambda: True)
    monkeypatch.setattr(w.chat, "_runs_on", lambda: True)
    w.s.config.set("reasoning.think_limit_s", 0.3)
    w.model.script = [("think_slow", ["The string, I suppose. "] * 40, 0.05, "never"), "Braided."]
    w.model.control = False
    say(qapp, w, "Prove in detail which string is the best for a kite")
    first, second = [r for r in lines(w, "request") if r["for"] == "reply"][:2]
    assert "The string, I suppose." in first["thought"] and first["ended"] == "cancelled" and second["text"] == "Braided."
    assert second["messages"]["as"] == first["id"] and second["messages"]["first"] >= 1                # not written twice


def test_what_chose_a_drawing_is_named(qapp, w):
    """A hobby was taken for an order: "draw" and "guitar" opened the lab of a plucked string (2026-12-30)."""
    say(qapp, w, "please draw a guitar string")
    plan = next(r for r in lines(w, "decided") if r["by"] == "plan")
    assert plan["lab"] == "string" and "guitar" in plan["lab_words"] and plan["asked_by"] == "draw"


def test_a_visual_is_kept_whole_and_once(qapp, w):
    reply = say(qapp, w, "please draw a guitar string")
    kept = lines(w, "visual")
    assert [v["record"] for v in kept] == [reply["visual"]] and kept[0]["message"] == reply["id"]
    w.chat.visual_ready.emit(w.chat.conversation.id, reply["id"], True)
    assert len(lines(w, "visual")) == 1
    reply["visual"]["spec"] = {**reply["visual"]["spec"], "title": "Changed"}
    w.chat.visual_ready.emit(w.chat.conversation.id, reply["id"], True)
    assert [v["record"]["spec"]["title"] for v in lines(w, "visual")][-1] == "Changed"


def test_a_visual_made_later_goes_to_the_chat_it_was_made_for(qapp, w):
    say(qapp, w, "Tell me something about kites")
    old = w.chat.conversation
    w.chat.new_conversation()
    old.messages[-1]["visual"] = {"id": "late", "rev": 1, "origin": "studio", "spec": {"kind": "text"}}
    w.s.conversations.save(old)
    w.chat.visual_waiting.emit(old.id, old.messages[-1]["id"], "late")
    assert [v["record"]["id"] for v in lines(w, "visual", old.id)] == ["late"] and not lines(w, "visual")
    w.chat.desk.studio.pieces.append(SimpleNamespace(state="working", conversation_id=old.id))
    assert w.kept._whose("studio") == old.id


def test_the_log_of_the_turn_goes_with_it(qapp, w):
    w.model.script = [("delay", 0.3, "Yes.")]
    logging.getLogger("arnold").setLevel(logging.INFO)
    assert w.chat.send("Tell me something about kites")
    logging.getLogger("arnold.chat").info("a line was refused, api_key=abcdef123456")
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    pump(qapp, 0.05)
    said = " ".join(lines(w, "turn")[-1]["log"])
    assert "a line was refused" in said and "abcdef123456" not in said


# -- what is not ---------------------------------------------------------------------------------------------------------
def test_nothing_of_a_chat_off_the_record(qapp, w):
    w.chat.new_conversation(private=True)
    say(qapp, w, "please draw a guitar string")
    say(qapp, w, "Tell me something about kites")
    assert list(w.kept.root.glob("*")) == []


def test_taking_a_chat_off_the_record_removes_what_was_kept(qapp, w):
    say(qapp, w, "Tell me something about kites")
    assert lines(w)
    w.model.script = [("delay", 0.4, "Late.")]
    assert w.chat.send("And about boats")
    w.chat.go_off_record()
    assert wait_until(qapp, lambda: not w.chat.busy, 15)
    pump(qapp, 0.05)
    assert not lines(w)


def test_deleting_means_forgetting(qapp, w):
    say(qapp, w, "Tell me something about kites")
    gone = w.chat.conversation.id
    w.model.script = [("delay", 0.6, "Late.")]
    assert w.chat.send("And about boats")
    pump(qapp, 0.05)
    w.chat.delete_current()
    pump(qapp, 0.8)
    assert not w.kept.path(gone).exists()


def test_an_online_model_leaves_nothing(qapp, w):
    from arnold.llm.endpoints import Endpoint
    w.kept._on_sent(type("R", (), {"endpoint": Endpoint("api", "https://example.org", "m", "M", 8192, True, {})})(), {"messages": []})
    w.chat.conversation.add("user", "hello", status="ok")
    reply = w.chat.conversation.add("assistant", "hi", status="ok", endpoint_kind="api", visual={"id": "a", "rev": 1, "spec": {"kind": "text"}})
    w.chat.visual_ready.emit(w.chat.conversation.id, reply["id"], True)
    assert not lines(w)


def test_what_stood_in_the_open_vault_is_never_written(qapp, w, monkeypatch):
    from arnold import turn_prompt
    monkeypatch.setattr(turn_prompt, "vault_section", lambda _s: vault.vault_prompt(["Passport: ZX-0042"]))
    w.model.reply = "It is ZX-0042."
    say(qapp, w, "What is my passport number?")
    assert "ZX-0042" in json.dumps(w.model.posts()[-1]["payload"])                                     # the model did get it
    assert lines(w, "request")[-1]["messages"] == evidence.WITHHELD and lines(w, "turn")
    assert "ZX-0042" not in w.kept.path(w.chat.conversation.id).read_text(encoding="utf-8")


def test_a_key_in_a_message_is_masked(qapp, w):
    say(qapp, w, "Is sk-abcdefghijklmnop a key?")
    assert "sk-abcdefghijklmnop" not in w.kept.path(w.chat.conversation.id).read_text(encoding="utf-8") and lines(w, "turn")


def test_the_vault_stays_closed_to_a_conversation_after_a_restart(qapp, w, monkeypatch):
    """Its later prompts carry the earlier replies, also when the vault is locked by then."""
    from arnold import turn_prompt
    monkeypatch.setattr(turn_prompt, "vault_section", lambda _s: vault.vault_prompt(["Passport: ZX-0042"]))
    w.model.reply = "It is ZX-0042."
    say(qapp, w, "What is my passport number?")
    monkeypatch.setattr(turn_prompt, "vault_section", lambda _s: "")
    w.kept.close()
    again = Evidence(w.s)
    w.chat.client.sent.disconnect(w.kept._on_sent)
    w.model.reply = "ZX-0042, as I said."
    say(qapp, w, "And once more?")
    again.close()
    assert "ZX-0042" not in w.kept.path(w.chat.conversation.id).read_text(encoding="utf-8")


def test_a_line_cut_off_by_a_crash_spoils_only_itself(qapp, w):
    say(qapp, w, "Tell me something about kites")
    path = w.kept.path(w.chat.conversation.id)
    with path.open("ab") as f:
        f.write(b'{"kind":"turn","as')
    say(qapp, w, "And about boats")
    good = [x for x in path.read_text(encoding="utf-8").splitlines() if x.endswith("}")]
    assert [json.loads(x)["asked"] for x in good if '"kind":"turn"' in x] == ["Tell me something about kites", "And about boats"]


def test_it_can_be_switched_off(qapp, w):
    w.s.config.set("evidence.keep", False)
    say(qapp, w, "please draw a guitar string")
    say(qapp, w, "Tell me something about kites")
    assert not lines(w)


# -- it stays small, harmless and out of sight ---------------------------------------------------------------------------
def test_the_oldest_go_when_it_grows_too_large(w):
    import os
    for i, name in enumerate(("old", "middle", "new")):
        path = w.kept.path(name)
        path.parent.mkdir(exist_ok=True)
        path.write_text("x" * 400_000, encoding="utf-8")
        os.utime(path, (1000 + i, 1000 + i))
    w.s.config.set("evidence.max_mb", 1)
    w.kept.tidy()
    assert sorted(p.stem for p in w.kept.root.glob("*.jsonl")) == ["middle", "new"]


def test_a_disk_that_refuses_never_breaks_a_reply(qapp, w, monkeypatch):
    monkeypatch.setattr(Path, "open", lambda *_a, **_k: (_ for _ in ()).throw(OSError("full")))
    assert say(qapp, w, "Tell me something about kites")["status"] == "ok"


def test_no_page_of_the_app_and_no_model_reads_it():
    source = ROOT / "src" / "arnold"
    users = {p.relative_to(source).as_posix() for p in source.rglob("*.py") if "evidence.jsonl" in (t := p.read_text(encoding="utf-8")) or "core.evidence" in t or "s.evidence" in t or "\"evidence\"" in t}
    assert not {u for u in users if u.startswith("ui/")} and users <= {"services.py", "chat.py", "core/evidence.py", "core/config.py"}


def test_the_script_reads_it(qapp, w):
    say(qapp, w, "please draw a guitar string")
    import os
    out = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "read_evidence.py"), "--last", "1"], capture_output=True, timeout=30, stdin=subprocess.DEVNULL, env=dict(os.environ)).stdout.decode("utf-8")
    assert "please draw a guitar string" in out and '"lab": "string"' in out and "decided" in out
