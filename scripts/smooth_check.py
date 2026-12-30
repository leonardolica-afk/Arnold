"""How smooth does the screen stay while a model works? (development aid)

    .venv\\Scripts\\python.exe -I scripts\\smooth_check.py <model.gguf> [--sets today polite ...] [--seconds 5]

Opens a window on the real screen with one moving visual and measures its frame times: alone, with the model loaded
but idle, and while the model writes. Prints the model's speed, the processor time and the GPU data that spilled into
ordinary memory beside them. Meant for scripts/synthetic_model.py's file of random weights, which works as hard as a
real model of its size; it is no real model run. The server it starts is its own and is stopped at the end.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
WATCH = """(function(){var a=[],l=performance.now(),e=l+%d;window.__fps=null;(function f(t){a.push(t-l);l=t;
if(t<e)requestAnimationFrame(f);else{a.shift();var n=a.length,s=a.reduce(function(x,y){return x+y},0);
a.sort(function(x,y){return x-y});window.__fps=[n*1000/s,a[Math.floor(n*.95)],a[n-1]]}})(l)})()"""
def settings(text: str, fit: int) -> tuple[list[str], list[tuple[str, str]]]:
    """A set of settings by name: (arguments, limits). ``today`` changes nothing; the rest are joined with commas:
    fit (keep --reserve really free), t6 (threads), p0 (polling), cpu-below, gpu-idle, cores8."""
    args, live = [], []
    for word in text.split(","):
        if word == "fit":
            args += ["--fit-target", str(fit)]
        elif re.fullmatch(r"t\d+", word):
            args += ["--threads", word[1:]]
        elif re.fullmatch(r"p\d+", word):
            args += ["--poll", word[1:]]
        elif re.fullmatch(r"(cpu|gpu)-(idle|below|normal)", word):
            live.append(tuple(word.split("-")))
        elif re.fullmatch(r"cores\d+", word):
            live.append(("cores", word[5:]))
        elif word != "today":
            raise SystemExit(f"unknown setting: {word}")
    return args, live


class Server:
    """A llama-server of this script's own: started, asked for one endless answer, stopped."""

    def __init__(self, exe: str, model: str, extra: list[str], ctx: int, layers: str) -> None:
        from arnold.core import procjob
        from arnold.models.runtime import find_free_port

        self.port, self.lines, self.tokens, self.stop_now = find_free_port(), [], [], False
        args = [exe, "--model", model, "--host", "127.0.0.1", "--port", str(self.port), "--ctx-size", str(ctx),
                "--parallel", "1", "--jinja", "--no-webui", "--offline", "-lv", "4", "--n-gpu-layers", layers, *extra]
        self.proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     creationflags=0x08000000)
        procjob.assign(self.proc.pid)                              # it ends with this script, whatever happens
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for raw in self.proc.stdout:
            self.lines.append(raw.decode("utf-8", "replace").rstrip())

    def ready(self) -> bool:
        try:
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=0.5)
            c.request("GET", "/health")
            return c.getresponse().status == 200
        except OSError:
            return False

    def write(self) -> None:
        def work() -> None:
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
            body = {"messages": [{"role": "user", "content": "x" * 900}], "stream": True, "max_tokens": 8000}
            try:
                c.request("POST", "/v1/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
                answer = c.getresponse()
                while not self.stop_now and (line := answer.readline()):
                    if line.startswith(b"data: {"):
                        self.tokens.append(time.monotonic())
            except OSError:                                        # the server was stopped
                pass

        threading.Thread(target=work, daemon=True).start()

    def close(self) -> None:
        self.stop_now = True
        self.proc.kill()
        self.proc.wait(10)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("model")
    ap.add_argument("--sets", nargs="*", default=["today", "fit,t6,p0"], help="see settings()")
    ap.add_argument("--visual", default="lab:attractor")
    ap.add_argument("--late", default="", help="a second visual, opened while the model writes")
    ap.add_argument("--seconds", type=float, default=4.0)
    ap.add_argument("--reserve", type=int, default=2048, help="MB of GPU memory that must stay free")
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--layers", default="auto")
    ap.add_argument("--size", default="1100x700")
    args = ap.parse_args()
    from PySide6.QtCore import QCoreApplication, QEventLoop, Qt, QTimer
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    from PySide6.QtWidgets import QApplication, QWidget

    app = QApplication(sys.argv)                                   # noqa: F841 - must stay alive
    from arnold.core import limits, monitor
    from arnold.models.runtime import resolve_server
    from arnold.ui.visual_host import VisualHost
    from visual_smoke import load

    exe = str(resolve_server())
    window = QWidget()
    window.setStyleSheet("background:#0b0f13")
    window.resize(*(int(x) for x in args.size.split("x")))
    window.setWindowTitle("Arnold: smoothness check (closes by itself)")
    window.show()
    host = VisualHost(window)
    done: list = []
    host.rendered.connect(done.append)
    reader = monitor.Reader()

    def pump(seconds: float, until=None) -> None:
        loop, limit, tick = QEventLoop(), QTimer(), QTimer()
        limit.setSingleShot(True)
        limit.timeout.connect(loop.quit)
        limit.start(int(seconds * 1000))
        if until is not None:
            tick.timeout.connect(lambda: until() and loop.quit())
            tick.start(20)
        loop.exec()
        tick.stop()

    def frames(seconds: float) -> str:
        got: list = []
        host.view.page().runJavaScript(WATCH % int(seconds * 1000))
        pump(seconds + 0.15)
        limit = time.monotonic() + 6
        while not got or got[-1] is None:
            if time.monotonic() > limit:
                return "no frames at all"
            host.view.page().runJavaScript("JSON.stringify(window.__fps)", 0, lambda v: got.append(json.loads(v or "null")))
            pump(0.1)
        return "{:5.1f} fps  p95 {:5.1f} ms  worst {:6.1f} ms".format(*got[-1])

    host.present(load(args.visual))
    pump(20, lambda: bool(done))
    host.set_opacity(1.0)
    pump(1.5)
    print(f"{'alone':18s} {'':8s} {frames(2)}", flush=True)
    for name in args.sets:
        free = reader.read().gpu.free_mb
        said = subprocess.run([exe, "--list-devices"], capture_output=True, text=True, creationflags=0x08000000)
        believes = int((re.search(r"(\d+) MiB free", said.stdout + said.stderr) or [0, 0])[1])
        fit = max(1024, believes - int(free) + args.reserve)
        extra, live = settings(name, fit)
        server = Server(exe, args.model, extra, args.ctx, args.layers)
        try:
            start = time.monotonic()
            pump(120, lambda: server.ready() or server.proc.poll() is not None)
            if server.proc.poll() is not None:
                print(name, "did not start:", server.lines[-3:])
                continue
            pid = server.proc.pid
            knobs = {"cpu": limits.set_cpu_priority, "gpu": limits.set_gpu_priority,
                     "cores": lambda pid, n: limits.set_cores(pid, int(n))}
            did = [f"{what}={knobs[what](pid, value)}" for what, value in live]
            layers = next((m.group(1) for line in server.lines if (m := re.search(r"offloaded (\d+/\d+) layers", line))), "?")
            print(f"{name:18s} loaded in {time.monotonic() - start:.1f} s, {layers} layers, llama.cpp believed {believes} MB "
                  f"free, really {free:.0f}  {' '.join(did)}", flush=True)
            pump(0.8)
            print(f"{name:18s} {'idle':8s} {frames(2)}", flush=True)
            server.write()
            pump(20, lambda: len(server.tokens) > 2)
            if args.late and len(server.tokens) > 2:               # a visual that opens while the model works
                alone, t0 = len(server.tokens), time.monotonic()
                pump(2)
                was = (len(server.tokens) - alone) / (time.monotonic() - t0)
                done.clear()
                t0 = time.monotonic()
                host.present(load(args.late))
                pump(30, lambda: bool(done))
                print(f"{name:18s} {'opening':8s} {args.late} drawn after {time.monotonic() - t0:.2f} s; the model wrote {was:.1f} tok/s before")
                pump(0.6)
            if len(server.tokens) < 3:
                shot = reader.read()
                mine = next((p for p in shot.procs if p.pid == pid), monitor.Proc(0, 0, ""))
                print(f"{name:18s} wrote {len(server.tokens)} tokens in 20 s; holds {mine.vram_mb:.0f} MB, spilled {mine.shared_mb:.0f} MB, "
                      f"CPU {mine.cpu:.0f} %, GPU {shot.gpu.load:.0f} %, {shot.gpu.free_mb:.0f} MB free; {frames(2)}", flush=True)
                continue
            first = reader.read()
            before, t0 = len(server.tokens), time.monotonic()
            pace = frames(args.seconds)
            speed = (len(server.tokens) - before) / (time.monotonic() - t0)
            shot = reader.read()
            mine = next((p for p in shot.procs if p.pid == pid), None)
            spill = f"spilled {mine.shared_mb:.0f} MB, holds {mine.vram_mb:.0f} MB, CPU {mine.cpu:.0f} %" if mine else ""
            print(f"{name:18s} {'writing':8s} {pace}  {speed:5.1f} tok/s  {spill}, all CPU {shot.cpu:.0f} %, GPU {shot.gpu.load:.0f} %, "
                  f"{shot.gpu.free_mb:.0f} MB free (since {shot.at - first.at:.0f} s)", flush=True)
        finally:
            server.close()
            pump(1.2)
    reader.close()
    host.shutdown()
    window.close()
    pump(0.3)
    return 0


if __name__ == "__main__":
    sys.exit(main())
