"""GUI-side browser controller: per-task allowlists, payloads, authorization and worker events
(the old test_browser_session.py tested the removed in-process session manager)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from arnold.browser.controller import BrowserController, task_allowed_domains
from arnold.core import tasks as T
from arnold.core.config import ConfigStore
from arnold.core.credentials import CredentialStore
from arnold.llm.endpoints import EndpointUnavailable
from helpers import FakeRuntime, pump

API_KEY = "sk-remote-abcdefghijklmnop"


def test_allowed_domains_add_only_public_hosts_named_by_the_user():
    hosts = task_allowed_domains("Compare https://www.python.org/downloads and http://127.0.0.1:8000/x",
                                 "https://docs.example.com/start", ["pypi.org", " "])
    assert hosts == ["docs.example.com", "pypi.org", "www.python.org"]
    assert task_allowed_domains("go to http://192.168.1.1/admin", "", []) == []


class FakeDecision:
    def __init__(self, endpoint=None) -> None:
        self._endpoint = endpoint

    def endpoint(self):
        return self._endpoint


@pytest.fixture
def ctl(qapp, keyring_backend):
    cfg = ConfigStore()
    services = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend),
                               runtime=FakeRuntime("http://127.0.0.1:5555"), tasks=T.TaskStore(),
                               decision=FakeDecision())
    controller = BrowserController(services)
    sent = []
    controller._send = lambda payload: sent.append(payload) or True
    return SimpleNamespace(c=controller, s=services, sent=sent)


def test_payload_with_a_local_model(ctl):
    ctl.s.config.set("reasoning.mode", "local")
    task = ctl.s.tasks.create("Find the port", origin="chat", context="the user mentioned port numbers",
                              start_url="https://docs.python.org/3/")
    payload = ctl.c.build_payload(ctl.s.tasks.get(task["id"]))
    assert payload["router"] == "hybrid" and payload["mode"] == "read_only" and payload["decision"] is None
    assert payload["reasoning"]["kind"] == "local" and payload["reasoning"]["url"].startswith("http://127.0.0.1:5555")
    assert payload["reasoning"]["headers"] == {"Authorization": "Bearer local-runtime-key-123456"}
    assert "docs.python.org" in payload["allowed_domains"] and payload["allow_loopback"] is False
    assert "Context the user approved: the user mentioned port numbers" in payload["goal"]


def test_page_content_never_goes_to_a_remote_api_without_permission(ctl):
    cfg = ctl.s.config
    profile = cfg.upsert_api_profile({"name": "Remote", "base_url": "https://api.example.com/v1", "model": "m"})
    cfg.set("reasoning.active_api_profile", profile["id"])
    ctl.s.credentials.remember(profile["id"], profile["base_url"], API_KEY)
    cfg.set("reasoning.mode", "api")
    task = ctl.s.tasks.create("x", origin="browser")
    with pytest.raises(EndpointUnavailable) as exc:
        ctl.c.build_payload(task)
    assert exc.value.code == "remote_page_content"
    cfg.set("browser.allow_remote_page_content", True)
    assert ctl.c.build_payload(task)["reasoning"]["headers"] == {"Authorization": f"Bearer {API_KEY}"}


def test_router_requirements(ctl):
    task = ctl.s.tasks.create("x", origin="browser")
    with pytest.raises(EndpointUnavailable):              # hybrid needs System 2 (reasoning is disabled)
        ctl.c.build_payload(task)
    ctl.s.config.set("browser.router", "decision")
    with pytest.raises(EndpointUnavailable) as exc:
        ctl.c.build_payload(task)
    assert exc.value.code == "decision_not_ready"
    ctl.s.decision._endpoint = {"url": "http://127.0.0.1:1", "token": "t", "min_probability": 0.6}
    payload = ctl.c.build_payload(task)
    assert payload["reasoning"] is None and payload["decision"]["url"] == "http://127.0.0.1:1"
    ctl.s.config.set("browser.router", "deterministic")
    assert ctl.c.build_payload(task)["decision"] is None


def test_authorization_states(ctl):
    ctl.s.config.set("reasoning.mode", "local")
    assert ctl.c.authorize("missing") == (False, "Unknown task.")
    task = ctl.s.tasks.create("Find the port", origin="chat")
    ctl.c.session_state = "ready"
    ok, _ = ctl.c.authorize(task["id"])
    assert ok and ctl.c.running_task == task["id"]
    stored = ctl.s.tasks.get(task["id"])
    assert stored["status"] == T.RUNNING and stored["router"] == "hybrid" and stored["system1"] == "not running"
    assert ctl.sent[-1]["cmd"] == "run_task" and ctl.sent[-1]["task"]["id"] == task["id"]
    assert ctl.c.authorize(task["id"])[0] is False                        # not PROPOSED any more
    other = ctl.s.tasks.create("another", origin="browser")
    assert ctl.c.authorize(other["id"]) == (False, "Another browser task is running. Stop it or wait for it "
                                                   "to finish.")


def test_authorization_fails_honestly_without_a_browser_runtime(ctl):
    ctl.s.config.set("reasoning.mode", "local")
    task = ctl.s.tasks.create("Find the port", origin="chat")
    ok, message = ctl.c.authorize(task["id"])
    assert not ok and "not installed" in message
    assert ctl.s.tasks.get(task["id"])["status"] == T.FAILED
    assert ctl.c.session_state == "failed"


def test_unavailable_reasoning_blocks_authorization(ctl):
    task = ctl.s.tasks.create("x", origin="chat")
    ok, message = ctl.c.authorize(task["id"])
    assert not ok and "disabled" in message.lower()
    assert ctl.s.tasks.get(task["id"])["status"] == T.PROPOSED            # still waiting for the user


def test_reject_and_cancel_before_start(ctl):
    task = ctl.s.tasks.create("x", origin="chat")
    ctl.c.reject(task["id"])
    assert ctl.s.tasks.get(task["id"])["status"] == T.REJECTED
    ctl.s.config.set("reasoning.mode", "local")
    queued = ctl.s.tasks.create("y", origin="chat")
    ctl.c.session_state = "starting"
    assert ctl.c.authorize(queued["id"])[0]
    ctl.c.cancel_task()
    assert ctl.s.tasks.get(queued["id"])["status"] == T.CANCELLED


def test_headless_has_one_source_of_truth(ctl):
    ctl.s.config.set("browser.headless", True)
    assert ctl.c.headless is True
    ctl.s.config.set("browser.headless", False)
    assert ctl.c.headless is False


def test_worker_events_update_the_shared_task(ctl, qapp):
    ctl.s.config.set("reasoning.mode", "local")
    task = ctl.s.tasks.create("Find the port", origin="chat")
    ctl.c.session_state = "ready"
    ctl.c.authorize(task["id"])
    ctl.c._on_event({"event": "session", "state": "ready", "headless": True, "start_s": 1.2, "tools": ["click"]})
    assert ctl.c.session_mode is True and ctl.c.session_state == "ready"
    ctl.c._on_event({"event": "step", "task_id": task["id"], "n": 1, "route": "decision", "summary": "click 'Docs'",
                     "ok": True, "info": {"system1": {"operation": "CLICK", "operation_probability": 0.9,
                                                      "secret": "dropped"}}})
    step = ctl.s.tasks.get(task["id"])["steps"][-1]
    assert step["route"] == "decision" and step["system1"]["operation"] == "CLICK" and "secret" not in step["system1"]
    ctl.c._on_event({"event": "approval_needed", "task_id": task["id"], "request_id": "r1",
                     "action": {"summary": "click 'Save'"}, "why": "submits a form", "expires_s": 300})
    assert ctl.c.approval["request_id"] == "r1"
    ctl.c.respond_approval("r1", True)
    assert ctl.sent[-1] == {"cmd": "approve", "request_id": "r1", "approved": True} and ctl.c.approval is None
    ctl.c._on_event({"event": "task_finished", "task_id": task["id"], "status": "succeeded", "answer": "8765",
                     "metrics": {"steps": 2}})
    stored = ctl.s.tasks.get(task["id"])
    assert stored["status"] == T.SUCCEEDED and stored["result"] == "8765" and ctl.c.running_task == ""


def test_a_crashed_worker_fails_the_running_task(ctl):
    ctl.s.config.set("reasoning.mode", "local")
    task = ctl.s.tasks.create("x", origin="chat")
    ctl.c.session_state = "ready"
    ctl.c.authorize(task["id"])
    ctl.c._on_exit(-1, "Traceback ...\nRuntimeError: boom")
    assert ctl.s.tasks.get(task["id"])["status"] == T.FAILED
    assert ctl.c.session_state == "failed" and "boom" in ctl.c.error and ctl.c.session_mode is None
