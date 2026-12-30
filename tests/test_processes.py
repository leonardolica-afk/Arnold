"""Child-process ownership (ported from test_p1_integration.py's orphan-cleanup case):
JSON-line framing, tree kill, and children dying with Arnold even when it crashes."""
from __future__ import annotations

import subprocess
import sys
import time

import pytest

from arnold.core.childproc import JsonLineProcess
from helpers import FAKES, wait_until

SRC = str(FAKES.parents[1] / "src")


def process_alive(pid: int) -> bool:
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.OpenProcess(0x00100000 | 0x1000, False, pid)   # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) == 0x102            # WAIT_TIMEOUT: still running
    finally:
        kernel32.CloseHandle(handle)


SCRIPT = r"""
import sys, time
sys.stdout.write('{"event": "first", "text": "caf'); sys.stdout.flush(); time.sleep(0.3)
sys.stdout.buffer.write('é"}\nplain text line\n'.encode('utf-8')); sys.stdout.flush()
sys.stderr.write('warning: something\n'); sys.stderr.flush()
sys.stdout.write('{"event": "last"}'); sys.stdout.flush()
sys.exit(3)
"""


def test_json_lines_are_framed_even_when_split(qapp):
    proc = JsonLineProcess(sys.executable, ["-I", "-c", SCRIPT])
    events, texts, exits = [], [], []
    proc.event.connect(events.append)
    proc.text.connect(texts.append)
    proc.exited.connect(lambda code, tail: exits.append((code, tail)))
    proc.start()
    assert wait_until(qapp, lambda: exits, 15)
    assert events == [{"event": "first", "text": "café"}, {"event": "last"}]   # final line had no newline
    assert "plain text line" in texts and exits[0][0] == 3 and "warning: something" in exits[0][1]


ECHO = r"""
import json, sys
for line in sys.stdin:
    print(json.dumps({"event": "echo", "path": json.loads(line)["path"]}, ensure_ascii=True), flush=True)
    break
"""


def test_non_ascii_text_reaches_a_child_intact(qapp):
    # A child started with -I reads stdin in the ANSI code page on Windows: what Arnold writes must not
    # depend on it (the voice worker could not find its models under "Área de Trabalho").
    proc = JsonLineProcess(sys.executable, ["-I", "-c", ECHO])
    events = []
    proc.event.connect(events.append)
    path = r"C:\Users\Lica\OneDrive\Área de Trabalho\Arnold\runtimes\voice-models\whisper-small — ação"
    proc.started.connect(lambda _pid: proc.write({"cmd": "load", "path": path}))
    proc.start()
    assert wait_until(qapp, lambda: events, 15)
    assert events[0]["path"] == path
    proc.kill()


def test_a_program_that_cannot_start_reports_once(qapp, tmp_path):
    proc = JsonLineProcess(str(tmp_path / "does-not-exist.exe"), [])
    exits = []
    proc.exited.connect(lambda code, tail: exits.append((code, tail)))
    proc.start()
    assert wait_until(qapp, lambda: exits, 10)
    qapp.processEvents()
    assert len(exits) == 1 and exits[0][0] == -2 and "Could not start" in exits[0][1]


@pytest.mark.skipif(sys.platform != "win32", reason="job objects are Windows-only")
def test_kill_tree_also_stops_grandchildren(qapp):
    code = ("import subprocess, sys, time; c = subprocess.Popen([sys.executable, '-c', 'import time; "
            "time.sleep(60)']); print('{\"child\": %d}' % c.pid, flush=True); time.sleep(60)")
    proc = JsonLineProcess(sys.executable, ["-I", "-c", code])
    events, exits = [], []
    proc.event.connect(events.append)
    proc.exited.connect(lambda c, t: exits.append(c))
    proc.start()
    assert wait_until(qapp, lambda: events, 15)
    grandchild = events[0]["child"]
    assert process_alive(grandchild)
    proc.kill(tree=True)
    assert wait_until(qapp, lambda: exits, 15)
    assert wait_until(qapp, lambda: not process_alive(grandchild), 10)


@pytest.mark.skipif(sys.platform != "win32", reason="job objects are Windows-only")
def test_children_die_with_arnold_even_after_a_crash():
    result = subprocess.run([sys.executable, "-I", str(FAKES / "fake_parent.py"), SRC], capture_output=True,
                            text=True, timeout=60)
    assigned, *pids = (int(x) for x in result.stdout.split())
    assert assigned == 1, result.stderr
    assert len(pids) >= 1
    deadline = time.monotonic() + 10
    while any(process_alive(p) for p in pids) and time.monotonic() < deadline:
        time.sleep(0.1)
    survivors = [p for p in pids if process_alive(p)]
    for p in survivors:   # never leave a stray process behind, even when the test fails
        subprocess.run(["taskkill", "/F", "/PID", str(p)], capture_output=True)
    assert not survivors, "a child (or the real interpreter behind a venv launcher) outlived its crashed parent"


@pytest.mark.skipif(sys.platform != "win32", reason="job objects are Windows-only")
def test_descendants_ignore_unrelated_processes():
    from arnold.core import procjob

    assert procjob.descendants(0) == []
    import os
    assert os.getpid() not in procjob.descendants(os.getpid())
