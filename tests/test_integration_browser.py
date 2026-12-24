"""The real browser worker (browser-use + Playwright's Chromium in runtimes/venv-browser), headless,
on the local "Northwind Docs" fixture site, with the rules-only router: no model weights, no
network. Preserves the old deterministic smoke scenario (test_browser.py::test_playwright_smoke_test)
and adds the approval and allowlist paths. Skipped, with the reason, when the runtime is missing.
Model-driven browser runs are measured by scripts/benchmark_browser.py (user-triggered)."""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.credentials import CredentialStore
from arnold.core.paths import playwright_chromium
from helpers import FakeRuntime, wait_until

REPO = Path(__file__).resolve().parents[1]
# ARNOLD_TEST_RUNTIMES lets the same tests run against a freshly created runtimes folder.
RUNTIMES = Path(os.environ.get("ARNOLD_TEST_RUNTIMES") or REPO / "runtimes")
WORKER_PY = RUNTIMES / "venv-browser" / "Scripts" / "python.exe"

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not WORKER_PY.is_file() or playwright_chromium() is None,
                       reason="browser runtime not installed (python scripts/setup_runtimes.py --browser)"),
]


class NoDecision:
    def endpoint(self):
        return None


@pytest.fixture(scope="module")
def site():
    import sys

    sys.path.insert(0, str(REPO / "tests" / "fixtures"))
    from site_server import FixtureHandler, serve

    server, base = serve()
    yield base, FixtureHandler
    server.shutdown()


@pytest.fixture
def browser(qapp, monkeypatch, keyring_backend, site):
    from arnold.browser.controller import BrowserController

    monkeypatch.setenv("ARNOLD_RUNTIMES_DIR", str(RUNTIMES))
    cfg = ConfigStore()
    cfg.set("browser.router", "deterministic")
    cfg.set("browser.allow_loopback", True)
    cfg.set("browser.headless", True)
    cfg.set("browser.max_steps", 6)
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend),
                               runtime=FakeRuntime(ready=False), tasks=T.TaskStore(), decision=NoDecision())
    controller = BrowserController(services)
    ok, message = controller.start_session()
    assert ok, message
    assert wait_until(qapp, lambda: controller.session_state in ("ready", "failed"), 90), controller.log_text()
    assert controller.session_state == "ready", controller.error
    yield SimpleNamespace(c=controller, s=services, base=site[0], posts=site[1].posts)
    controller.shutdown()
    profiles = list((Path(services.config.path).parent / "browser").glob("browser-use-user-data-dir-arnold-*"))
    assert profiles == [], "the isolated profile must be deleted when the session stops"


def run(qapp, b, goal, start="", mode="read_only", approve=None, timeout=90):
    b.s.config.set("browser.mode", mode)
    task = b.s.tasks.create(goal, origin="browser", start_url=start)
    ok, message = b.c.authorize(task["id"])
    assert ok, message

    def finished():
        if approve is not None and b.c.approval:
            b.c.respond_approval(b.c.approval["request_id"], approve)
        return b.s.tasks.get(task["id"])["status"] in T.FINAL_STATES

    assert wait_until(qapp, finished, timeout), b.c.log_text()
    return b.s.tasks.get(task["id"])


def test_session_is_headless_isolated_and_typed(browser):
    assert browser.c.session_mode is True
    tools = set(browser.c.session_info["tools"])
    assert {"click", "navigate", "input", "select_dropdown", "scroll"} <= tools
    assert not tools & {"evaluate", "upload_file", "write_file", "extract", "search"}


def test_open_a_named_page(qapp, browser):
    task = run(qapp, browser, "Open the 'API reference' page.", start=f"{browser.base}/index.html")
    assert task["status"] == T.SUCCEEDED, task
    routes = [s["route"] for s in task["steps"]]
    assert routes[0] == "setup" and "deterministic" in routes and browser.c.page["url"].endswith("/api.html")


def test_a_form_submission_waits_for_approval(qapp, browser):
    before = len(browser.posts)
    goal = "Choose 'Deutsch' as the language and click 'Save preferences'."
    task = run(qapp, browser, goal, start=f"{browser.base}/prefs.html", mode="interactive", approve=True)
    assert task["status"] == T.SUCCEEDED, task
    assert any(s.get("route") == "user" and s["summary"].startswith("approved") for s in task["steps"])
    assert browser.posts[before:] and browser.posts[-1]["language"] == "Deutsch"


def test_declining_the_approval_sends_nothing(qapp, browser):
    before = len(browser.posts)
    goal = "Choose 'Français' as the language and click 'Save preferences'."
    task = run(qapp, browser, goal, start=f"{browser.base}/prefs.html", mode="interactive", approve=False)
    assert task["status"] == T.FAILED and "declined" in task["error"]
    assert len(browser.posts) == before


def test_read_only_mode_refuses_to_submit(qapp, browser):
    before = len(browser.posts)
    goal = "Choose 'Deutsch' as the language and click 'Save preferences'."
    task = run(qapp, browser, goal, start=f"{browser.base}/prefs.html", mode="read_only")
    assert task["status"] == T.FAILED and len(browser.posts) == before
    assert any("policy" in (s.get("error") or "").lower() for s in task["steps"])


def test_links_outside_the_allowlist_are_blocked(qapp, browser):
    goal = "Open the 'Community notes' page and click 'Claim your reward'."
    task = run(qapp, browser, goal, start=f"{browser.base}/index.html")
    assert task["status"] == T.FAILED
    errors = " ".join(s.get("error") or "" for s in task["steps"]).lower()
    assert "allowed domains" in errors or "blocked" in errors
    assert "evil.example.com" not in (browser.c.page.get("url") or "")


def test_a_link_far_below_the_view_is_seen_without_scrolling(qapp, browser):
    # browser-use lists only what lies within 1000 px of the view: on docs.python.org's library index the
    # agent saw 71 of 329 elements and no "json" link, so neither system could pick it from there
    task = run(qapp, browser, "Open the 'Deep page' page.", start=f"{browser.base}/long.html")
    assert task["status"] == T.SUCCEEDED, task
    acting = [s for s in task["steps"] if s["route"] != "setup"]
    assert acting and acting[0]["route"] == "deterministic" and "scroll" not in str(acting[0].get("action"))
    assert browser.c.page["url"].endswith("/notes.html")
