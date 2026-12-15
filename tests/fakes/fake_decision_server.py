"""Stand-in for decision/server.py (no torch, no weights): same events, same endpoint, same auth.

FAKE_DECISION_MODE: ok | fail | hang
"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def emit(payload):
    sys.stdout.write(json.dumps(payload) + "\n")
    sys.stdout.flush()


def main():
    mode = os.environ.get("FAKE_DECISION_MODE", "ok")
    token = os.environ.get("ARNOLD_DECISION_TOKEN", "")
    emit({"event": "loading", "pid": os.getpid(), "device": "cpu"})
    if mode == "fail":
        emit({"event": "error", "message": "checkpoint digest mismatch"})
        return 1
    if mode == "hang":
        threading.Event().wait(120)
        return 0

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _send(self, code, payload):
            data = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if self.headers.get("Authorization") != f"Bearer {token}":
                return self._send(401, {"error": "unauthorized"})
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            action = next(a for a in body["page"]["actions"] if a.get("label") == "API reference")
            self._send(200, {"operation": "CLICK", "action": action, "operation_probability": 0.93,
                             "target_probability": 0.97, "confidence": 0.8, "latency_ms": 5.0,
                             "checkpoint": "fake", "observation_id": body.get("observation_id")})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    emit({"event": "ready", "port": server.server_address[1], "device": "cpu", "load_s": 0.1,
          "warmup_ms": [1.0, 1.0], "vram_mb": None, "checkpoint": "fake", "laya_version": "fake"})
    for line in sys.stdin:
        if '"shutdown"' in line:
            break
    server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
