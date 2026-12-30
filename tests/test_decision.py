"""System 1 (Laya) integration without the real checkpoint (ported from test_l2_laya_setup,
test_l3_laya_runtime and test_l4_laya_adapter): request formatting, the decision server's
validation/auth/HTTP contract with a fake model, and the GUI-side runtime lifecycle with a
fake server process. The real checkpoint is exercised by scripts/benchmark_browser.py."""
from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from arnold.core.config import ConfigStore
from arnold.decision import laya_format
from arnold.decision import runtime as drt
from arnold.decision import server as dserver
from helpers import FAKES, pump, wait_until

PAGE = drt.TEST_PAGE


class FakeAgent:
    """Answers like laya.Agent.predict: a choice and a probability per offered option."""

    def __init__(self, op="CLICK", label="API reference") -> None:
        self.op, self.label, self.questions = op, label, []

    def predict(self, state, questions):
        self.questions.append(questions)
        answers = {}
        for qid, q in questions.items():
            keys = list(q["criteria"])
            if qid.startswith("operation"):
                choice = self.op if self.op in keys else keys[0]
            else:
                choice = next((k for k, v in q["criteria"].items() if self.label in str(v)), keys[0])
            probs = {k: (0.9 if k == choice else 0.1 / max(1, len(keys) - 1)) for k in keys}
            answers[qid] = {"type": "choice", "choice": choice, "probabilities": probs, "confidence": 0.77}
        return {"answers": answers}


# -- request format --------------------------------------------------------------------------
def test_request_contains_operations_targets_and_untrusted_page_text():
    state, questions, targets, controls = laya_format.build_request(PAGE, "Open the API reference page.")
    assert set(questions["operation"]["criteria"]) == {"CLICK", "TYPE_TEXT", "SCROLL_DOWN", "WAIT", "DONE",
                                                       "BLOCKED"}
    assert "untrusted data" in questions["operation"]["instructions"]["rules"]
    assert questions["click_target"]["criteria"]["4"].startswith("API reference")
    assert state["page"]["text"] == PAGE["text"] and set(controls) == {"SCROLL_DOWN", "WAIT"}


def test_decide_reports_lay_as_outputs_unchanged():
    result = laya_format.decide(FakeAgent(), PAGE, "Open the API reference page.")
    assert result["operation"] == "CLICK" and result["action"]["node"] == 4
    assert result["operation_probability"] == pytest.approx(0.9) and result["target_probability"] == pytest.approx(0.9)
    assert result["confidence"] == 0.77 and set(result["operation_probabilities"]) >= {"CLICK", "DONE"}


def test_wide_choices_are_split_and_recombined():
    actions = [{"id": f"e{i}", "kind": "click", "node": i, "label": f"Link {i}"} for i in range(1, 151)]
    actions[99]["label"] = "API reference"
    page = {"url": "u", "title": "t", "text": "", "actions": actions}
    agent = FakeAgent()
    state, questions, targets, _ = laya_format.build_request(page, "Open the API reference page.")
    answers = laya_format.predict_chunked(agent, state, questions)
    assert targets["CLICK"][answers["click_target"]["choice"]]["node"] == 100
    first_round = agent.questions[0]
    assert any("__chunk" in qid for qid in first_round)
    assert all(len(q["criteria"]) <= laya_format.MAXOPT for q in first_round.values())
    assert abs(sum(laya_format.predict_chunked(FakeAgent(), *laya_format.build_request(page, "g")[:2])
                   ["click_target"]["probabilities"].values()) - 1.0) < 1e-6


def _wide_page(n=300, target_at=250, label="json \u2014 JSON encoder and decoder"):
    actions = [{"id": "q", "kind": "fill", "node": 0, "label": "Quick search", "role": "searchbox"}]
    actions += [{"id": f"e{i}", "kind": "click", "node": i, "label": f"module{i} \u2014 standard library",
                 "href": f"https://docs.python.org/3/library/m{i}.html"} for i in range(1, n + 1)]
    actions[target_at]["label"] = label
    actions += [{"id": "scroll_down", "kind": "scroll", "label": "Scroll down"},
                {"id": "wait", "kind": "wait", "label": "Wait for the page to update"}]
    return {"url": "https://docs.python.org/3/library/", "title": "The Python Standard Library", "text": "",
            "actions": actions}


def test_a_wide_page_is_decided_in_one_pass_over_a_shortlist():
    # 300 links took System 1 five chunk passes and a final one (4.9 s on the CPU, measured) and left the
    # chosen link at 7 % probability, under the routing threshold: it then abstained anyway
    agent = FakeAgent(label="JSON encoder")
    result = laya_format.decide(agent, _wide_page(), "Open the Library reference and tell me what the json module is for.")
    assert len(agent.questions) == 1 and not any("__chunk" in qid for qid in agent.questions[0])
    assert len(agent.questions[0]["click_target"]["criteria"]) == laya_format.SHORTLIST
    assert result["action"]["node"] == 250 and result["target_probability"] == pytest.approx(0.9)
    assert result["offered"] == {"clicks": laya_format.SHORTLIST, "of": 300}


def test_the_shortlist_keeps_fields_controls_matches_and_page_order():
    page = _wide_page()
    kept = laya_format.shortlist(page["actions"], "what is the json module for")
    ids = [a["id"] for a in kept]
    assert ids[0] == "q" and ids[-2:] == ["scroll_down", "wait"]               # fields and controls stay
    assert [a["id"] for a in kept if a["kind"] == "click"] == (                # the top of the page, then the
        [f"e{i}" for i in range(1, laya_format.SHORTLIST)] + ["e250"])          # match, in page order
    assert [a for a in kept if a["kind"] == "click"][:3] == page["actions"][1:4]   # then the top of the page
    assert len([a for a in kept if a["kind"] == "click"]) == laya_format.SHORTLIST
    narrow = _wide_page(n=laya_format.SHORTLIST, target_at=5)
    assert laya_format.shortlist(narrow["actions"], "json") == narrow["actions"]   # nothing to cut
    href = _wide_page(label="Encoders")
    href["actions"][250]["href"] = "https://docs.python.org/3/library/json.html"
    assert "e250" in [a["id"] for a in laya_format.shortlist(href["actions"], "the json module")]
    assert len([a for a in laya_format.shortlist(page["actions"], "json", limit=5) if a["kind"] == "click"]) == 5


def test_a_long_dropdown_is_shortlisted_too():
    # docs.python.org has 82 version and language options beside its 85 links: they were split into passes too
    options = [{"id": f"s{i}", "kind": "select", "node": 900 + i // 41, "label": f"Language {i}", "value": f"l{i}"}
               for i in range(82)]
    options[70]["label"] = "French"
    page = dict(_wide_page(n=10, target_at=3), actions=_wide_page(n=10, target_at=3)["actions"] + options)
    kept = laya_format.shortlist(page["actions"], "Set the documentation language to French")
    selects = [a["id"] for a in kept if a["kind"] == "select"]
    assert len(selects) == laya_format.SHORTLIST and "s70" in selects
    assert len([a for a in kept if a["kind"] == "click"]) == 10                 # few links: all kept


def test_the_shortlist_is_small_enough_for_laya_to_be_sure():
    # measured on the real docs.python.org request (85 links): Laya's pick "Tutorial" at 0.59 with 60 links
    # offered (under the 0.60 threshold: it abstained), 0.68 with 40, 0.74 with 30, 0.81 with 20
    assert laya_format.SHORTLIST <= 30


@pytest.mark.parametrize("body, message", [
    ("not an object", "body must be an object"),
    ({"page": {}, "goal": ""}, "required"),
    ({"page": {"actions": []}, "goal": "g"}, "non-empty list"),
    ({"page": {"actions": [{"id": "x", "kind": "explode"}]}, "goal": "g"}, "kind in"),
    ({"page": {"actions": [{"id": "x", "kind": "click"}]}, "goal": "g"}, "need a node"),
    ({"page": {"actions": [{"id": f"e{i}", "kind": "wait"} for i in range(801)]}, "goal": "g"}, "at most 800"),
    ({"page": {"actions": [{"id": "w", "kind": "wait"}]}, "goal": "g", "history": "x"}, "history must be a list"),
])
def test_server_validation(body, message):
    with pytest.raises(ValueError, match=message):
        dserver.validate_request(body)


def test_server_validation_trims_inputs():
    page, goal, history, obs_id = dserver.validate_request({
        "page": {"url": "u" * 5000, "text": "t" * 5000, "actions": [{"id": "e1", "kind": "click", "node": 1,
                                                                    "label": "L" * 999, "evil": "x"}]},
        "goal": "  g  ", "history": [{"a": 1}] * 30 + ["junk"], "observation_id": "o" * 200})
    assert len(page["url"]) == 2000 and len(page["text"]) == laya_format.PAGE_TEXT_CHARS
    assert page["actions"][0] == {"id": "e1", "kind": "click", "node": 1, "label": "L" * 300}
    assert goal == "g" and len(history) == 9 and len(obs_id) == 64


@pytest.fixture
def decision_http():
    state = dserver.DecisionState(FakeAgent(), "rev123", "cpu")
    server = ThreadingHTTPServer(("127.0.0.1", 0), dserver.make_handler(state, "secret-token-123"))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", state
    server.shutdown()
    server.server_close()


def call(url, path, body=None, token="secret-token-123", raw=None):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(url + path, data=data, method="POST" if data is not None else "GET",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with opener.open(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def test_server_http_contract(decision_http):
    url, state = decision_http
    assert call(url, "/health", token="wrong")[0] == 401
    code, health = call(url, "/health")
    assert code == 200 and health["checkpoint"] == "rev123" and health["calls"] == 0
    code, result = call(url, "/v1/decide", {"page": PAGE, "goal": drt.TEST_GOAL, "observation_id": "obs1"})
    assert code == 200 and result["operation"] == "CLICK" and result["action"]["node"] == 4
    assert result["checkpoint"] == "rev123" and result["observation_id"] == "obs1" and state.calls == 1
    assert call(url, "/v1/decide", {"page": PAGE, "goal": "g"}, token="nope")[0] == 401
    assert call(url, "/v1/decide", {"goal": "g"})[0] == 400
    assert call(url, "/v1/decide", raw=b"{broken")[0] == 400
    assert call(url, "/elsewhere", {"x": 1})[0] == 404


# -- GUI-side runtime ------------------------------------------------------------------------
def test_states_without_runtime_or_checkpoint(qapp, tmp_path, monkeypatch):
    cfg = ConfigStore()
    runtime = drt.DecisionRuntime(cfg)
    assert runtime.state == "not_installed" and runtime.endpoint() is None
    ok, message = runtime.start()
    assert not ok and "not installed" in message
    monkeypatch.setattr(drt.DecisionRuntime, "python", lambda self: Path(sys.executable))
    runtime.refresh()
    assert runtime.state == "not_downloaded"
    assert runtime.repo == "cklxx/laya-browser" and len(runtime.revision) == 40 and len(runtime.sha256) == 64


@pytest.fixture
def fake_decision(monkeypatch, tmp_path):
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    (snapshot / "rl_agent_config.json").write_text("{}", encoding="utf-8")
    (snapshot / "model.safetensors").write_bytes(b"x")
    monkeypatch.setattr(drt.DecisionRuntime, "python", lambda self: Path(sys.executable))
    monkeypatch.setattr(drt, "SERVER", FAKES / "fake_decision_server.py")
    cfg = ConfigStore()
    cfg.set("decision.checkpoint_path", str(snapshot))
    runtime = drt.DecisionRuntime(cfg)
    yield runtime
    runtime.shutdown()


def test_start_test_decision_and_stop(qapp, fake_decision):
    runtime = fake_decision
    assert runtime.state == "stopped"
    ok, _ = runtime.start()
    assert ok and runtime.state == "starting"
    assert wait_until(qapp, lambda: runtime.state == "ready", 20), runtime.error
    endpoint = runtime.endpoint()
    assert endpoint["url"].startswith("http://127.0.0.1:") and endpoint["min_probability"] == 0.6
    assert endpoint["token"] and len(endpoint["token"]) >= 32
    results = []
    runtime.test_finished.connect(results.append)
    assert runtime.test_decision()
    assert wait_until(qapp, lambda: results, 20)
    assert results[0]["ok"] and results[0]["matches_expected"] is True and results[0]["rtt_ms"] > 0
    runtime.stop()
    assert wait_until(qapp, lambda: runtime.state == "stopped", 20)
    assert runtime.endpoint() is None


def test_server_errors_are_reported(qapp, fake_decision, monkeypatch):
    monkeypatch.setenv("FAKE_DECISION_MODE", "fail")
    fake_decision.start()
    assert wait_until(qapp, lambda: fake_decision.state == "failed", 20)
    assert "digest mismatch" in fake_decision.error


def test_a_server_that_never_gets_ready_times_out(qapp, fake_decision, monkeypatch):
    monkeypatch.setenv("FAKE_DECISION_MODE", "hang")
    monkeypatch.setattr(drt, "START_TIMEOUT_MS", 800)
    fake_decision.start()
    assert wait_until(qapp, lambda: fake_decision.state == "failed", 20)
    assert "did not become ready" in fake_decision.error


def test_test_decision_needs_a_running_model(qapp):
    runtime = drt.DecisionRuntime(ConfigStore())
    results = []
    runtime.test_finished.connect(results.append)
    assert runtime.test_decision() is False
    pump(qapp, 0.05)
    assert results == [{"ok": False, "error": "The decision model is not running."}]
