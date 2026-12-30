"""Endpoint resolution (ported from test_routing.py / test_use_in_chat_r6.py routing cases)
and context-window budgeting."""
from __future__ import annotations

import pytest

from arnold.core.config import ConfigStore
from arnold.core.credentials import CredentialStore
from arnold.llm.context import ContextTooSmall, estimate_tokens, fit_messages
from arnold.llm.endpoints import (EndpointUnavailable, chat_endpoint, is_loopback_url, models_endpoint, resolve,
                                  validate_api_base_url)
from helpers import FakeRuntime

API_KEY = "sk-remote-abcdefghijklmnop"


@pytest.mark.parametrize("base, expected", [
    ("https://api.example.com", "https://api.example.com/v1/chat/completions"),
    ("https://api.example.com/v1", "https://api.example.com/v1/chat/completions"),
    ("https://api.example.com/v1/", "https://api.example.com/v1/chat/completions"),
    ("https://api.example.com/v1/chat/completions", "https://api.example.com/v1/chat/completions"),
    ("https://api.example.com/api/paas/v4", "https://api.example.com/api/paas/v4/chat/completions"),
    ("https://api.example.com/openai", "https://api.example.com/openai/v1/chat/completions"),
    # Google's OpenAI-compatible address, as its documentation gives it (404 up to 0.59: "/v1" was added again)
    ("https://generativelanguage.googleapis.com/v1beta/openai/",
     "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"),
    ("https://generativelanguage.googleapis.com", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"),
    ("https://generativelanguage.googleapis.com/v1beta/", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"),
])
def test_chat_endpoint_shapes(base, expected):
    assert chat_endpoint(base) == expected


@pytest.mark.parametrize("base, expected", [
    ("https://api.example.com", "https://api.example.com/v1/models"),
    ("https://api.example.com/v1", "https://api.example.com/v1/models"),
    ("https://api.example.com/v1/chat/completions", "https://api.example.com/v1/models"),
    ("https://generativelanguage.googleapis.com/v1beta/openai/", "https://generativelanguage.googleapis.com/v1beta/openai/models"),
])
def test_models_endpoint_shapes(base, expected):
    assert models_endpoint(base) == expected


def test_is_loopback_url():
    assert is_loopback_url("http://127.0.0.1:8080/v1") and is_loopback_url("http://localhost/v1")
    assert is_loopback_url("http://127.5.0.1/") and is_loopback_url("http://[::1]:1/")
    assert not is_loopback_url("https://api.example.com") and not is_loopback_url("http://127.0.0.1.evil.com/")


def test_validate_api_base_url():
    assert validate_api_base_url("https://api.example.com/v1", True) is None
    assert validate_api_base_url("http://localhost:20128/v1", True) is None
    assert "unencrypted" in validate_api_base_url("http://api.example.com/v1", True)
    assert validate_api_base_url("http://api.example.com/v1", False) is None
    assert validate_api_base_url("ftp://x", False) and validate_api_base_url("not a url", False)


def make(mode: str, keyring_backend, profile_url: str = "https://api.example.com/v1", key: str = API_KEY):
    cfg = ConfigStore()
    creds = CredentialStore(backend=keyring_backend)
    profile = cfg.upsert_api_profile({"name": "Remote", "base_url": profile_url, "model": "big-model"})
    cfg.set("reasoning.active_api_profile", profile["id"])
    if key:
        creds.remember(profile["id"], profile_url, key)
    cfg.set("reasoning.mode", mode)
    return cfg, creds, profile


def test_disabled_backend_resolves_to_nothing(keyring_backend):
    cfg, creds, _ = make("disabled", keyring_backend)
    with pytest.raises(EndpointUnavailable) as exc:
        resolve(cfg, creds, FakeRuntime("http://127.0.0.1:1"))
    assert exc.value.code == "disabled"


@pytest.mark.parametrize("runtime", [None, FakeRuntime("http://127.0.0.1:1", ready=False)])
def test_local_never_falls_back_to_the_api(keyring_backend, runtime):
    cfg, creds, _ = make("local", keyring_backend)     # a working API profile exists and has a key
    with pytest.raises(EndpointUnavailable) as exc:
        resolve(cfg, creds, runtime)
    assert exc.value.code == "local_not_ready"
    assert "never sends a local conversation to a remote API" in exc.value.message


def test_local_endpoint_uses_the_runtime_and_never_the_api_key(keyring_backend):
    cfg, creds, _ = make("local", keyring_backend)
    endpoint = resolve(cfg, creds, FakeRuntime("http://127.0.0.1:5555"))
    assert endpoint.kind == "local" and endpoint.is_remote is False
    assert endpoint.url == "http://127.0.0.1:5555/v1/chat/completions"
    assert endpoint.model == "arnold-local" and endpoint.context_tokens == 8192
    assert endpoint.headers == {"Authorization": "Bearer local-runtime-key-123456"}
    assert API_KEY not in repr(endpoint) and API_KEY not in str(endpoint.headers)
    assert "Fake-7B-Q4_K_M" in endpoint.label


def test_api_endpoint_uses_the_profile_and_its_key(keyring_backend):
    cfg, creds, profile = make("api", keyring_backend)
    endpoint = resolve(cfg, creds, FakeRuntime("http://127.0.0.1:5555"))
    assert endpoint.kind == "api" and endpoint.is_remote is True
    assert endpoint.url == "https://api.example.com/v1/chat/completions" and endpoint.model == "big-model"
    assert endpoint.headers == {"Authorization": f"Bearer {API_KEY}"}
    assert endpoint.profile_id == profile["id"]
    assert API_KEY not in repr(endpoint)           # headers are excluded from the repr


def test_api_on_this_computer_is_not_remote(keyring_backend):
    cfg, creds, _ = make("api", keyring_backend, profile_url="http://localhost:20128/v1", key="")
    endpoint = resolve(cfg, creds, None)
    assert endpoint.is_remote is False and endpoint.headers == {}


def test_the_filled_in_providers_lead_to_their_endpoints():
    from arnold.llm.endpoints import PROVIDERS

    assert [name for name, _ in PROVIDERS][0].startswith("Google")
    for name, base in PROVIDERS:
        assert validate_api_base_url(base, True) is None, name
        assert chat_endpoint(base) == base + "/chat/completions" and models_endpoint(base) == base + "/models", name


def test_a_named_profile_is_reached_whatever_answers_the_chat(keyring_backend):
    """The API profile chosen for demanding visuals, while a local model answers: its own key, its own address."""
    from arnold.llm.endpoints import of_profile

    cfg, creds, profile = make("local", keyring_backend, profile_url="https://generativelanguage.googleapis.com/v1beta/openai")
    endpoint = of_profile(cfg.api_profile(profile["id"]), creds)
    assert endpoint.kind == "api" and endpoint.is_remote and endpoint.headers == {"Authorization": f"Bearer {API_KEY}"}
    with pytest.raises(EndpointUnavailable):
        of_profile({"id": "x", "name": "Half", "base_url": "https://api.example.com/v1", "model": ""}, creds)
    with pytest.raises(EndpointUnavailable):
        of_profile({"id": profile["id"], "name": "Plain", "base_url": "http://api.example.com/v1", "model": "m"},
                   type("C", (), {"get": staticmethod(lambda *_: "key")}))


def test_api_mode_requires_configuration(keyring_backend):
    cfg = ConfigStore()
    cfg.set("reasoning.mode", "api")
    with pytest.raises(EndpointUnavailable) as exc:
        resolve(cfg, CredentialStore(backend=keyring_backend), None)
    assert exc.value.code == "no_profile"
    profile = cfg.upsert_api_profile({"name": "Half", "base_url": "https://api.example.com/v1", "model": ""})
    cfg.set("reasoning.active_api_profile", profile["id"])
    with pytest.raises(EndpointUnavailable) as exc:
        resolve(cfg, CredentialStore(backend=keyring_backend), None)
    assert exc.value.code == "incomplete_profile"


def test_a_key_is_never_sent_over_plain_http_to_another_machine(keyring_backend):
    cfg, creds, _ = make("api", keyring_backend, profile_url="http://api.example.com/v1")
    with pytest.raises(EndpointUnavailable) as exc:
        resolve(cfg, creds, None)
    assert exc.value.code == "insecure_url"


# -- context -----------------------------------------------------------------------------
def pairs(n: int, size: int = 400) -> list[dict]:
    history = []
    for i in range(n):
        history += [{"role": "user", "content": f"q{i} " + "x" * size},
                    {"role": "assistant", "content": f"a{i} " + "y" * size}]
    return history


def test_everything_fits_in_a_large_window():
    messages, dropped = fit_messages("system", pairs(3), "new", 8192, 512)
    assert dropped == 0 and messages[0]["role"] == "system" and messages[-1] == {"role": "user", "content": "new"}
    assert len(messages) == 1 + 6 + 1


def test_oldest_exchanges_are_dropped_first():
    messages, dropped = fit_messages("system", pairs(10, size=1000), "new", 2048, 256)
    assert dropped > 0 and dropped % 2 == 0
    kept_users = [m["content"].split()[0] for m in messages if m["role"] == "user"][:-1]
    assert kept_users and kept_users[-1] == "q9"          # the newest exchange survives
    assert all(m["role"] in ("system", "user", "assistant") for m in messages)


def test_a_message_larger_than_the_window_is_refused():
    with pytest.raises(ContextTooSmall):
        fit_messages("system", [], "z" * 20000, 1024, 256)


def test_estimate_is_pessimistic():
    assert estimate_tokens("a" * 320) >= 100
