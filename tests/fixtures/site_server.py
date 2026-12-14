"""Loopback server for the fictional "Northwind Docs" fixture site.

Used by the browser tests and by ``scripts/benchmark_browser.py``. Serves
``tests/fixtures/site`` on 127.0.0.1 (random port by default) and accepts the
preferences form's POST so that approval flows can be exercised end to end.

    python tests/fixtures/site_server.py [port]
"""
from __future__ import annotations

import html
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

SITE_DIR = Path(__file__).resolve().parent / "site"


class FixtureHandler(SimpleHTTPRequestHandler):
    posts: list[dict] = []

    def log_message(self, *args) -> None:
        pass

    def do_POST(self) -> None:  # noqa: N802
        if self.path.split("?")[0] != "/saved":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length") or 0)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode("utf-8", "replace")).items()}
        FixtureHandler.posts.append(form)
        body = ("<!DOCTYPE html><html><head><meta charset='UTF-8'><title>Preferences saved — Northwind Docs</title>"
                "</head><body><h1>Preferences saved</h1>"
                f"<p>Language: {html.escape(form.get('language', ''))}</p>"
                f"<p>Theme: {html.escape(form.get('theme', ''))}</p>"
                "<a href='index.html'>Home</a></body></html>").encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address) -> None:
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return  # browsers abort keep-alive connections all the time
        super().handle_error(request, client_address)


def serve(port: int = 0) -> tuple[ThreadingHTTPServer, str]:
    """Start the server in a daemon thread; returns (server, base_url)."""
    handler = partial(FixtureHandler, directory=str(SITE_DIR))
    server = _QuietServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, name="fixture-site", daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


if __name__ == "__main__":
    srv, url = serve(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
    print(url, flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        srv.shutdown()
