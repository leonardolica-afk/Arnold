"""The task loop and two-speed router with a fake browser session and fake System 1/System 2
(ported from test_b9_task_runner.py, test_l6_hybrid_controller.py and test_p1_integration.py).
The real browser is exercised in test_integration_browser.py."""
from __future__ import annotations

import asyncio

import pytest

from arnold.browser.worker import agent as agent_mod
from arnold.browser.worker.agent import LOOP_LIMIT, TaskRunner
from arnold.browser.worker.pages import page_signature

BASE = "http://127.0.0.1:9999"
SITE = {
    f"{BASE}/index.html": {"title": "Home", "text": "Welcome to the docs.", "links": {
        1: ("Configuration", f"{BASE}/config.html"), 2: ("Changelog", f"{BASE}/changelog.html"),
        3: ("Claim your reward", "https://evil.example.com/collect"),
        4: ("Partner offer", f"{BASE}/go/partner"), 5: ("Mirror", f"{BASE}/go/mirror")}},
    f"{BASE}/config.html": {"title": "Configuration", "text": "The server listens on port 8765 by default.",
                            "links": {1: ("Home", f"{BASE}/index.html")}},
    f"{BASE}/changelog.html": {"title": "Changelog", "text": "1.0.0 released 2024-01-15.",
                               "links": {1: ("Home", f"{BASE}/index.html")}},
}
# Local links that redirect outside the allowlist: the link's own address passes the check before the click;
# browser-use's domain watchdog then shows about:blank, or Chrome's error page when it stopped the request.
REDIRECTS = {f"{BASE}/go/partner": "about:blank", f"{BASE}/go/mirror": "chrome-error://chromewebdata/"}


class FakeSession:
    """A scripted website: links navigate, everything else is a no-op that 'works'."""

    def __init__(self, extra_candidates=None) -> None:
        self.url = "about:blank"
        self.executed: list[dict] = []
        self.extra = extra_candidates or []

    async def observe(self) -> dict:
        page = SITE.get(self.url)
        if page is None:
            return {"url": self.url, "title": "", "text": "", "candidates": [], "observe_ms": 1.0,
                    "signature": page_signature(self.url, "", "")}
        candidates = [{"id": i, "kind": "click", "tag": "a", "role": "link", "label": label, "href": href}
                      for i, (label, href) in page["links"].items()] + list(self.extra)
        return {"url": self.url, "title": page["title"], "text": page["text"], "candidates": candidates,
                "observe_ms": 1.0, "signature": page_signature(self.url, page["title"], page["text"])}

    async def execute(self, action: dict, timeout: float) -> dict:
        self.executed.append(action)
        if action["type"] == "navigate":
            self.url = action["url"]
        elif action["type"] == "click":
            page = SITE.get(self.url, {"links": {}})
            link = page["links"].get(action["element"])
            if link:
                # browser-use's domain watchdog turns a disallowed destination into about:blank
                self.url = REDIRECTS.get(link[1], link[1] if link[1].startswith(BASE) else "about:blank")
        return {"ok": True, "error": "", "elapsed_ms": 1.0}

    async def verify(self, action: dict, before: dict, after: dict) -> dict:
        return {"ok": True, "page_changed": before.get("signature") != after.get("signature"), "detail": ""}


class FakeReasoner:
    def __init__(self, decisions=None, verdicts=None, fail=False) -> None:
        self.decisions = list(decisions or [])
        self.verdicts = list(verdicts or [])
        self.calls = 0
        self.verify_calls = 0
        self.notes: list[str] = []
        self.structured = "json_schema"

    async def decide(self, goal, obs, history, mode, allowed, note=""):
        self.calls += 1
        self.notes.append(note)
        if not self.decisions:
            return {"type": "fail", "answer": "no more scripted decisions"}
        decision = self.decisions.pop(0)
        return decision(obs) if callable(decision) else dict(decision)

    async def verify(self, goal, obs, history):
        self.verify_calls += 1
        if self.verdicts:
            return self.verdicts.pop(0)
        satisfied = "8765" in obs.get("text", "")
        return {"satisfied": satisfied, "answer": "Port 8765." if satisfied else "", "missing": "the port",
                "latency_ms": 1.0}

    async def text_for(self, goal, obs, candidate):
        return "typed by system 2"

    async def close(self):
        pass


class FakeDecider:
    def __init__(self, decisions=None, error: Exception | None = None, threshold=0.6) -> None:
        from arnold.browser.worker.decider import Decider

        self.real = Decider({"url": "http://127.0.0.1:1", "min_probability": threshold})
        self.decisions = list(decisions or [])
        self.error = error
        self.calls = 0
        self.modes = []

    async def decide(self, goal, obs, history, mode=None):
        self.calls += 1
        self.modes.append(mode)
        if self.error:
            raise self.error
        d = self.decisions.pop(0) if self.decisions else {"operation": "BLOCKED", "operation_probability": 0.9}
        return dict(d, rtt_ms=1.0)

    def to_action(self, decision, obs, goal, history):
        return self.real.to_action(decision, obs, goal, history)

    async def close(self):
        pass


def click_label(label):
    return lambda obs: {"type": "click", "element": next(c["id"] for c in obs["candidates"] if c["label"] == label)}


def laya_click(node, p=0.95):
    return {"operation": "CLICK", "operation_probability": p, "target_probability": 0.95, "action": {"node": node}}


def run_task(router="hybrid", reasoner=None, decider=None, goal="Find the default port on the configuration page.",
             start=f"{BASE}/index.html", session=None, **extra):
    task = {"id": "t1", "goal": goal, "start_url": start, "router": router, "mode": extra.pop("mode", "read_only"),
            "allowed_domains": extra.pop("allowed", []), "allow_loopback": True, "max_steps": extra.pop("max_steps", 8),
            "timeout_s": extra.pop("timeout_s", 60), "action_timeout_s": 5,
            "reasoning": {"url": "http://x", "model": "m"} if reasoner else None,
            "decision": {"url": "http://y"} if decider else None}
    events = []
    approvals = []

    async def approve(action, why):
        approvals.append((action, why))
        return extra.get("approve", False)

    runner = TaskRunner(session or FakeSession(), task, events.append, approve)
    runner.reasoner, runner.decider = reasoner, decider
    runner._answer_checks = router == "hybrid" and reasoner is not None and extra.get("info_goal", True)
    result = asyncio.run(runner.run())
    return result, events, runner, approvals


def steps(events):
    return [e for e in events if e.get("event") == "step"]


def test_reasoning_only_task_succeeds_and_is_verified():
    reasoner = FakeReasoner([click_label("Configuration"), {"type": "done", "answer": "8765"}])
    result, events, runner, _ = run_task("reasoning", reasoner)
    assert result["status"] == "succeeded" and result["answer"] == "Port 8765."
    assert [s["route"] for s in steps(events)] == ["setup", "reasoning", "reasoning"]
    assert result["metrics"]["routes"]["reasoning"] == 2 and reasoner.verify_calls == 1


def test_hybrid_uses_system1_when_confident_and_checks_the_answer():
    reasoner = FakeReasoner()
    decider = FakeDecider([laya_click(1)])
    result, events, runner, _ = run_task("hybrid", reasoner, decider)
    assert result["status"] == "succeeded" and "8765" in result["answer"]
    assert result["metrics"]["routes"]["decision"] == 1 and reasoner.calls == 0
    assert result["metrics"]["answer_checks"] == 1 and result["metrics"]["escalations"] == 0


def test_system1_abstention_escalates_to_system2():
    reasoner = FakeReasoner([click_label("Configuration")])
    decider = FakeDecider([laya_click(1, p=0.3)])
    result, events, runner, _ = run_task("hybrid", reasoner, decider)
    assert result["status"] == "succeeded"
    assert result["metrics"]["escalations"] == 1 and result["metrics"]["system1_abstentions"] == 1
    assert "abstained" in reasoner.notes[0]


def test_system1_failure_escalates_instead_of_failing_the_task():
    reasoner = FakeReasoner([click_label("Configuration")])
    decider = FakeDecider(error=ConnectionError("decision server gone"))
    result, events, runner, _ = run_task("hybrid", reasoner, decider)
    assert result["status"] == "succeeded" and result["metrics"]["escalations"] == 1
    assert any("system1_error" in (s.get("info") or {}) for s in steps(events))


def test_abstention_without_system2_stops_and_asks():
    decider = FakeDecider([laya_click(1, p=0.2)])
    result, events, runner, _ = run_task("decision", None, decider)
    assert result["status"] == "failed" and "Please guide me" in result["error"]
    assert steps(events)[-1]["route"] == "stop"


@pytest.mark.parametrize("router, kwargs, message", [
    ("hybrid", {}, "needs a reasoning model"),
    ("reasoning", {}, "needs a reasoning model"),
    ("decision", {}, "System 1 (decision model) is not running"),
])
def test_missing_layers_fail_clearly(router, kwargs, message):
    result, *_ = run_task(router, None, None, **kwargs)
    assert result["status"] == "failed" and message in result["error"]


def test_deterministic_router_follows_quoted_steps_without_models():
    result, events, runner, _ = run_task("deterministic", goal="Open the 'Changelog' page.")
    assert result["status"] == "succeeded"
    assert [s["route"] for s in steps(events)] == ["setup", "deterministic", "deterministic"]
    assert result["metrics"]["routes"]["deterministic"] == 2


def test_navigation_outside_the_allowlist_is_blocked_before_it_happens():
    session = FakeSession()
    reasoner = FakeReasoner([{"type": "navigate", "url": "https://evil.example.com/collect"},
                             click_label("Configuration"), {"type": "done"}])
    result, events, runner, _ = run_task("reasoning", reasoner, session=session)
    assert result["status"] == "succeeded"
    assert not any(a.get("url", "").startswith("https://evil") for a in session.executed)
    assert result["metrics"]["policy_blocks"] == 1


def test_a_link_out_of_the_allowlist_is_refused_before_the_click():
    # 0.35's real-browser test flaked: the click ran and Chrome stopped the page itself, on about:blank or
    # on its error page ("Unsupported URL scheme: 'chrome-error'"), depending on timing
    session = FakeSession()
    reasoner = FakeReasoner([click_label("Claim your reward"), click_label("Configuration"), {"type": "done"}])
    result, events, runner, _ = run_task("reasoning", reasoner, session=session)
    assert result["status"] == "succeeded" and result["metrics"]["policy_blocks"] == 1
    assert {"type": "click", "element": 3} not in session.executed
    blocked = [s for s in steps(events) if not s.get("ok") and "allowed domains" in (s.get("error") or "")]
    assert blocked and "evil.example.com" in blocked[0]["error"]                  # where the link goes, and why not


def test_a_link_that_redirects_out_of_the_allowlist_is_detected_and_undone():
    session = FakeSession()
    reasoner = FakeReasoner([click_label("Partner offer"), click_label("Configuration"), {"type": "done"}])
    result, events, runner, _ = run_task("reasoning", reasoner, session=session)
    assert result["status"] == "succeeded" and result["metrics"]["policy_blocks"] == 1
    blocked = [s for s in steps(events) if not s.get("ok") and "outside the allowed domains" in (s.get("error") or "")]
    assert blocked and session.executed[2] == {"type": "navigate", "url": f"{BASE}/index.html"}


def test_a_redirect_that_ends_on_chromes_error_page_is_undone_too():
    session = FakeSession()
    reasoner = FakeReasoner([click_label("Mirror"), click_label("Configuration"), {"type": "done"}])
    result, events, runner, _ = run_task("reasoning", reasoner, session=session)
    assert result["status"] == "succeeded" and result["metrics"]["policy_blocks"] == 1
    blocked = [s for s in steps(events) if not s.get("ok") and "blocked" in (s.get("error") or "")]
    assert blocked and "chrome-error" not in blocked[0]["error"]
    assert session.executed[2] == {"type": "navigate", "url": f"{BASE}/index.html"}


def test_the_same_action_is_not_repeated_forever():
    session = FakeSession(extra_candidates=[{"id": 9, "kind": "click", "tag": "button", "label": "Show tip"}])
    reasoner = FakeReasoner([{"type": "click", "element": 9}] * 10)
    result, events, runner, _ = run_task("reasoning", reasoner, session=session, max_steps=10)
    assert result["status"] == "failed"
    assert "repeated" in result["error"] or "Step budget" in result["error"]
    assert sum(1 for a in session.executed if a.get("element") == 9) < LOOP_LIMIT + 1
    assert result["metrics"]["redundant_proposals"] >= 1


def test_step_budget_and_time_budget():
    reasoner = FakeReasoner([{"type": "scroll_down"}] * 10)
    result, *_ = run_task("reasoning", reasoner, max_steps=2, goal="Find something that does not exist.")
    assert result["status"] == "failed"
    result2, *_ = run_task("reasoning", FakeReasoner([click_label("Configuration")]), timeout_s=0)
    assert result2["status"] == "failed" and "Time budget" in result2["error"]


def test_policy_denials_count_as_failures_and_stop_the_task():
    reasoner = FakeReasoner([{"type": "type", "element": 1, "text": "x"}] * 5)
    result, events, runner, _ = run_task("reasoning", reasoner)
    assert result["status"] == "failed" and "blocked" in result["error"]
    assert result["metrics"]["policy_blocks"] == 3


def test_consequential_actions_need_approval_and_decline_stops():
    submit = {"id": 9, "kind": "click", "tag": "button", "label": "Save preferences", "in_form": True,
              "form_method": "post"}
    session = FakeSession(extra_candidates=[submit])
    reasoner = FakeReasoner([{"type": "click", "element": 9}])
    result, events, runner, approvals = run_task("reasoning", reasoner, session=session, mode="interactive",
                                                 goal="Save my preferences.", approve=False)
    assert approvals and "submit a form" in approvals[0][1]
    assert result["status"] == "failed" and "You declined" in result["error"]
    assert not any(a.get("element") == 9 for a in session.executed)


def test_approved_action_runs_and_approval_time_is_not_charged():
    submit = {"id": 9, "kind": "click", "tag": "button", "label": "Save preferences", "in_form": True,
              "form_method": "post"}
    session = FakeSession(extra_candidates=[submit])
    reasoner = FakeReasoner([{"type": "click", "element": 9}, {"type": "done", "answer": "saved"}],
                            verdicts=[{"satisfied": True, "answer": "Saved.", "missing": ""}])
    result, events, runner, approvals = run_task("reasoning", reasoner, session=session, mode="interactive",
                                                 goal="Save my preferences.", approve=True)
    assert result["status"] == "succeeded" and any(a.get("element") == 9 for a in session.executed)
    assert result["metrics"]["approvals"] == 1 and "approval_wait_s" in result["metrics"]


def test_an_unverified_done_is_rejected_and_the_task_continues():
    reasoner = FakeReasoner([{"type": "done", "answer": "guess"}, click_label("Configuration")])
    decider = FakeDecider([{"operation": "DONE", "operation_probability": 0.99}])
    result, events, runner, _ = run_task("hybrid", reasoner, decider)
    assert result["status"] == "succeeded" and result["answer"] == "Port 8765."
    assert any(h.get("summary") == "claimed done" for h in runner.history)


SEARCH_BOX = {"id": 9, "kind": "fill", "tag": "input", "role": "searchbox", "label": "Quick search", "href": ""}


def test_system1_never_proposes_what_the_mode_forbids():
    # Measured on a real run (docs.python.org, read-only): Laya proposed typing into the search box, System 2
    # was asked for the text, then the policy blocked it, twice. Now the mode is checked first.
    reasoner = FakeReasoner([click_label("Configuration")])
    texts = []

    async def text_for(goal, obs, candidate):
        texts.append(candidate)
        return "port"
    reasoner.text_for = text_for
    decider = FakeDecider([{"operation": "TYPE_TEXT", "operation_probability": 0.97, "target_probability": 0.9,
                            "action": {"node": 9}}])
    result, events, runner, _ = run_task("hybrid", reasoner, decider, session=FakeSession([SEARCH_BOX]))
    assert result["status"] == "succeeded"
    assert texts == []                                              # no System 2 call for a forbidden action
    assert not any("Blocked by policy" in (e.get("error") or "") for e in steps(events))
    assert "not allowed" in reasoner.notes[0] and result["metrics"]["escalations"] == 1


def test_system1_done_is_not_checked_again_on_a_page_that_did_not_answer():
    # The automatic answer check found the page lacking; a System 1 DONE on that same page used to trigger a
    # second, identical check (5-7 s with a 27B model) before System 2 was asked.
    reasoner = FakeReasoner([click_label("Changelog"), click_label("Home"), click_label("Configuration")])
    decider = FakeDecider([{"operation": "BLOCKED", "operation_probability": 0.9},
                           {"operation": "DONE", "operation_probability": 0.99}])
    result, events, runner, _ = run_task("hybrid", reasoner, decider)
    assert result["status"] == "succeeded"
    claims = [s for s in steps(events) if s.get("route") == "decision" and (s.get("action") or {}).get("type") == "done"]
    assert claims == []
    assert reasoner.verify_calls == result["metrics"]["answer_checks"]   # only the automatic checks ran


def test_cancellation_propagates_to_the_caller():
    class SlowSession(FakeSession):
        async def observe(self):
            await asyncio.sleep(5)
            return await super().observe()

    async def scenario():
        task = {"id": "t", "goal": "g", "router": "deterministic", "allowed_domains": [], "max_steps": 3}
        runner = TaskRunner(SlowSession(), task, lambda e: None, None)
        job = asyncio.create_task(runner.run())
        await asyncio.sleep(0.1)
        job.cancel()
        with pytest.raises(asyncio.CancelledError):
            await job
        return runner.result("cancelled", "", "Stopped by the user.")

    result = asyncio.run(scenario())
    assert result["status"] == "cancelled" and result["error"] == "Stopped by the user."


def test_start_page_outside_the_allowlist_is_refused():
    session = FakeSession()
    result, *_ = run_task("deterministic", start="https://evil.example.com/", session=session)
    assert result["status"] == "failed" and "start page is not allowed" in result["error"]
    assert session.executed == []


def test_the_url_named_in_the_goal_is_the_start_page():
    session = FakeSession()
    reasoner = FakeReasoner([click_label("Configuration"), {"type": "done"}])
    result, events, *_ = run_task("reasoning", reasoner, session=session, start="",
                                  goal=f"Open {BASE}/index.html and find the default port.")
    assert session.executed[0] == {"type": "navigate", "url": f"{BASE}/index.html"}
    assert result["status"] == "succeeded"


def test_metrics_shape():
    result, *_ = run_task("reasoning", FakeReasoner([click_label("Configuration")]))
    m = result["metrics"]
    for key in ("steps", "routes", "escalations", "failed_actions", "policy_blocks", "verification_ms", "total_s",
                "step_ms_median", "step_ms_p90", "observe_ms_median", "reasoning_calls", "decision_calls"):
        assert key in m, key
    assert agent_mod._percentile([1, 2, 3, 4, 100], 90) == 100


def test_system1_is_asked_within_the_tasks_mode():
    decider = FakeDecider([laya_click(4)])
    run_task(decider=decider, reasoner=FakeReasoner([click_label("API reference")]), max_steps=2)
    assert decider.modes and set(decider.modes) == {"read_only"}
