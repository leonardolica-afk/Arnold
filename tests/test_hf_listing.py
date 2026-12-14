"""Tests for the Hugging Face repository listing.

The hub is never contacted: metadata is faked, and the child-process wrapper
is exercised with a fake helper script so no network and no real model file
is involved. A real repository lookup is UNVERIFIED.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from src.arnold.hf_listing import (
    CANDIDATE_DISCLAIMER,
    KIND_INTERNAL,
    KIND_INVALID,
    KIND_NOT_FOUND,
    KIND_OFFLINE,
    KIND_RESTRICTED,
    KIND_TIMEOUT,
    KIND_UNSUPPORTED,
    MIN_GGUF_BYTES,
    HfListingProcess,
    build_error,
    build_listing,
    format_size,
    is_gguf_name,
    is_split_part,
    select_candidates,
    validate_repo_id,
)


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


@dataclass
class FakeSibling:
    """Stands in for huggingface_hub's RepoSibling."""

    rfilename: str
    size: object = None


def pump(ms: int = 300) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def make_listing(qapp, **kwargs):
    proc = HfListingProcess(**kwargs)
    return proc


# ----------------------------------------------------------------------
# Repository id validation
# ----------------------------------------------------------------------
@pytest.mark.parametrize("text", ["", "   ", "owner", "a/b/c", "owner/", "/repo",
                                 "https://huggingface.co/owner/repo", "own er/repo"])
def test_invalid_repo_ids_rejected(text):
    normalised, kind = validate_repo_id(text)
    assert normalised is None
    assert kind == KIND_INVALID


@pytest.mark.parametrize("text,expected", [
    ("owner/repo", "owner/repo"),
    ("  owner/repo  ", "owner/repo"),
    ("Owner/Repo", "Owner/Repo"),
    ("owner/repo/", "owner/repo"),
])
def test_valid_repo_ids_normalised(text, expected):
    normalised, kind = validate_repo_id(text)
    assert normalised == expected
    assert kind is None


# ----------------------------------------------------------------------
# Candidate selection
# ----------------------------------------------------------------------
def test_only_single_file_gguf_are_candidates():
    siblings = [
        FakeSibling("README.md", 1024),
        FakeSibling("config.json", 2048),
        FakeSibling("model-Q4_K_M.gguf", 4 * 1024 ** 3),
        FakeSibling("nested/other.Q8_0.gguf", 2 * 1024 ** 3),
        FakeSibling("weights.gguf.bak", 10 * 1024 ** 3),
    ]
    candidates, skipped = select_candidates(siblings)
    assert [c["name"] for c in candidates] == ["model-Q4_K_M.gguf", "other.Q8_0.gguf"]
    assert skipped["not_gguf"] == 3


def test_split_parts_excluded():
    siblings = [
        FakeSibling("model-00001-of-00003.gguf", 4 * 1024 ** 3),
        FakeSibling("model-00002-of-00003.gguf", 4 * 1024 ** 3),
    ]
    candidates, skipped = select_candidates(siblings)
    assert candidates == []
    assert skipped["split_parts"] == 2


def test_tiny_gguf_excluded_but_large_kept():
    candidates, skipped = select_candidates([
        FakeSibling("tiny.gguf", MIN_GGUF_BYTES - 1),
        FakeSibling("big.gguf", MIN_GGUF_BYTES + 1),
    ])
    assert [c["name"] for c in candidates] == ["big.gguf"]
    assert skipped["too_small"] == 1


def test_unknown_size_kept_and_labelled():
    candidates, skipped = select_candidates([FakeSibling("mystery.gguf", None)])
    assert candidates[0]["size"] is None
    assert candidates[0]["size_text"] == "unknown"
    assert skipped["size_unknown"] == 1


def test_sizes_are_reported():
    candidates, _ = select_candidates([
        FakeSibling("a.gguf", 1024 ** 3),
        FakeSibling("b.gguf", 512 * 1024 ** 2),
    ])
    assert candidates[0]["size_text"] == "1.0 GiB"
    assert candidates[1]["size_text"] == "512.0 MiB"


def test_candidates_sorted_by_path():
    candidates, _ = select_candidates([
        FakeSibling("z.gguf", 4 * 1024 ** 3),
        FakeSibling("a.gguf", 4 * 1024 ** 3),
    ])
    assert [c["path"] for c in candidates] == ["a.gguf", "z.gguf"]


def test_is_gguf_name_and_split_detection():
    assert is_gguf_name("a.gguf") and is_gguf_name("A.GGUF")
    assert not is_gguf_name("a.gguf.part")
    assert is_split_part("dir/m-00001-of-00004.gguf")
    assert not is_split_part("model.gguf")


def test_format_size_unknown():
    assert format_size(None) == "unknown"
    assert format_size("nonsense") == "unknown"
    assert format_size(2048) == "2.0 KiB"


# ----------------------------------------------------------------------
# Structured payloads
# ----------------------------------------------------------------------
def test_build_listing_reports_revision_and_disclaimer():
    payload = build_listing(
        "owner/repo",
        [FakeSibling("m.gguf", 4 * 1024 ** 3), FakeSibling("x.txt", 5)],
        revision="abc123",
        total_files=2,
    )
    assert payload["ok"] is True
    assert payload["repo_id"] == "owner/repo"
    assert payload["revision"] == "abc123"
    assert payload["requested_revision"] == "abc123"
    assert payload["total_files"] == 2
    assert payload["disclaimer"] == CANDIDATE_DISCLAIMER
    json.dumps(payload)  # must be serialisable for the child-process boundary


def test_build_listing_defaults_revision_to_main():
    payload = build_listing("owner/repo", [])
    assert payload["revision"] == "main"
    assert payload["files"] == []


def test_build_error_is_structured():
    payload = build_error("owner/repo", KIND_OFFLINE, "No network.", "detail")
    assert payload == {
        "ok": False,
        "repo_id": "owner/repo",
        "error": "No network.",
        "kind": KIND_OFFLINE,
        "detail": "detail",
    }


def test_build_error_rejects_unknown_kind():
    payload = build_error("o/r", "made-up-kind", "msg")
    assert payload["kind"] == KIND_INTERNAL


# ----------------------------------------------------------------------
# Child-process wrapper
# ----------------------------------------------------------------------
@pytest.fixture
def helper(tmp_path):
    """A fake helper that prints canned JSON, so no network is touched."""

    def make(stdout: str = "", stderr: str = "", exit_code: int = 0, sleep_s: float = 0.0):
        path = tmp_path / "fake_helper.py"
        path.write_text(
            "import sys, time\n"
            f"time.sleep({sleep_s})\n"
            f"sys.stdout.write({stdout!r})\n"
            f"sys.stderr.write({stderr!r})\n"
            f"sys.exit({exit_code})\n",
            encoding="utf-8",
        )
        return str(path)

    return make


def test_listing_success_renders(qapp, helper):
    payload = build_listing(
        "owner/repo",
        [FakeSibling("model.gguf", 4 * 1024 ** 3)],
        revision="deadbeef",
    )
    proc = make_listing(qapp, helper_script=helper(stdout=json.dumps(payload) + "\n"))
    results = []
    proc.finished_lookup.connect(results.append)

    assert proc.list_files("owner/repo") is None
    pump(1500)

    assert len(results) == 1
    result = results[0]
    assert result["ok"] is True
    assert result["revision"] == "deadbeef"
    assert result["files"][0]["name"] == "model.gguf"
    assert result["files"][0]["size_text"] == "4.0 GiB"
    assert proc.busy is False


def test_takes_last_json_line(qapp, helper):
    payload = build_listing("owner/repo", [FakeSibling("m.gguf", 4 * 1024 ** 3)])
    script = helper(stdout="some chatty line\n" + json.dumps(payload) + "\n")
    proc = make_listing(qapp, helper_script=script)
    results = []
    proc.finished_lookup.connect(results.append)

    proc.list_files("owner/repo")
    pump(1500)

    assert results[0]["ok"] is True


def test_helper_receives_repo_and_revision_as_argv(qapp, helper, tmp_path):
    seen = tmp_path / "argv.txt"
    path = tmp_path / "echo_helper.py"
    path.write_text(
        "import sys, json\n"
        f"open({str(seen)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
        "print(json.dumps({'ok': True, 'repo_id': 'o/r', 'revision': 'v',"
        " 'files': [], 'skipped': {}, 'total_files': 0}))\n",
        encoding="utf-8",
    )
    proc = make_listing(qapp, helper_script=str(path))
    proc.list_files("owner/repo", revision="v1")
    pump(1500)

    assert json.loads(seen.read_text(encoding="utf-8")) == ["list", "owner/repo", "v1"]


@pytest.mark.parametrize("kind", [
    KIND_NOT_FOUND, KIND_RESTRICTED, KIND_OFFLINE, KIND_UNSUPPORTED, KIND_TIMEOUT,
])
def test_helper_error_kinds_pass_through(qapp, helper, kind):
    payload = build_error("owner/repo", kind, "something went wrong")
    proc = make_listing(qapp, helper_script=helper(stdout=json.dumps(payload)))
    results = []
    proc.finished_lookup.connect(results.append)

    proc.list_files("owner/repo")
    pump(1500)

    assert results[0]["ok"] is False
    assert results[0]["kind"] == kind


def test_invalid_id_never_starts_a_process(qapp, helper):
    started = []
    proc = make_listing(qapp, helper_script=helper(stdout="{}"))
    proc.lookup_started.connect(started.append)
    results = []
    proc.finished_lookup.connect(results.append)

    assert proc.list_files("not-a-repo") is None
    pump(300)

    assert started == []
    assert results[0]["kind"] == KIND_INVALID
    assert proc.busy is False


def test_duplicate_lookup_refused(qapp, helper):
    proc = make_listing(qapp, helper_script=helper(sleep_s=1.5, stdout="{}"), timeout_ms=10000)
    proc.list_files("owner/repo")
    pump(100)
    assert proc.busy is True

    second = proc.list_files("other/repo")
    assert second is not None
    assert second["kind"] == KIND_INTERNAL
    assert proc.busy is True

    pump(2500)
    assert proc.busy is False


def test_busy_signals_bracket_the_lookup(qapp, helper):
    proc = make_listing(qapp, helper_script=helper(stdout='{"ok": true, "files": []}'))
    states = []
    proc.busy_changed.connect(states.append)

    proc.list_files("owner/repo")
    pump(1500)

    assert states == [True, False]


def test_timeout_reports_and_stops_child(qapp, helper):
    proc = make_listing(
        qapp, helper_script=helper(sleep_s=5, stdout="{}"), timeout_ms=300
    )
    results = []
    proc.finished_lookup.connect(results.append)

    proc.list_files("owner/repo")
    pump(1200)

    assert results[0]["kind"] == KIND_TIMEOUT
    assert proc.busy is False


def test_unparsable_output_reports_internal_error(qapp, helper):
    proc = make_listing(qapp, helper_script=helper(stdout="not json at all\n"))
    results = []
    proc.finished_lookup.connect(results.append)

    proc.list_files("owner/repo")
    pump(1500)

    assert results[0]["kind"] == KIND_INTERNAL
    assert "helper" in results[0]["error"].lower()


def test_missing_helper_script_reports_error(qapp, tmp_path):
    proc = make_listing(qapp, helper_script=str(tmp_path / "nope.py"))
    results = []
    proc.finished_lookup.connect(results.append)

    assert proc.list_files("owner/repo") is None
    pump(300)

    assert results[0]["kind"] == KIND_INTERNAL
    assert "helper script" in results[0]["error"].lower()


def test_hard_failure_reports_error(qapp, helper, tmp_path):
    missing_python = tmp_path / "not-a-python.exe"
    proc = make_listing(
        qapp,
        python_executable=str(missing_python),
        helper_script=helper(stdout="{}"),
    )
    results = []
    proc.finished_lookup.connect(results.append)

    proc.list_files("owner/repo")
    pump(500)

    assert results and results[0]["kind"] == KIND_INTERNAL
    assert "helper" in results[0]["error"].lower()