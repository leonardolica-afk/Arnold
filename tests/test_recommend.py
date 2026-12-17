"""Model recommendations: ranking (offline, pure) and the service around the Hub helper."""
from __future__ import annotations

import datetime as dt
import sys

import pytest

from arnold.core.hardware import GpuInfo, HardwareInfo
from arnold.models import hub_client
from arnold.models import recommend as R
from helpers import wait_until

NOW = dt.datetime(2026, 12, 17, tzinfo=dt.timezone.utc)


def model(rid, params_b, downloads=10_000, arch="qwen3", chat=True, base=None, modified="2026-10-01", **kw):
    return {"id": rid, "params": int(params_b * 1e9), "downloads": downloads, "architecture": arch,
            "has_chat_template": chat, "pipeline_tag": "text-generation", "last_modified": modified,
            "base_models": [base] if base else [], "gated": False, **kw}


POOL = [
    model("a/Qwen3-4B-Instruct-GGUF", 4.0, 900_000, base="Qwen/Qwen3-4B-Instruct"),
    model("b/Qwen3-4B-Instruct-Q4_K_M-GGUF", 4.0, 5_000, base="Qwen/Qwen3-4B-Instruct"),   # same family
    model("c/Big-70B-GGUF", 70, 2_000_000, arch="llama"),                                     # too big
    model("d/Gemma-3-12B-it-GGUF", 12, 400_000, arch="gemma3"),
    model("e/Embed-GGUF", 0.5, 3_000_000, arch="bert"),                                      # not a chat model
    model("f/Gated-8B-GGUF", 8, 100_000, gated=True),
    model("g/Unknown-arch-GGUF", 7, 100_000, arch="nonsense"),
    model("h/Llama-3.1-8B-Instruct-GGUF", 8, 1_500_000, arch="llama"),
    model("i/NoParams-GGUF", 1, arch="qwen3") | {"params": None},
]


def test_ranking_keeps_compatible_models_that_fit_one_per_family():
    ranked = R.rank(POOL, vram_mb=12_288, ram_mb=32_768, now=NOW)
    ids = [r["id"] for r in ranked]
    assert "c/Big-70B-GGUF" not in ids and "e/Embed-GGUF" not in ids and "f/Gated-8B-GGUF" not in ids
    assert "g/Unknown-arch-GGUF" not in ids and "i/NoParams-GGUF" not in ids
    assert ids.count("a/Qwen3-4B-Instruct-GGUF") + ids.count("b/Qwen3-4B-Instruct-Q4_K_M-GGUF") == 1
    assert "a/Qwen3-4B-Instruct-GGUF" in ids                     # the popular copy wins its family
    assert all(r["estimate_mb"] <= 12_288 and r["place"] == "gpu" for r in ranked)
    assert ranked[0]["id"] in ("d/Gemma-3-12B-it-GGUF", "h/Llama-3.1-8B-Instruct-GGUF")
    assert "fits in GPU memory" in ranked[0]["why"]


def test_smaller_machines_get_smaller_models_and_cpu_only_uses_ram():
    small = [r["id"] for r in R.rank(POOL, vram_mb=6_144, ram_mb=16_384, now=NOW)]
    assert small and "d/Gemma-3-12B-it-GGUF" not in small and "h/Llama-3.1-8B-Instruct-GGUF" in small
    cpu = R.rank(POOL, vram_mb=0, ram_mb=8_192, now=NOW)
    assert cpu and all(r["place"] == "cpu" and r["estimate_mb"] <= 4_096 for r in cpu)


def test_rechecks_follow_hardware_changes_and_age():
    hw = HardwareInfo("CPU X", 16, 32_768, 20_000, [GpuInfo("RTX 4070", 12_282, 11_000)])
    fp = R.fingerprint(hw)
    assert fp == "RTX 4070:12|32|CPU X"
    recent = (NOW - dt.timedelta(days=1)).isoformat()
    assert not R.due(recent, fp, fp, now=NOW)
    assert R.due((NOW - dt.timedelta(days=R.RECHECK_DAYS + 1)).isoformat(), fp, fp, now=NOW)   # new uploads
    assert R.due(recent, "cpu|16|CPU X", fp, now=NOW)                                          # new hardware
    assert R.due("", fp, fp, now=NOW) and not R.due(recent, fp, "", now=NOW)


FAKE_ITEMS = [{"id": "a/Qwen3-4B-Instruct-GGUF", "file": "q4.gguf", "quant": "Q4_K_M", "why": "4.0 B"}]


@pytest.fixture
def services(qapp, keyring_backend, monkeypatch, tmp_path):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services

    script = tmp_path / "fake_recommend.py"
    script.write_text(
        "import json, os, sys\n"
        "mode = os.environ.get('FAKE_REC', 'ok')\n"
        "if mode == 'ok':\n"
        f"    print(json.dumps({{'event': 'recommend', 'ok': True, 'items': {FAKE_ITEMS!r}}}))\n"
        "else:\n"
        "    print(json.dumps({'event': 'error', 'ok': False, 'kind': 'offline', 'message': 'Could not reach huggingface.co.'}))\n"
        "    sys.exit(1)\n", encoding="utf-8")
    monkeypatch.setattr(hub_client, "helper_argv", lambda *args: (sys.executable, ["-I", str(script), *args]))
    s = Services(credentials=CredentialStore(backend=keyring_backend))
    s.hardware = HardwareInfo("CPU X", 16, 32_768, 20_000, [GpuInfo("RTX 4070", 12_282, 11_000)])
    yield s
    s.shutdown()


def test_a_check_stores_the_result_and_reports_new_picks(qapp, services, monkeypatch):
    monkeypatch.setenv("FAKE_REC", "ok")
    rec = services.recommender
    assert rec.check()
    assert wait_until(qapp, lambda: not rec.busy, 15)
    assert [i["id"] for i in rec.items] == ["a/Qwen3-4B-Instruct-GGUF"] and rec.checked
    assert services.config.get("recommend.fingerprint") == R.fingerprint(services.hardware)
    assert any(n.title == "New model recommendations for this PC" for n in services.notices.items())
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    assert not rec.maybe_check()                    # same hardware, checked just now: nothing to do


def test_a_failed_check_keeps_the_last_real_result_and_invents_nothing(qapp, services, monkeypatch):
    services.config.set("recommend.items", FAKE_ITEMS)
    services.config.set("recommend.checked", "2026-12-01T00:00:00+00:00")
    monkeypatch.setenv("FAKE_REC", "fail")
    rec = services.recommender
    assert rec.check(manual=True)
    assert wait_until(qapp, lambda: not rec.busy, 15)
    assert rec.error == "Could not reach huggingface.co." and rec.items == FAKE_ITEMS
    assert any("Could not update" in n.title for n in services.notices.items())


def test_no_automatic_check_in_offline_mode(qapp, services, monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    assert not services.recommender.maybe_check()
    monkeypatch.delenv("HF_HUB_OFFLINE")
    services.notices.set_online(False)
    assert not services.recommender.maybe_check()
