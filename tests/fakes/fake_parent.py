"""Simulates an Arnold process that crashes: it starts a long-running child the way Arnold does
(a venv interpreter, which on Windows is a launcher that starts the real interpreter as its own
child), puts it into the kill-on-close job, prints the pids of the child and of everything the
child started, and dies without running any cleanup code. argv[1] is Arnold's ``src`` folder."""
import os
import subprocess
import sys
import time

sys.path.insert(0, sys.argv[1])
from arnold.core import procjob  # noqa: E402

child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
time.sleep(0.5)                       # give a launcher time to start its real interpreter first
assigned = procjob.assign_tree(child.pid)
time.sleep(0.2)
descendants = procjob.descendants(child.pid)
print(" ".join(str(p) for p in [int(assigned), child.pid, *descendants]), flush=True)
os._exit(0)
