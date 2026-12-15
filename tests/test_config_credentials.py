"""One config store, secrets only in the OS credential store, redaction everywhere
(replaces test_credentials.py, which tested the old window's QSettings handling)."""
from __future__ import annotations

import json
import logging
import os

import pytest

from arnold.core.childproc import sanitized_environment
from arnold.core.config import DEFAULTS, ConfigStore, migrate_legacy_qsettings
from arnold.core.credentials import SERVICE, CredentialStore
from arnold.core.logsetup import RedactingFilter, redact, register_secret, unregister_secret
from arnold.core.paths import data_dir, data_dir_is_default
from helpers import FakeKeyring

KEY = "sk-test-0123456789abcdefXYZ"


# -- config -------------------------------------------------------------------------
def test_defaults_without_a_file(isolated_data_dir):
    cfg = ConfigStore()
    assert cfg.path == isolated_data_dir / "config.json"
    assert cfg.get("reasoning.mode") == "disabled"
    assert cfg.get("browser.allow_loopback") is False
    assert cfg.get("browser.allow_remote_page_content") is False
    assert cfg.get("decision.min_probability") == DEFAULTS["decision"]["min_probability"]


def test_invalid_values_are_replaced_and_unknown_keys_dropped(isolated_data_dir):
    isolated_data_dir.mkdir(parents=True)
    (isolated_data_dir / "config.json").write_text(json.dumps({
        "reasoning": {"mode": "cloud-magic", "temperature": 9, "max_tokens": "many",
                      "local": {"ctx_size": 10, "gpu_layers": -7}},
        "browser": {"mode": "anything", "router": "??", "allowed_domains": [" Docs.Python.org ", ""]},
        "unknown_section": {"x": 1},
    }), encoding="utf-8")
    cfg = ConfigStore()
    assert cfg.get("reasoning.mode") == "disabled"
    assert cfg.get("reasoning.temperature") == 2.0
    assert cfg.get("reasoning.max_tokens") == 1024
    assert cfg.get("reasoning.local.ctx_size") == 512
    assert cfg.get("reasoning.local.gpu_layers") == -1
    assert cfg.get("browser.mode") == "read_only" and cfg.get("browser.router") == "hybrid"
    assert cfg.get("browser.allowed_domains") == ["docs.python.org"]
    assert cfg.get("unknown_section") is None


def test_set_persists_and_notifies_only_on_change(isolated_data_dir):
    cfg = ConfigStore()
    seen = []
    cfg.subscribe(seen.append)
    cfg.set("browser.headless", True)
    cfg.set("browser.headless", True)
    assert seen == ["browser.headless"]
    assert ConfigStore().get("browser.headless") is True
    assert not list(isolated_data_dir.glob("*.tmp"))


def test_corrupt_file_is_kept_aside_not_overwritten(isolated_data_dir):
    isolated_data_dir.mkdir(parents=True)
    (isolated_data_dir / "config.json").write_text("{ not json", encoding="utf-8")
    cfg = ConfigStore()
    assert cfg.get("reasoning.mode") == "disabled"
    assert (isolated_data_dir / "config.json.corrupt").read_text(encoding="utf-8") == "{ not json"


def test_api_profiles_never_hold_a_key(isolated_data_dir, keyring_backend):
    cfg = ConfigStore()
    creds = CredentialStore(backend=keyring_backend)
    profile = cfg.upsert_api_profile({"name": "P", "base_url": "https://api.example.com/v1", "model": "m",
                                      "api_key": KEY, "remember_key": True})
    creds.remember(profile["id"], profile["base_url"], KEY)
    cfg.set("reasoning.active_api_profile", profile["id"])
    text = (isolated_data_dir / "config.json").read_text(encoding="utf-8")
    assert KEY not in text and "api_key" not in text
    assert set(profile) == {"id", "name", "base_url", "model", "remember_key", "context_tokens"}
    cfg.remove_api_profile(profile["id"])
    assert cfg.get("reasoning.active_api_profile") == ""


def test_data_dir_override(isolated_data_dir):
    assert data_dir() == isolated_data_dir
    assert data_dir_is_default() is False


def test_services_skip_the_legacy_import_for_a_non_default_store(qapp, monkeypatch, keyring_backend):
    import arnold.services as services_mod

    called = []
    monkeypatch.setattr(services_mod, "migrate_legacy_qsettings", lambda *a: called.append(a) or [])
    s = services_mod.Services(credentials=CredentialStore(backend=keyring_backend))
    s.start(scan_cache=False)
    assert called == []
    s.shutdown()


class _LegacySettings:
    """Stand-in for QSettings('Arnold', 'Arnold'); the real registry is never read or written."""

    values = {"base_url": "https://api.example.com/v1", "model_id": "some-model", "stream": "false"}

    def __init__(self, organization: str, application: str) -> None:
        assert (organization, application) == ("Arnold", "Arnold")

    def value(self, key, default=None, type=None):  # noqa: A002 - Qt's signature
        return self.values.get(key, default)


def test_legacy_qsettings_import_moves_the_key(monkeypatch, keyring_backend):
    import PySide6.QtCore

    monkeypatch.setattr(PySide6.QtCore, "QSettings", _LegacySettings)
    keyring_backend.set_password(SERVICE, "api_key", KEY)
    cfg = ConfigStore()
    creds = CredentialStore(backend=keyring_backend)
    notes = migrate_legacy_qsettings(cfg, creds)
    profile = cfg.active_api_profile()
    assert profile and profile["base_url"] == "https://api.example.com/v1" and profile["model"] == "some-model"
    assert creds.get(profile["id"], profile["base_url"]) == KEY
    assert keyring_backend.get_password(SERVICE, "api_key") is None      # moved, not copied
    assert cfg.get("reasoning.stream") is False
    assert any("Moved" in n for n in notes)
    assert migrate_legacy_qsettings(cfg, creds) == []                     # one-time


# -- credentials ---------------------------------------------------------------------
def test_remember_get_forget(keyring_backend):
    creds = CredentialStore(backend=keyring_backend)
    creds.remember("p1", "https://api.example.com/v1", KEY)
    assert creds.is_remembered("p1", "https://api.example.com/v1")
    assert CredentialStore(backend=keyring_backend).get("p1", "https://api.example.com/v1") == KEY  # after restart
    creds.forget("p1", "https://api.example.com/v1")
    assert creds.get("p1", "https://api.example.com/v1") == ""
    assert keyring_backend.data == {}


def test_a_key_is_bound_to_its_host(keyring_backend):
    creds = CredentialStore(backend=keyring_backend)
    creds.remember("p1", "https://api.example.com/v1", KEY)
    assert creds.get("p1", "https://other.example.net/v1") == ""
    creds.rebind("p1", "https://api.example.com/v1", "https://other.example.net/v1")
    assert not creds.is_remembered("p1", "https://api.example.com/v1")


def test_session_only_key_is_not_persisted(keyring_backend):
    creds = CredentialStore(backend=keyring_backend)
    creds.set_session("p1", "https://api.example.com", KEY)
    assert creds.get("p1", "https://api.example.com") == KEY
    assert keyring_backend.data == {}
    assert CredentialStore(backend=keyring_backend).get("p1", "https://api.example.com") == ""


def test_no_secure_store_means_session_only(monkeypatch):
    import keyring
    from keyring.backends import fail

    monkeypatch.setattr(keyring, "get_keyring", lambda: fail.Keyring())
    creds = CredentialStore()
    assert creds.secure_storage_available is False
    with pytest.raises(RuntimeError):
        creds.remember("p", "https://x.example", KEY)
    creds.set_session("p", "https://x.example", KEY)
    assert creds.get("p", "https://x.example") == KEY


# -- redaction -----------------------------------------------------------------------
@pytest.mark.parametrize("text", [f"Authorization: Bearer {KEY}", f"key {KEY} here", "token=hf_abcdefghijklmnop",
                                  'api_key: "supersecretvalue"', "password=hunter2hunter2"])
def test_redact_patterns(text):
    cleaned = redact(text)
    assert "<redacted" in cleaned
    for secret in (KEY, "hf_abcdefghijklmnop", "supersecretvalue", "hunter2hunter2"):
        assert secret not in cleaned


def test_registered_secrets_are_redacted_and_logs_are_clean(caplog):
    secret = "plainlookingvalue42"
    register_secret(secret)
    try:
        assert secret not in redact(f"the value is {secret}")
        logger = logging.getLogger("arnold.test.redact")
        logger.addFilter(RedactingFilter())
        with caplog.at_level(logging.INFO, logger="arnold.test.redact"):
            logger.info("sending %s with %s", secret, KEY)
        assert secret not in caplog.text and KEY not in caplog.text
    finally:
        unregister_secret(secret)


def test_child_environment_is_sanitised(monkeypatch):
    for name, value in {"OPENAI_API_KEY": KEY, "HF_TOKEN": "hf_xxxxxxxxxxxx", "LLAMA_ARG_TOOLS": "1",
                        "LLAMA_API_KEY": "abc", "PYTHONPATH": "C:/evil", "MY_SECRET": "s", "KEEP_ME": "ok"}.items():
        monkeypatch.setenv(name, value)
    env = sanitized_environment({"EXTRA": "1"})
    for name in ("OPENAI_API_KEY", "HF_TOKEN", "LLAMA_ARG_TOOLS", "LLAMA_API_KEY", "PYTHONPATH", "MY_SECRET"):
        assert not env.contains(name), name
    assert env.value("KEEP_ME") == "ok" and env.value("EXTRA") == "1"
    assert env.contains("PATH") or env.contains("Path")
    assert os.environ["OPENAI_API_KEY"] == KEY   # the parent's own environment is untouched
