"""The Hugging Face helper process (ported from test_download_helper_contract.py and the
helper parts of test_hf_listing.py). Commands run in-process with huggingface_hub replaced
by fakes; the GUI-side clients run the real child-process plumbing against tests/fakes."""
from __future__ import annotations

import hashlib
import json
import socket
import sys
from types import SimpleNamespace

import pytest

import huggingface_hub
from arnold.models import hub_cli, hub_client
from helpers import FAKES, make_gguf, wait_until

REV = "c" * 40


def events(capsys) -> list[dict]:
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.strip()]


@pytest.fixture
def online(monkeypatch):
    monkeypatch.setattr(hub_cli, "preflight", lambda: None)


class FakeApi:
    models: list = []
    info = None
    error: Exception | None = None
    calls: list = []

    def __init__(self, token=None) -> None:
        assert token is False, "requests must be anonymous"

    def list_models(self, **kwargs):
        FakeApi.calls.append(("list_models", kwargs))
        if FakeApi.error:
            raise FakeApi.error
        return iter(FakeApi.models)

    def model_info(self, repo_id, **kwargs):
        FakeApi.calls.append(("model_info", repo_id, kwargs))
        if FakeApi.error:
            raise FakeApi.error
        return FakeApi.info


@pytest.fixture
def fake_api(monkeypatch):
    FakeApi.models, FakeApi.info, FakeApi.error, FakeApi.calls = [], None, None, []
    monkeypatch.setattr(huggingface_hub, "HfApi", FakeApi)
    return FakeApi


# -- search / repo --------------------------------------------------------------------------
def test_search_is_anonymous_gguf_only_and_structured(capsys, online, fake_api):
    fake_api.models = [{"id": "o/A-GGUF", "downloads": 5, "tags": ["license:mit"], "gguf": {"architecture": "llama"}}]
    assert hub_cli.main(["search", "qwen", "--sort", "nonsense", "--limit", "500"]) == 0
    out = events(capsys)
    assert out[-1]["event"] == "search" and out[-1]["results"][0]["id"] == "o/A-GGUF"
    _, kwargs = fake_api.calls[0]
    assert kwargs["filter"] == "gguf" and kwargs["sort"] == "downloads" and kwargs["limit"] == 100


def test_network_errors_are_classified(capsys, online, fake_api):
    fake_api.error = ConnectionError("[WinError 10061] connection refused")
    assert hub_cli.main(["search", "x"]) == 1
    error = events(capsys)[-1]
    assert error["event"] == "error" and error["kind"] == "offline" and error["ok"] is False


@pytest.mark.parametrize("exc_name, kind", [("RepositoryNotFoundError", "not_found"),
                                            ("GatedRepoError", "restricted"),
                                            ("RevisionNotFoundError", "not_found")])
def test_hub_errors_keep_their_kind(capsys, online, fake_api, exc_name, kind):
    from huggingface_hub import errors

    exc_type = getattr(errors, exc_name)
    try:
        exc = exc_type("nope", response=SimpleNamespace(status_code=404, headers={}, request=None))
    except TypeError:
        exc = exc_type("nope")
    fake_api.error = exc
    assert hub_cli.main(["repo", "o/r"]) == 1
    assert events(capsys)[-1]["kind"] == kind


def test_invalid_repo_id_never_reaches_the_network(capsys, fake_api):
    assert hub_cli.main(["repo", "not a repo"]) == 1
    assert events(capsys)[-1]["kind"] == "invalid" and fake_api.calls == []


def test_bad_arguments_are_reported_as_json(capsys):
    assert hub_cli.main(["download", "only-one-arg"]) == 2
    assert events(capsys)[-1]["kind"] == "invalid"


def test_preflight_fails_fast_when_the_hub_is_unreachable(monkeypatch):
    from huggingface_hub import constants

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]          # nothing listens here once the socket closes
    monkeypatch.setattr(constants, "HF_HUB_OFFLINE", False)
    monkeypatch.setattr(constants, "ENDPOINT", f"http://127.0.0.1:{port}")
    monkeypatch.setattr("urllib.request.getproxies", lambda: {})
    kind, message = hub_cli.preflight()
    assert kind == "offline" and "127.0.0.1" in message
    monkeypatch.setattr(constants, "HF_HUB_OFFLINE", True)
    assert hub_cli.preflight()[0] == "offline"


def test_preflight_succeeds_against_a_listening_endpoint(monkeypatch):
    from huggingface_hub import constants

    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        monkeypatch.setattr(constants, "HF_HUB_OFFLINE", False)
        monkeypatch.setattr(constants, "ENDPOINT", f"http://127.0.0.1:{server.getsockname()[1]}")
        monkeypatch.setattr("urllib.request.getproxies", lambda: {})
        assert hub_cli.preflight() is None


# -- download ---------------------------------------------------------------------------------
@pytest.fixture
def fake_download(monkeypatch, tmp_path):
    state = {"calls": [], "content": None}

    def hf_hub_download(**kwargs):
        state["calls"].append(kwargs)
        target = tmp_path / "cache" / kwargs["filename"]
        if state["content"] is None:
            make_gguf(target, pad_to=4096)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(state["content"])
        bar = kwargs["tqdm_class"](total=target.stat().st_size)
        bar.update(target.stat().st_size)
        return str(target)

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", hf_hub_download)
    return state


def test_download_success_is_pinned_anonymous_and_verified(capsys, tmp_path, fake_download):
    make_gguf(tmp_path / "expected.gguf", pad_to=4096)
    data = (tmp_path / "expected.gguf").read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    code = hub_cli.main(["download", "o/r", REV, "m-Q4_K_M.gguf", "--cache-dir", str(tmp_path / "cache"),
                         "--expect-size", str(len(data)), "--expect-sha256", sha])
    out = events(capsys)
    assert code == 0, out
    call = fake_download["calls"][0]
    assert call["revision"] == REV and call["token"] is False and call["repo_id"] == "o/r"
    assert out[0]["event"] == "start" and out[-1]["event"] == "done"
    done = out[-1]
    assert done["verified"] is True and done["sha256"] == sha and done["size"] == len(data)
    assert done["gguf"]["architecture"] == "llama"


@pytest.mark.parametrize("args, kind", [
    (["download", "o/r", "main", "m.gguf"], "invalid"),                          # not pinned to a commit
    (["download", "o/r", REV, "m-00001-of-00002.gguf"], "incompatible"),         # split model
    (["download", "o/r", REV, "weights.safetensors"], "incompatible"),
    (["download", "bad id", REV, "m.gguf"], "invalid"),
])
def test_download_refusals(capsys, fake_download, args, kind):
    assert hub_cli.main(args) == 1
    assert events(capsys)[-1]["kind"] == kind and fake_download["calls"] == []


def test_sha_mismatch_removes_the_file(capsys, tmp_path, fake_download):
    code = hub_cli.main(["download", "o/r", REV, "m.gguf", "--cache-dir", str(tmp_path / "cache"),
                         "--expect-sha256", "0" * 64])
    assert code == 1
    assert events(capsys)[-1]["kind"] == "integrity"
    assert not (tmp_path / "cache" / "m.gguf").exists()


def test_size_mismatch_removes_the_file(capsys, tmp_path, fake_download):
    code = hub_cli.main(["download", "o/r", REV, "m.gguf", "--cache-dir", str(tmp_path / "cache"),
                         "--expect-size", "999999"])
    assert code == 1 and events(capsys)[-1]["kind"] == "integrity"
    assert not (tmp_path / "cache" / "m.gguf").exists()


def test_a_non_gguf_download_is_rejected(capsys, tmp_path, fake_download):
    fake_download["content"] = b"<html>error page</html>"
    assert hub_cli.main(["download", "o/r", REV, "m.gguf", "--cache-dir", str(tmp_path / "cache")]) == 1
    assert events(capsys)[-1]["kind"] == "incompatible"


def test_snapshot_requires_a_pin_and_valid_digests(capsys):
    assert hub_cli.main(["snapshot", "o/r", "main", "--pattern", "*"]) == 1
    assert events(capsys)[-1]["kind"] == "invalid"
    assert hub_cli.main(["snapshot", "o/r", REV, "--pattern", "*", "--expect", "model.safetensors=abc"]) == 1
    assert events(capsys)[-1]["kind"] == "invalid"


def test_snapshot_downloads_only_matching_files_and_verifies(capsys, tmp_path, fake_api, monkeypatch):
    content = {"rl_agent_config.json": b"{}", "model.safetensors": b"weights" * 100, "tokenizer/vocab.json": b"{}",
               "README.md": b"x"}
    root = tmp_path / "cache" / "snap"
    fake_api.info = SimpleNamespace(siblings=[
        SimpleNamespace(rfilename=name, size=len(data),
                        lfs=SimpleNamespace(sha256=hashlib.sha256(data).hexdigest()) if name.endswith("tensors")
                        else None) for name, data in content.items()])
    fetched = []

    def hf_hub_download(**kwargs):
        fetched.append(kwargs["filename"])
        target = root / kwargs["filename"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content[kwargs["filename"]])
        return str(target)

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", hf_hub_download)
    digest = hashlib.sha256(content["model.safetensors"]).hexdigest()
    code = hub_cli.main(["snapshot", "o/r", REV, "--pattern", "rl_agent_config.json", "--pattern",
                         "model.safetensors", "--pattern", "tokenizer/*", "--cache-dir", str(tmp_path / "cache"),
                         "--expect", f"model.safetensors={digest}"])
    out = events(capsys)
    assert code == 0, out
    assert sorted(fetched) == ["model.safetensors", "rl_agent_config.json", "tokenizer/vocab.json"]
    assert out[-1]["local_path"] == str(root) and out[-1]["verified"] == {"model.safetensors": True}


def test_snapshot_rejects_a_pinned_hash_the_hub_does_not_publish(capsys, tmp_path, fake_api, monkeypatch):
    data = b"weights"
    fake_api.info = SimpleNamespace(siblings=[SimpleNamespace(rfilename="model.safetensors", size=len(data),
                                                              lfs=SimpleNamespace(sha256="1" * 64))])

    def hf_hub_download(**kwargs):
        target = tmp_path / "snap" / kwargs["filename"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return str(target)

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", hf_hub_download)
    code = hub_cli.main(["snapshot", "o/r", REV, "--pattern", "model.safetensors", "--cache-dir", str(tmp_path),
                         "--expect", f"model.safetensors={hashlib.sha256(data).hexdigest()}"])
    assert code == 1 and events(capsys)[-1]["kind"] == "integrity"


# -- GUI side: HubClient over a real child process ---------------------------------------
@pytest.fixture
def fake_helper(monkeypatch):
    monkeypatch.setattr(hub_client, "helper_argv",
                        lambda *args: (sys.executable, ["-I", str(FAKES / "fake_hub_helper.py"), *args]))


def test_search_result_arrives_with_busy_signals(qapp, fake_helper):
    client = hub_client.HubClient()
    results, busy = [], []
    client.search_finished.connect(lambda seq, payload: results.append((seq, payload)))
    client.busy_changed.connect(lambda kind, value: busy.append((kind, value)))
    seq = client.search("qwen")
    assert wait_until(qapp, lambda: results, 20)
    assert results[0][0] == seq and results[0][1]["results"][0]["id"] == "owner/qwen-GGUF"
    assert busy == [("search", True), ("search", False)]


def test_a_newer_search_supersedes_an_older_one(qapp, fake_helper, monkeypatch):
    monkeypatch.setenv("FAKE_HUB_MODE", "slow_first")
    client = hub_client.HubClient()
    results = []
    client.search_finished.connect(lambda seq, payload: results.append((seq, payload["query"])))
    client.search("first")
    second = client.search("second")
    assert wait_until(qapp, lambda: results, 20)
    qapp.processEvents()
    assert results == [(second, "second")]           # the stale answer never arrives


@pytest.mark.parametrize("mode, kind", [("garbage", "internal"), ("silent", "internal")])
def test_helper_without_a_result_is_an_internal_error(qapp, fake_helper, monkeypatch, mode, kind):
    monkeypatch.setenv("FAKE_HUB_MODE", mode)
    client = hub_client.HubClient()
    results = []
    client.repo_finished.connect(lambda seq, payload: results.append(payload))
    client.repo("o/r")
    assert wait_until(qapp, lambda: results, 20)
    assert results[0]["ok"] is False and results[0]["kind"] == kind


def test_a_hanging_helper_times_out_and_is_stopped(qapp, fake_helper, monkeypatch):
    monkeypatch.setenv("FAKE_HUB_MODE", "hang")
    client = hub_client.HubClient(timeout_ms=1500)
    results = []
    client.search_finished.connect(lambda seq, payload: results.append(payload))
    client.search("x")
    assert wait_until(qapp, lambda: results, 15)
    assert results[0]["kind"] == "timeout"


def test_missing_helper_script_is_reported(qapp, monkeypatch, tmp_path):
    monkeypatch.setattr(hub_client, "helper_argv",
                        lambda *args: (sys.executable, ["-I", str(tmp_path / "missing.py"), *args]))
    client = hub_client.HubClient()
    results = []
    client.search_finished.connect(lambda seq, payload: results.append(payload))
    client.search("x")
    assert wait_until(qapp, lambda: results, 15)
    assert results[0]["ok"] is False and results[0]["kind"] == "internal"
