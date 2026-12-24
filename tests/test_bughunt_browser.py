"""Bug hunt, browser: the owner's failed tasks of 2026-12-23 (tasks.json, read only).

- "find me a high resolution potato image in google.com": the site was named without https://,
  so it was neither opened nor allowed; the model navigated to an empty URL, wandered to Wikipedia,
  was refused www.google.com, then said "done" fifteen times while the check kept rejecting it.
- "Seek for a SD to USB adapter in google" with the start page "google.com": refused at once,
  "URL missing scheme (e.g. https://)".
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from arnold.browser import policy
from arnold.browser.controller import BrowserController, task_allowed_domains
from arnold.browser.worker import rules
from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.credentials import CredentialStore
from helpers import FakeRuntime
from test_browser_agent import BASE, FakeReasoner, click_label, run_task, steps


@pytest.mark.parametrize("typed, opened", [
    ("google.com", "https://google.com"),
    ("  www.amazon.com.br/s?k=leitor ", "https://www.amazon.com.br/s?k=leitor"),
    ("//example.org/a", "https://example.org/a"),
    ("localhost:8000/x", "http://localhost:8000/x"),
    ("127.0.0.1:9999/index.html", "http://127.0.0.1:9999/index.html"),
    ("https://docs.python.org/3/", "https://docs.python.org/3/"),
    ("http://example.com", "http://example.com"),
])
def test_a_site_typed_without_https_is_opened_with_it(typed, opened):
    assert policy.normalize_url(typed) == opened


@pytest.mark.parametrize("text", ["", "javascript:alert(1)", "file:///C:/Windows", "the google site"])
def test_what_is_not_a_bare_site_is_left_for_the_policy_to_judge(text):
    assert policy.normalize_url(text) == text.strip()
    if text:
        assert not policy.validate_navigation_target(policy.normalize_url(text), [])[0]


def test_a_site_named_in_the_goal_without_https_counts():
    assert rules.goal_urls("find me a high resolution potato image in google.com") == ["https://google.com"]
    assert rules.goal_urls("compare prices on www.amazon.com.br and mercadolivre.com.br/ofertas.") == [
        "https://www.amazon.com.br", "https://mercadolivre.com.br/ofertas"]
    assert rules.goal_urls("open https://a.example/x then b.example") == ["https://a.example/x"]


@pytest.mark.parametrize("goal", [
    "summarise README.md and setup.py", "e.g. the cheapest one", "version 1.5 of the model",
    "write to me@gmail.com", "the file notes.txt", "Seek for a SD to USB adapter in google",
])
def test_words_with_dots_are_not_sites(goal):
    assert rules.goal_urls(goal) == []


def test_the_typed_start_page_and_the_named_site_are_allowed():
    assert task_allowed_domains("Seek for a SD to USB adapter in google", "google.com", []) == ["google.com"]
    assert task_allowed_domains("find me a potato image in google.com", "", ["pypi.org"]) == ["google.com",
                                                                                            "pypi.org"]


@pytest.fixture
def ctl(qapp, keyring_backend):
    services = SimpleNamespace(config=ConfigStore(), credentials=CredentialStore(backend=keyring_backend),
                               runtime=FakeRuntime("http://127.0.0.1:5555"), tasks=T.TaskStore(),
                               decision=SimpleNamespace(endpoint=lambda: None))
    return SimpleNamespace(c=BrowserController(services), s=services)


def test_the_browser_page_stores_the_start_page_it_will_open(ctl):
    task = ctl.c.create_task("Seek for a SD to USB adapter in google", "google.com")
    assert ctl.s.tasks.get(task["id"])["start_url"] == "https://google.com"


def test_a_start_page_saved_without_https_still_opens():
    # tasks saved before 0.29 keep "google.com"; the worker opens it anyway
    result, events, runner, _ = run_task("reasoning", FakeReasoner([click_label("Configuration"),
                                                                    {"type": "done", "answer": "8765"}]),
                                         start="127.0.0.1:9999/index.html")
    assert result["status"] == "succeeded"
    assert steps(events)[0]["action"] == {"type": "navigate", "url": f"{BASE}/index.html"}


def test_a_site_the_model_names_without_https_is_opened_with_it():
    reasoner = FakeReasoner([{"type": "navigate", "url": "127.0.0.1:9999/config.html"},
                             {"type": "done", "answer": "8765"}])
    result, events, runner, _ = run_task("reasoning", reasoner)
    assert result["status"] == "succeeded"
    assert {"type": "navigate", "url": f"{BASE}/config.html"} in runner.session.executed


def test_done_rejected_again_and_again_stops_with_what_is_missing():
    never = {"satisfied": False, "answer": "", "missing": "a Google search for the image", "latency_ms": 1.0}
    reasoner = FakeReasoner([{"type": "done", "answer": "here it is"}] * 15, verdicts=[never] * 15)
    result, events, runner, _ = run_task("reasoning", reasoner, max_steps=20)
    assert result["status"] == "failed"
    assert reasoner.verify_calls == 3
    assert "a Google search for the image" in result["error"] and "done" in result["error"]


def test_a_rejected_done_then_real_progress_does_not_stop_the_task():
    no = {"satisfied": False, "answer": "", "missing": "the port", "latency_ms": 1.0}
    reasoner = FakeReasoner([{"type": "done"}, {"type": "done"}, click_label("Configuration"),
                             {"type": "done"}, {"type": "done", "answer": "8765"}],
                            verdicts=[no, no, no, {"satisfied": True, "answer": "Port 8765.", "missing": ""}])
    result, events, runner, _ = run_task("reasoning", reasoner)
    assert result["status"] == "succeeded" and result["answer"] == "Port 8765."


# -- "try again" in the chat's browser-task box (twice in the owner's tasks: the agent searched for "try again")
@pytest.fixture
def chat(qapp, fake_openai, keyring_backend):
    from arnold.chat import ChatSession
    from arnold.core.conversations import ConversationStore
    from arnold.core.identity import Brain
    services = SimpleNamespace(config=ConfigStore(), credentials=CredentialStore(backend=keyring_backend),
                               brain=Brain(), conversations=ConversationStore(), tasks=T.TaskStore(),
                               runtime=FakeRuntime(fake_openai.url, ready=True))
    return ChatSession(services)


@pytest.mark.parametrize("again", ["try again", "Try again.", "again", "retry", "tente de novo", "de novo!"])
def test_try_again_as_a_task_goal_repeats_the_last_task(chat, again):
    chat.propose_browser_task("find me a cool potato camera image in google.com")
    task = chat.propose_browser_task(again)
    assert task["goal"] == "find me a cool potato camera image in google.com"
    assert chat.conversation.messages[-1]["content"] == task["goal"]


def test_try_again_with_a_change_keeps_the_change(chat):
    chat.propose_browser_task("find me a cool potato camera image in google.com")
    task = chat.propose_browser_task("try again, but in bing.com")
    assert task["goal"] == "find me a cool potato camera image in google.com. But in bing.com"


def test_try_again_skips_an_earlier_try_again(chat):
    chat.propose_browser_task("find me a potato image in google.com")
    chat.conversation.add("task", "try again", status="failed", task_id="old")      # saved before 0.29
    assert chat.propose_browser_task("try again")["goal"] == "find me a potato image in google.com"


def test_try_again_with_no_earlier_task_stays_as_typed(chat):
    assert chat.propose_browser_task("try again")["goal"] == "try again"
    assert chat.propose_browser_task("try again to find the cheapest flight")["goal"] == \
        "try again to find the cheapest flight"


# -- "ValueError: Expected at least one handler to return a non-None result ... BrowserStateRequestEvent" ----------
# The owner's "find me a cool potato camera image in google" failed in 2 s with this, at its first look at the page.
# Reproduced with the real browser (scratchpad b4/repro.py): after the browser is closed (its window, or a crash)
# the worker still counted the session as running, and browser-use's next page read raised exactly that.
class DeadBrowser:
    def __init__(self, alive=False, fail_start=False):
        self.running, self.allowed, self.allow_loopback, self.headless = True, [], False, True
        self._alive, self.fail_start, self.started, self.stopped = alive, fail_start, 0, 0

    async def alive(self):
        return self._alive

    async def stop(self):
        self.stopped += 1

    async def start(self, headless, executable_path, data_dir, allowed, allow_loopback):
        if self.fail_start:
            raise RuntimeError("Chromium for automation was not found.")
        self.started += 1
        self._alive = True
        return {"start_s": 0.1, "tools": []}

    def set_allowed(self, allowed, allow_loopback):
        self.allowed, self.allow_loopback = list(allowed), allow_loopback


def run_worker_task(monkeypatch, session):
    import asyncio
    from arnold.browser.worker import main as worker_main

    events = []
    monkeypatch.setattr(worker_main, "emit", events.append)
    ran = []

    class Runner:
        def __init__(self, s, task, emit, approve):
            pass

        async def run(self):
            ran.append(True)
            return {"status": "succeeded", "answer": "ok", "error": "", "metrics": {}}

    monkeypatch.setattr(worker_main, "TaskRunner", Runner)

    async def go():
        w = worker_main.Worker()
        w.session = session
        w.session_cfg = {"headless": True, "executable_path": "chrome.exe", "data_dir": "d"}
        await w._run_task({"id": "t1", "goal": "find me a cool potato camera image in google"})
    asyncio.run(go())
    return events, ran


def test_a_closed_browser_is_started_again_before_the_task(monkeypatch):
    session = DeadBrowser(alive=False)
    events, ran = run_worker_task(monkeypatch, session)
    assert session.stopped == 1 and session.started == 1 and ran == [True]
    assert {"event": "session", "state": "ready"}.items() <= next(
        e for e in events if e.get("event") == "session" and e.get("state") == "ready").items()
    assert events[-1]["event"] == "task_finished" and events[-1]["status"] == "succeeded"


def test_a_live_browser_is_not_restarted(monkeypatch):
    session = DeadBrowser(alive=True)
    events, ran = run_worker_task(monkeypatch, session)
    assert session.started == 0 and session.stopped == 0 and ran == [True]


def test_a_browser_that_cannot_start_again_says_so(monkeypatch):
    session = DeadBrowser(alive=False, fail_start=True)
    events, ran = run_worker_task(monkeypatch, session)
    assert ran == []
    assert events[-1]["status"] == "failed" and "browser had stopped" in events[-1]["error"]


def test_a_browser_that_dies_during_a_task_says_so_plainly():
    import asyncio
    from arnold.browser.worker.session import BrowserWorkerSession

    class Gone:
        async def get_browser_state_summary(self, include_screenshot=False):
            raise ValueError("Expected at least one handler to return a non-None result, but none did!")

    s = BrowserWorkerSession(lambda m: None)
    s.bs = Gone()

    async def dead():
        return False
    s.alive = dead
    with pytest.raises(RuntimeError, match="The browser stopped"):
        asyncio.run(s.observe())
