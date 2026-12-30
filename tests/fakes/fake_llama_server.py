"""Stand-in for llama-server: same arguments, same endpoints, no model.

FAKE_LLAMA_MODE: ok | never_ready | oom | exit_early | wrong_alias
The per-launch key arrives in LLAMA_API_KEY exactly as with the real server.
FAKE_LLAMA_LOG, if set, receives the argument list and environment facts.
"""
import argparse
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--alias")
    parser.add_argument("--ctx-size", type=int, default=4096)
    args, _unknown = parser.parse_known_args()
    mode = os.environ.get("FAKE_LLAMA_MODE", "ok")
    key = os.environ.get("LLAMA_API_KEY", "")
    if os.environ.get("FAKE_LLAMA_LOG"):
        with open(os.environ["FAKE_LLAMA_LOG"], "w", encoding="utf-8") as handle:
            json.dump({"argv": sys.argv[1:], "has_key": bool(key),
                       "leaked": [n for n in os.environ if n.startswith("LLAMA_ARG_") or n == "OPENAI_API_KEY"]},
                      handle)
    print(f"load_model: loading model '{args.model}'", flush=True)
    if mode == "oom":
        print("ggml_backend_cuda_buffer_type_alloc_buffer: cudaMalloc failed: out of memory", flush=True)
        sys.exit(1)
    if mode == "exit_early":
        print("something odd happened", flush=True)
        sys.exit(2)
    started = time.monotonic()
    print("llama_prepare_model_devices: using device CUDA0 (NVIDIA GeForce Fake GPU) (0000:01:00.0) - 8000 MiB free",
          flush=True)
    print("load_tensors: offloaded 7/7 layers to GPU", flush=True)
    print("load_tensors:        CUDA0 model buffer size =    12.56 MiB", flush=True)
    alias = "someone-else" if mode == "wrong_alias" else args.alias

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

        def _authorized(self):
            return self.headers.get("Authorization") == f"Bearer {key}"

        def do_GET(self):
            if self.path == "/health":
                loading = mode == "never_ready" or time.monotonic() - started < 0.6
                return self._send(503 if loading else 200, {"status": "loading" if loading else "ok"})
            if not self._authorized():
                return self._send(401, {"error": "invalid api key"})
            if self.path == "/v1/models":
                return self._send(200, {"data": [{"id": alias}]})
            if self.path == "/props":
                nap = os.environ.get("FAKE_LLAMA_SLEEP_FILE", "")
                return self._send(200, {"default_generation_settings": {"n_ctx": args.ctx_size},
                                        "is_sleeping": bool(nap) and os.path.exists(nap)})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            if not self._authorized():
                return self._send(401, {"error": "invalid api key"})
            last = body["messages"][-1]["content"]
            self._send(200, {"choices": [{"message": {"role": "assistant", "content": f"echo: {last}"},
                                          "finish_reason": "stop"}]})

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    print(f"main: server is listening on http://{args.host}:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
