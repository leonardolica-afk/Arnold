"""The whole test suite in about a minute: every test, shared over many processes.

    .venv\\Scripts\\python.exe scripts\\run_tests.py [--processes 16] [test_eye test_voice ...]

Heavy tests are spread by the time they took last time, a parametrized test stays together, and each process works through
its share in the order of the files. A native crash of one process (an abort, an access violation) is found and named. The
complete log of every process stays in Temp until the next run: look there first when something fails only once.
Offscreen Qt, nothing of the owner's data (``tests/conftest.py``). Ends with 0 only if every collected test passed or was skipped."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(tempfile.gettempdir()) / "arnold-tests"
CRASH = re.compile(r"(?im)^.*(?:fatal python error|windows fatal exception).*$")


def pytest(*args: str) -> list[str]:
    return [sys.executable, "-X", "faulthandler", "-m", "pytest", "-p", "no:cacheprovider", *args]


def shares(ids: list[str], took: dict[str, float], n: int) -> list[list[str]]:
    """The tests as ``n`` lists that should take about the same time, each in the order they were collected."""
    groups: dict[str, list[str]] = {}
    for i in ids:
        groups.setdefault(re.sub(r"\[.*", "", i), []).append(i)
    weight = lambda members: sum(took.get(x, 0.05) for x in members) + 0.01       # noqa: E731
    bins: list[list] = [[0.0, []] for _ in range(n)]
    for members in sorted(groups.values(), key=weight, reverse=True):
        least = min(bins, key=lambda b: b[0])
        least[0] += weight(members)
        least[1] += members
    place = {x: k for k, x in enumerate(ids)}
    return [sorted(members, key=place.get) for _, members in bins if members]


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ask.add_argument("files", nargs="*", help="test files, with or without tests/ and .py; none = all")
    ask.add_argument("--processes", type=int, default=max(2, min(16, (os.cpu_count() or 4) * 2 // 3)))
    given = ask.parse_args()
    os.chdir(ROOT)
    files = [f"tests/{Path(f).stem}.py" for f in given.files] or ["tests"]
    missing = [f for f in files if not Path(f).exists()]
    if missing:
        print("no such file:", ", ".join(missing))
        return 2
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("part_*"):
        if old.is_file():
            old.unlink()
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONUTF8="1")
    env.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
    began = time.monotonic()
    found = subprocess.run(pytest(*files, "--collect-only", "-q"), env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
    ids = [line for line in found.stdout.splitlines() if "::" in line and not line.startswith(("ERROR", "FAILED", " "))]
    if found.returncode or not ids:
        print(found.stdout[-4000:] + found.stderr[-2000:])
        return 2
    memory = OUT / "durations.json"
    took = json.loads(memory.read_text("utf-8")) if memory.exists() else {}
    running = []
    for k, members in enumerate(shares(ids, took, given.processes)):
        names, log = OUT / f"part_{k}.args", OUT / f"part_{k}.log"
        names.write_text("\n".join(members), "utf-8")
        with open(log, "w", encoding="utf-8") as out:
            running.append((k, log, subprocess.Popen(
                pytest(f"@{names}", "-vv", "--durations=0", f"--basetemp={OUT / f'tmp_{k}'}"),
                env=env, stdout=out, stderr=subprocess.STDOUT)))
    passed = skipped = 0
    trouble: list[str] = []
    for k, log, process in running:
        code = process.wait()
        text = log.read_text("utf-8", "replace")
        spent: dict[str, float] = {}
        for seconds, name in re.findall(r"(?m)^([\d.]+)s (?:call|setup|teardown)\s+(tests/.+?)\s*$", text):
            spent[name] = spent.get(name, 0.0) + float(seconds)
        took.update(spent)
        last = text.strip().splitlines()[-1] if text.strip() else "(no output)"
        for word in ("passed", "skipped"):
            n = re.search(rf"(\d+) {word}", last)
            passed, skipped = passed + (int(n[1]) if n and word == "passed" else 0), skipped + (int(n[1]) if n and word == "skipped" else 0)
        crash = CRASH.search(text)
        if code or crash:
            trouble.append(f"process {k} ended with {code}: {crash[0].strip() if crash else last}   ({log})")
        trouble += [line[:230] for line in text.splitlines() if line.startswith(("FAILED ", "ERROR "))]
    memory.write_text(json.dumps(took), "utf-8")
    print(f"{passed} of {len(ids)} passed{f', {skipped} skipped' if skipped else ''}, in {time.monotonic() - began:.0f} s")
    print("\n".join(dict.fromkeys(trouble)))
    return 0 if passed + skipped == len(ids) and not trouble else 1


if __name__ == "__main__":
    raise SystemExit(main())
