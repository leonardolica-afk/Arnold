"""System 1 decision server: the Laya laya-browser checkpoint behind a loopback HTTP API.

Runs in the isolated ``runtimes/venv-laya`` environment (torch + laya), never
in the GUI process. Started by :class:`arnold.decision.runtime.DecisionRuntime`
as ``python -I server.py --model-dir <snapshot> ...``.

* loads only a local, already verified snapshot (``HF_HUB_OFFLINE=1`` is set
  by the parent; the weights' SHA-256 is checked again by ``laya.load``);
  weights are safetensors, the encoder/tokenizer are plain configs: no remote
  code, no pickle;
* listens on 127.0.0.1 on a random port; every request needs the bearer
  token the parent passed in ``ARNOLD_DECISION_TOKEN``;
* one inference at a time (a lock), request bodies are size-limited and
  validated; page text is data for the classifier, never executed;
* stdout carries JSON-line events for the parent (``loading``, ``ready``,
  ``error``); the server exits when stdin closes or on ``{"cmd": "shutdown"}``.

HTTP API
  GET  /health      -> {"status": "ready", "checkpoint", "device", "calls", ...}
  POST /v1/decide   {"page": {...}, "goal": str, "history": [...], "observation_id": str}
                    -> laya_format.decide() output + checkpoint, observation_id, device
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from arnold.decision import laya_format  # noqa: E402

MAX_BODY = 2 * 2**20
MAX_ACTIONS = 800
ACTION_KINDS = {"click", "fill", "select", "scroll", "wait"}

_out = threading.Lock()


def emit(payload: dict) -> None:
    with _out:
        sys.stdout.write(json.dumps(payload, ensure_ascii=True) + "\n")
        sys.stdout.flush()


def validate_request(body: object) -> tuple[dict, str, list, str]:
    """Return ``(page, goal, history, observation_id)`` or raise ValueError."""
    if not isinstance(body, dict):
        raise ValueError("body must be an object")
    page, goal = body.get("page"), body.get("goal")
    if not isinstance(page, dict) or not isinstance(goal, str) or not goal.strip():
        raise ValueError("page (object) and goal (non-empty string) are required")
    actions = page.get("actions")
    if not isinstance(actions, list) or not actions or len(actions) > MAX_ACTIONS:
        raise ValueError(f"page.actions must be a non-empty list of at most {MAX_ACTIONS} items")
    clean = []
    for a in actions:
        if not isinstance(a, dict) or a.get("kind") not in ACTION_KINDS or not isinstance(a.get("id"), str):
            raise ValueError("every action needs a string id and a kind in " + ", ".join(sorted(ACTION_KINDS)))
        item = {k: a[k] for k in ("id", "kind", "label", "role", "value", "current_value", "checked", "node")
                if k in a}
        item["label"] = str(item.get("label") or "")[:300]
        if a["kind"] in ("click", "fill", "select") and "node" not in a:
            raise ValueError("element actions need a node")
        clean.append(item)
    history = body.get("history") or []
    if not isinstance(history, list):
        raise ValueError("history must be a list")
    history = [h for h in history[-10:] if isinstance(h, dict)]
    page = {"url": str(page.get("url") or "")[:2000], "title": str(page.get("title") or "")[:500],
            "text": str(page.get("text") or "")[:laya_format.PAGE_TEXT_CHARS], "actions": clean}
    return page, goal.strip()[:2000], history, str(body.get("observation_id") or "")[:64]


class DecisionState:
    def __init__(self, agent, checkpoint: str, device: str) -> None:
        self.agent = agent
        self.checkpoint = checkpoint
        self.device = device
        self.lock = threading.Lock()
        self.calls = 0
        self.total_ms = 0.0

    def decide(self, page: dict, goal: str, history: list) -> dict:
        with self.lock:
            result = laya_format.decide(self.agent, page, goal, history)
            self.calls += 1
            self.total_ms += result["latency_ms"]
        return result


def make_handler(state: DecisionState, token: str):
    expected = f"Bearer {token}".encode()

    class Handler(BaseHTTPRequestHandler):
        server_version = "ArnoldDecision/1"
        protocol_version = "HTTP/1.1"

        def log_message(self, *args) -> None:  # requests are not logged (page content)
            pass

        def _send(self, code: int, payload: dict) -> None:
            data = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self) -> bool:
            given = (self.headers.get("Authorization") or "").encode()
            return hmac.compare_digest(given, expected)

        def do_GET(self) -> None:  # noqa: N802
            if not self._authorized():
                return self._send(401, {"error": "unauthorized"})
            if self.path != "/health":
                return self._send(404, {"error": "not found"})
            mean = round(state.total_ms / state.calls, 1) if state.calls else None
            self._send(200, {"status": "ready", "checkpoint": state.checkpoint, "device": state.device,
                             "calls": state.calls, "mean_latency_ms": mean})

        def _refuse(self, code: int, payload: dict, length: int) -> None:
            # Read (and drop) a small unread body first: closing a socket with unread bytes makes
            # Windows reset the connection, and the client then never sees the refusal.
            if 0 < length <= MAX_BODY:
                self.rfile.read(length)
            else:
                self.close_connection = True
            self._send(code, payload)

        def do_POST(self) -> None:  # noqa: N802
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not self._authorized():
                return self._refuse(401, {"error": "unauthorized"}, length)
            if self.path != "/v1/decide":
                return self._refuse(404, {"error": "not found"}, length)
            if length <= 0 or length > MAX_BODY:
                return self._refuse(413, {"error": f"body must be 1..{MAX_BODY} bytes"}, length)
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                page, goal, history, observation_id = validate_request(body)
            except (ValueError, UnicodeDecodeError) as exc:
                return self._send(400, {"error": str(exc)[:300]})
            try:
                result = state.decide(page, goal, history)
            except Exception as exc:  # noqa: BLE001 - reported to the caller, server stays up
                return self._send(500, {"error": f"{type(exc).__name__}: {exc}"[:300]})
            result.update(checkpoint=state.checkpoint, observation_id=observation_id, device=state.device)
            self._send(200, result)

    return Handler


WARMUP_PAGE = {"url": "http://127.0.0.1/warmup", "title": "Warmup", "text": "Example page. Search. About.",
               "actions": [{"id": "e1", "kind": "fill", "node": 1, "label": "Search", "role": "searchbox"},
                           {"id": "e2", "kind": "click", "node": 2, "label": "About", "role": "link"},
                           {"id": "scroll_down", "kind": "scroll", "label": "Scroll down"},
                           {"id": "wait", "kind": "wait", "label": "Wait for the page to update"}]}


def load_agent(model_dir: str, device: str, sha256: str):
    import torch
    import laya

    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    expected = {"model.safetensors": sha256} if sha256 else None
    agent = laya.load(model_dir, device=device, expected_sha256=expected)
    # Settings of the reviewed laya_browser.py reference loader (rev 645cf366).
    agent.cfg["max_len"], agent.cfg["head_max_len"] = 1024, agent.cfg.get("head_max_len_train", 768)
    try:  # ModernBERT would otherwise torch.compile on first use (needs a C toolchain)
        agent.model.encoder.config.reference_compile = False
    except AttributeError:
        pass
    if device == "cpu":   # every hardware thread: 1.46 s -> 1.15 s a decision on a Ryzen 9 5900X (12 cores, 24 threads)
        torch.set_num_threads(max(1, os.cpu_count() or 1))
    vram_mb = None
    if device.startswith("cuda"):
        torch.cuda.synchronize()
        vram_mb = round(torch.cuda.memory_allocated() / 2**20)
    return agent, device, vram_mb


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="arnold-decision-server")
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--checkpoint", default="")
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--sha256", default="")
    args = parser.parse_args(argv)
    token = os.environ.get("ARNOLD_DECISION_TOKEN", "")
    if len(token) < 16:
        emit({"event": "error", "kind": "invalid", "message": "No access token was provided."})
        return 2
    if not Path(args.model_dir, "rl_agent_config.json").is_file():
        emit({"event": "error", "kind": "not_found", "message": "The decision checkpoint is not downloaded."})
        return 2
    emit({"event": "loading", "pid": os.getpid(), "device": args.device})
    t0 = time.perf_counter()
    try:
        agent, device, vram_mb = load_agent(args.model_dir, args.device, args.sha256)
    except Exception as exc:  # noqa: BLE001
        text = f"{type(exc).__name__}: {exc}"
        kind = "oom" if "out of memory" in text.lower() else "load"
        emit({"event": "error", "kind": kind, "message": text[:600]})
        return 1
    load_s = round(time.perf_counter() - t0, 2)
    state = DecisionState(agent, args.checkpoint, device)
    warm = []
    for _ in range(2):  # the first call pays one-off CUDA/tokenizer setup
        t1 = time.perf_counter()
        state.decide(WARMUP_PAGE, "Open the About page.", [])
        warm.append(round((time.perf_counter() - t1) * 1000, 1))
    state.calls, state.total_ms = 0, 0.0
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state, token))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, name="decision-http", daemon=True).start()
    import laya
    emit({"event": "ready", "port": server.server_address[1], "device": device, "load_s": load_s,
          "warmup_ms": warm, "vram_mb": vram_mb, "checkpoint": args.checkpoint,
          "laya_version": getattr(laya, "__version__", "")})
    for line in sys.stdin:
        try:
            if json.loads(line).get("cmd") == "shutdown":
                break
        except ValueError:
            continue
    server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
