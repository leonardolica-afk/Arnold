"""Discovery helpers, GGUF header reader, model registry, cache scan and compatibility
(ported from test_hf_listing.py and test_download_registry.py)."""
from __future__ import annotations

import json
import os

import pytest

from arnold.models import compat, gguf
from arnold.models.hub import (ALL_KINDS, CANDIDATE_DISCLAIMER, KIND_INTERNAL, KIND_INVALID, MIN_GGUF_BYTES,
                               build_error, build_listing, build_repo_details, format_count, format_params,
                               format_size, is_auxiliary_gguf, is_gguf_name, is_split_part, parse_quant,
                               recommend_file, select_candidates, summarize_model, validate_repo_id)
from arnold.models.registry import ModelRegistry, display_name, make_key, scan_hf_cache
from helpers import make_gguf

REV = "a" * 40


# -- discovery helpers ----------------------------------------------------------------------
@pytest.mark.parametrize("bad", ["", "   ", "noslash", "a/b/c", "/b", "a/", "https://huggingface.co/a/b",
                                 "a b/c", "a/b c", "-a/b", "a/b?x=1"])
def test_invalid_repo_ids_rejected(bad):
    assert validate_repo_id(bad) == (None, KIND_INVALID)


@pytest.mark.parametrize("raw, normalised", [("Qwen/Qwen3-4B-GGUF", "Qwen/Qwen3-4B-GGUF"),
                                             ("  owner/name.v2_x  ", "owner/name.v2_x"),
                                             ("/owner/name/", "owner/name")])
def test_valid_repo_ids_normalised(raw, normalised):
    assert validate_repo_id(raw) == (normalised, None)


def test_gguf_name_split_and_auxiliary_detection():
    assert is_gguf_name("x.GGUF") and not is_gguf_name("x.bin") and not is_gguf_name("")
    assert is_split_part("model-00002-of-00005.gguf") and is_split_part("dir/m-0001-of-0003.gguf")
    assert not is_split_part("model-Q4_K_M.gguf")
    assert is_auxiliary_gguf("mmproj-F16.gguf") and is_auxiliary_gguf("x.imatrix.gguf")


@pytest.mark.parametrize("name, quant", [("Qwen3-4B-Instruct-2507-Q4_K_M.gguf", "Q4_K_M"),
                                         ("model.IQ4_XS.gguf", "IQ4_XS"), ("m-UD-Q4_K_XL.gguf", "UD-Q4_K_XL"),
                                         ("m-f16.gguf", "F16"), ("plain.gguf", "")])
def test_parse_quant(name, quant):
    assert parse_quant(name) == quant


def siblings():
    big = 3 * 2**30
    return [{"rfilename": "README.md", "size": 10},
            {"rfilename": "m-Q8_0.gguf", "size": 8 * 2**30},
            {"rfilename": "m-Q4_K_M.gguf", "size": big, "lfs": {"sha256": "ab" * 32}},
            {"rfilename": "m-Q2_K.gguf", "size": 2 * 2**30},
            {"rfilename": "big/m-BF16-00001-of-00002.gguf", "size": 9 * 2**30},
            {"rfilename": "mmproj-f16.gguf", "size": 600 * 2**20},
            {"rfilename": "tiny.gguf", "size": 100},
            {"rfilename": "unknown-Q5_K_M.gguf"}]


def test_only_loadable_single_file_ggufs_are_candidates():
    files, skipped = select_candidates(siblings())
    names = [f["path"] for f in files]
    assert names == ["m-Q2_K.gguf", "m-Q4_K_M.gguf", "m-Q8_0.gguf", "unknown-Q5_K_M.gguf"]   # sorted by size
    assert skipped == {"not_gguf": 1, "split_parts": 1, "too_small": 1, "size_unknown": 1, "auxiliary": 1}
    q4 = files[1]
    assert q4["sha256"] == "ab" * 32 and q4["quant"] == "Q4_K_M" and q4["recommended"] is True
    assert files[-1]["size"] is None and files[-1]["size_text"] == "unknown"


def test_recommend_file_respects_the_budget():
    files, _ = select_candidates(siblings())
    assert recommend_file(files)["path"] == "m-Q4_K_M.gguf"
    assert recommend_file(files, budget_bytes=int(2.5 * 2**30))["path"] == "m-Q2_K.gguf"
    assert recommend_file(files, budget_bytes=10) is None


def test_formatters():
    assert format_size(None) == "unknown" and format_size(-1) == "unknown"
    assert format_size(512) == "512 B" and format_size(3 * 2**30) == "3.0 GiB"
    assert format_params(4_022_468_096) == "4.0B" and format_params(15_000_000) == "15M" and format_params(None) == "?"
    assert format_count(1_536_347) == "1.5M" and format_count(235) == "235" and format_count(None) == "-"
    assert MIN_GGUF_BYTES == 2**20


def test_listing_and_errors_are_structured():
    listing = build_listing("o/r", siblings())
    assert listing["revision"] == "main" and listing["requested_revision"] is None
    assert listing["disclaimer"] == CANDIDATE_DISCLAIMER and listing["ok"] is True
    assert build_listing("o/r", [], revision=REV)["revision"] == REV
    error = build_error("o/r", "offline", "No network", "ConnectError")
    assert error == {"ok": False, "repo_id": "o/r", "error": "No network", "kind": "offline", "detail": "ConnectError"}
    assert build_error("o/r", "made-up-kind", "x")["kind"] == KIND_INTERNAL
    assert "offline" in ALL_KINDS and "integrity" in ALL_KINDS


def test_summarize_model_and_repo_details():
    info = {"id": "unsloth/Qwen3-4B-Instruct-2507-GGUF", "sha": REV, "downloads": 1536347, "likes": 235,
            "lastModified": "2025-08-20T10:00:00", "pipeline_tag": "text-generation",
            "tags": ["gguf", "license:apache-2.0", "base_model:Qwen/Qwen3-4B-Instruct-2507", "region:us"],
            "gguf": {"architecture": "qwen3", "total": 4_022_468_096, "context_length": 262144,
                     "chat_template": "{{ x }}"},
            "siblings": siblings()}
    s = summarize_model(info)
    assert s["author"] == "unsloth" and s["license"] == "apache-2.0" and s["architecture"] == "qwen3"
    assert s["params"] == 4_022_468_096 and s["has_chat_template"] is True and s["last_modified"] == "2025-08-20"
    assert s["base_models"] == ["Qwen/Qwen3-4B-Instruct-2507"] and "region:us" not in s["tags"]
    details = build_repo_details(info)
    assert details["revision"] == REV and details["total_files"] == len(siblings()) and len(details["files"]) == 4


# -- compatibility -------------------------------------------------------------------------
def test_compatibility_is_judged_from_metadata():
    assert compat.assess("qwen3", True)[0] == compat.OK
    assert compat.assess("llama", False)[0] == compat.WARN
    assert compat.assess("made-up-arch", True)[0] == compat.BAD
    assert compat.assess("bert", True)[0] == compat.BAD
    assert compat.assess("", None)[0] == compat.UNKNOWN
    assert compat.assess("qwen3", True, "feature-extraction")[0] == compat.BAD
    assert compat.assess("gemma3", True, "image-text-to-text")[0] == compat.WARN


def test_memory_fit_estimates():
    gb = 2**30
    assert compat.estimate_fit(None, 8192, 16000, 32000)["level"] == compat.UNKNOWN
    assert compat.estimate_fit(int(2.5 * gb), 8192, 16000, 32000)["level"] == compat.OK
    assert compat.estimate_fit(20 * gb, 8192, 16000, 32000)["level"] == compat.WARN
    assert compat.estimate_fit(80 * gb, 8192, 16000, 32000)["level"] == compat.BAD
    assert compat.estimate_fit(4 * gb, 8192, None, 32000)["text"].endswith("CPU only (slow)")
    assert compat.kv_cache_bytes(36, 8192, 8, 128) == 36 * 8192 * 8 * 256 * 2
    assert compat.kv_cache_bytes(None, 8192, 8, 128) is None


# -- GGUF header ----------------------------------------------------------------------------
def test_gguf_summary(tmp_path):
    path = make_gguf(tmp_path / "m.gguf", arch="qwen3", ctx=32768, layers=36, heads=32, embd=4096,
                     tensors=((4096, 4096), (4096,)))
    s = gguf.summarize(path)
    assert s["architecture"] == "qwen3" and s["context_length"] == 32768 and s["n_layers"] == 36
    assert s["file_type"] == "Q4_K_M" and s["has_chat_template"] is True and s["gguf_version"] == 3
    assert s["parameters"] == 4096 * 4096 + 4096 and s["head_dim_k"] == 128
    assert gguf.looks_like_gguf(path)


def test_gguf_rejects_bad_files(tmp_path):
    bad = make_gguf(tmp_path / "bad.gguf", magic=b"NOPE")
    with pytest.raises(gguf.GGUFError):
        gguf.summarize(bad)
    good = make_gguf(tmp_path / "trunc.gguf")
    truncated = tmp_path / "t.gguf"
    truncated.write_bytes(good.read_bytes()[:40])
    with pytest.raises(gguf.GGUFError):
        gguf.summarize(truncated)
    assert not gguf.looks_like_gguf(tmp_path / "missing.gguf")


# -- registry -------------------------------------------------------------------------------
def test_add_with_complete_metadata_and_key_format(qapp, tmp_path):
    reg = ModelRegistry()
    path = make_gguf(tmp_path / "Qwen3-4B-Q4_K_M.gguf", arch="qwen3")
    entry = reg.add(path=str(path), repo_id="o/r", revision=REV, filename="Qwen3-4B-Q4_K_M.gguf", sha256="ab" * 32,
                    verified=True, license="apache-2.0")
    assert entry["key"] == make_key("o/r", REV, "Qwen3-4B-Q4_K_M.gguf") == f"o/r@{REV}:Qwen3-4B-Q4_K_M.gguf"
    assert entry["architecture"] == "qwen3" and entry["verified"] is True and entry["missing"] is False
    assert entry["quant"] == "Q4_K_M" and entry["license"] == "apache-2.0"
    assert reg.get(entry["key"])["path"] == str(path) and reg.find("o/r", REV, "Qwen3-4B-Q4_K_M.gguf")
    assert display_name(entry) == "Qwen3-4B-Q4_K_M"
    assert "loaded" not in entry          # load state belongs to the runtime, never to the library


def test_no_duplicates_but_revisions_and_quants_are_distinct(qapp, tmp_path):
    reg = ModelRegistry()
    a = make_gguf(tmp_path / "rev1" / "m-Q4_K_M.gguf")
    b = make_gguf(tmp_path / "rev2" / "m-Q4_K_M.gguf")
    c = make_gguf(tmp_path / "rev1" / "m-Q8_0.gguf", file_type=7)
    reg.add(path=str(a), repo_id="o/r", revision="1" * 40, filename="m-Q4_K_M.gguf")
    reg.add(path=str(a), repo_id="o/r", revision="1" * 40, filename="m-Q4_K_M.gguf")
    reg.add(path=str(b), repo_id="o/r", revision="2" * 40, filename="m-Q4_K_M.gguf")
    reg.add(path=str(c), repo_id="o/r", revision="1" * 40, filename="m-Q8_0.gguf")
    assert len(reg.entries()) == 3


def test_local_file_entries_and_refusals(qapp, tmp_path):
    reg = ModelRegistry()
    path = make_gguf(tmp_path / "my model with spaces.gguf")
    entry = reg.add(path=str(path), source="file")
    assert entry["key"].startswith("file:") and reg.by_path(str(path))
    with pytest.raises(FileNotFoundError):
        reg.add(path=str(tmp_path / "missing.gguf"))
    not_gguf = tmp_path / "notes.gguf"
    not_gguf.write_text("hello")
    with pytest.raises(gguf.GGUFError):
        reg.add(path=str(not_gguf))
    assert len(reg.entries()) == 1


def test_missing_files_are_flagged_not_dropped(qapp, tmp_path):
    reg = ModelRegistry()
    path = make_gguf(tmp_path / "m.gguf")
    entry = reg.add(path=str(path), repo_id="o/r", revision=REV, filename="m.gguf")
    os.remove(path)
    reg.refresh_presence()
    assert reg.get(entry["key"])["missing"] is True
    assert ModelRegistry().get(entry["key"])["missing"] is True       # also after a restart


def test_remove_only_affects_the_registry(qapp, tmp_path, isolated_data_dir):
    reg = ModelRegistry()
    path = make_gguf(tmp_path / "m.gguf")
    entry = reg.add(path=str(path), repo_id="o/r", revision=REV, filename="m.gguf")
    assert reg.remove(entry["key"])["key"] == entry["key"]
    assert path.is_file() and reg.remove("nope") is None
    saved = json.loads((isolated_data_dir / "models.json").read_text(encoding="utf-8"))
    assert saved == {"schema": 1, "models": []}


def test_registry_persists_immediately(qapp, tmp_path):
    path = make_gguf(tmp_path / "m.gguf")
    ModelRegistry().add(path=str(path), repo_id="o/r", revision=REV, filename="m.gguf")
    assert len(ModelRegistry().entries()) == 1


def test_scan_finds_complete_single_file_models_only(tmp_path):
    cache = tmp_path / "hub"
    snap = cache / "models--owner--Some-Model-GGUF" / "snapshots" / REV
    make_gguf(snap / "Some-Model-Q4_K_M.gguf", pad_to=MIN_GGUF_BYTES + 10)
    make_gguf(snap / "sub" / "Other-Q8_0.gguf", pad_to=MIN_GGUF_BYTES + 10)
    make_gguf(snap / "Split-00001-of-00002.gguf", pad_to=MIN_GGUF_BYTES + 10)
    make_gguf(snap / "mmproj-F16.gguf", pad_to=MIN_GGUF_BYTES + 10)
    make_gguf(snap / "tiny.gguf")                                       # placeholder size
    (snap / "broken.gguf").write_bytes(b"NOTGGUF" + b"\0" * (MIN_GGUF_BYTES + 10))
    blobs = cache / "models--owner--Some-Model-GGUF" / "blobs"
    blobs.mkdir(parents=True)
    (blobs / "abc.incomplete").write_bytes(b"\0" * 100)
    found = sorted(scan_hf_cache(cache), key=lambda f: f["filename"])
    assert [f["filename"] for f in found] == ["Some-Model-Q4_K_M.gguf", "sub/Other-Q8_0.gguf"]
    assert found[0]["repo_id"] == "owner/Some-Model-GGUF" and found[0]["revision"] == REV
    assert scan_hf_cache(tmp_path / "does-not-exist") == []
