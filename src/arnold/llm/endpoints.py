"""Where a reasoning request goes. One pipeline for local and API inference.

``resolve()`` turns the user's explicit choice (``reasoning.mode``) into an
:class:`Endpoint`. It never falls back: if the chosen backend cannot serve
the request, it raises :class:`EndpointUnavailable` with the reason. A local
request is therefore never answered by a remote provider.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urlsplit

from ..models.registry import display_name

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
DEFAULT_API_CONTEXT = 16384


class EndpointUnavailable(Exception):
    def __init__(self, message: str, code: str = "unavailable") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


def is_loopback_url(url: str) -> bool:
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    if host in LOOPBACK_HOSTS:
        return True
    return host.startswith("127.") and all(p.isdigit() for p in host.split(".")[1:])


def chat_endpoint(base_url: str) -> str:
    base = base_url.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def models_endpoint(base_url: str) -> str:
    base = base_url.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        base = base[: -len("/chat/completions")]
    if base.endswith("/v1"):
        return base + "/models"
    return base + "/v1/models"


def validate_api_base_url(url: str, has_key: bool) -> Optional[str]:
    """Return an error message, or None when the URL is acceptable."""
    try:
        parts = urlsplit((url or "").strip())
    except ValueError:
        return "The base URL is not a valid URL."
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "The base URL must start with https:// (or http:// for a server on this computer)."
    if parts.scheme == "http" and has_key and not is_loopback_url(url):
        return ("Refusing to send an API key over unencrypted http:// to another machine. "
                "Use an https:// URL.")
    return None


@dataclass
class Endpoint:
    kind: str                 # "local" | "api"
    url: str                  # full /chat/completions URL
    model: str
    label: str
    context_tokens: int
    is_remote: bool
    headers: dict[str, str] = field(default_factory=dict, repr=False)
    profile_id: str = ""


def resolve(config, credentials, runtime) -> Endpoint:
    mode = config.get("reasoning.mode", "disabled")
    if mode == "local":
        if runtime is None or not runtime.is_ready():
            state = runtime.state if runtime is not None else "not available"
            raise EndpointUnavailable(
                f"The local model is {state}. Load a model in Models → Downloaded. "
                "Arnold never sends a local conversation to a remote API instead.", "local_not_ready")
        name = display_name(runtime.model)
        return Endpoint("local", chat_endpoint(runtime.base_url), runtime.alias, f"Local · {name}",
                        runtime.n_ctx or int(config.get("reasoning.local.ctx_size", 8192)), False,
                        {"Authorization": f"Bearer {runtime.api_key}"})
    if mode == "api":
        profile = config.active_api_profile()
        if not profile:
            raise EndpointUnavailable("API mode is selected but no API profile is active. "
                                      "Add one in Settings → Reasoning.", "no_profile")
        base_url, model = profile.get("base_url", ""), profile.get("model", "")
        if not base_url or not model:
            raise EndpointUnavailable(f"The API profile '{profile.get('name')}' needs a base URL and a model.",
                                      "incomplete_profile")
        key = credentials.get(profile["id"], base_url) if credentials is not None else ""
        problem = validate_api_base_url(base_url, bool(key))
        if problem:
            raise EndpointUnavailable(problem, "insecure_url")
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        return Endpoint("api", chat_endpoint(base_url), model, f"API · {profile.get('name')} ({model})",
                        int(profile.get("context_tokens") or DEFAULT_API_CONTEXT), not is_loopback_url(base_url),
                        headers, profile["id"])
    raise EndpointUnavailable("Reasoning is disabled. Choose a local model or an API profile in the "
                              "selector above the chat.", "disabled")
