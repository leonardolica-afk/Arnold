"""What is over is deleted without taking its owner along.

A slot connected to a child process or a request may hold the last reference to the object that owns it. That owner then
dies inside the child's destructor and deletes the child a second time: the process aborts, once in a while and always
somewhere else. Each case runs in a process of its own, because it aborts when it is wrong."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent

START = """
import sys, time
sys.path[:0] = [{src!r}, {tests!r}]
from pathlib import Path
from PySide6.QtCore import QCoreApplication
from helpers import FAKES, flush_deletes, wait_until
app, heard = QCoreApplication([]), []

def slowly(*got):
    heard.append(got)
    time.sleep(0.05)                        # longer than one pass of the event loop: the delete stays queued
"""

CASES = {
    "a search on Hugging Face": """
from arnold.models import hub_client
hub_client.helper_argv = lambda *args: (sys.executable, ["-I", "missing.py", *args])
owner = hub_client.HubClient()
owner.search_finished.connect(slowly)
owner.search("x")
assert wait_until(app, lambda: heard, 15)
""",
    "a download": """
from arnold.models import downloads
class Registry:
    def find(self, *_): return None
downloads.helper_argv = lambda *args: (sys.executable, ["-I", "missing.py", *args])
owner = downloads.DownloadManager(Registry(), cache_dir="nowhere")
owner.job_changed.connect(lambda _id, seen=[]: seen.append(1) or (len(seen) > 1 and slowly()))
owner.request("o/r", "c" * 40, "m.gguf")
assert wait_until(app, lambda: heard, 15)
""",
    "a model server that stops": """
from arnold.models import runtime
runtime.launch_command = lambda exe, args: (sys.executable, ["-I", "-c", "raise SystemExit(3)"])
owner = runtime.LlamaServer()
owner.failed.connect(slowly)
assert owner.start({{"path": __import__("shiboken6").__file__}}, Path(sys.executable))
assert wait_until(app, lambda: heard, 15)
""",
    "a question to the model server": """
from arnold.models import runtime
from helpers import FakeOpenAI
owner = runtime.LlamaServer()
owner._proc, owner.port = 1, int(FakeOpenAI().url.rsplit(":", 1)[1])
owner._request("/health", False, slowly)
assert wait_until(app, lambda: heard, 15)
""",
}

END = """
del owner                                   # only the connection of what is over still holds it
flush_deletes()
print("alive")
"""


@pytest.mark.parametrize("name", CASES)
def test_what_is_over_does_not_take_its_owner_along(name):
    code = (START + CASES[name]).format(src=str(HERE.parent / "src"), tests=str(HERE)) + END
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert (run.returncode, run.stdout.strip()) == (0, "alive"), run.stderr[-900:]


def test_what_is_retired_lives_until_the_event_loop_deletes_it(qapp):
    """It leaves its parent at once, but a slot of its own may still be running: nothing may delete it before that."""
    import shiboken6
    from PySide6.QtCore import QObject

    from arnold.core.qtlife import retire
    from helpers import flush_deletes

    owner = QObject()
    child = QObject(owner)
    gone = []
    child.destroyed.connect(lambda: gone.append(1))
    retire(child)
    retire(child)                                           # saying it twice is harmless
    room = child.parent()
    assert room is not owner and room.parent() is qapp and not owner.children()
    del child                                               # nobody in Python holds it: it still waits for the loop
    assert not gone and len(room.children()) >= 1
    flush_deletes()
    assert gone == [1] and shiboken6.isValid(room) and shiboken6.isValid(owner)
