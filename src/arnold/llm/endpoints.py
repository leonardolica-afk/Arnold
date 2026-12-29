"""Where a reasoning request goes. One pipeline for local and API inference.

``resolve()`` turns the user's explicit choice (``reasoning.mode``) into an
:class:`Endpoint`. It never falls back: if the chosen backend cannot serve
the request, it raises :class:`EndpointUnavailable` with the reason. A local
request is therefore never answered by a remote provider.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urlsplit

from ..models.registry import display_name

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
DEFAULT_API_CONTEXT = 16384
GOOGLE_CONTEXT = 65536     # Gemini takes far more; every message is billed with all that goes with it, so not all of it by itself
# A base URL that already names its version is used as it stands: ".../v1", ".../v4", and Google's OpenAI-compatible
# ".../v1beta/openai" (up to 0.59 it got a second "/v1" and answered 404). Anything else gets "/v1".
_VERSIONED = re.compile(r"/v\d+[a-z0-9]*(?:/openai)?$", re.I)
_GOOGLE = "generativelanguage.googleapis.com"
# Providers whose base URL Settings can fill in (each one's own documentation; the key and the model are the user's).
PROVIDERS = (("Google (Gemini)", f"https://{_GOOGLE}/v1beta/openai"),
             ("OpenAI", "https://api.openai.com/v1"),
             ("OpenRouter", "https://openrouter.ai/api/v1"))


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


def _versioned_base(base_url: str) -> str:
    """The address both endpoints hang from, whatever part of it the user typed."""
    base = base_url.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base[: -len("/chat/completions")]
    try:
        parts = urlsplit(base)
        google = (parts.hostname or "").lower() == _GOOGLE and parts.path in ("", "/v1", "/v1beta")
    except ValueError:
        google = False
    if google:                                       # the host alone, or Gemini's own API: the compatible one is meant
        return f"{parts.scheme}://{parts.netloc}/v1beta/openai"
    return base if _VERSIONED.search(base) else base + "/v1"


def chat_endpoint(base_url: str) -> str:
    return _versioned_base(base_url) + "/chat/completions"


def models_endpoint(base_url: str) -> str:
    return _versioned_base(base_url) + "/models"


# Models a provider lists beside those that chat (Google's list alone has embeddings, pictures, video and speech).
_NO_CHAT = re.compile(r"embed|aqa|imagen|image|veo|lyria|tts|audio|live|whisper|dall-e|sora|moderation|transcribe|realtime|rerank|robotics", re.I)


def chat_models(listing: object) -> list[str]:
    """The ids in a provider's answer to GET /models that can chat, without Google's "models/" in front."""
    data = listing.get("data") if isinstance(listing, dict) else None
    ids = [str(m.get("id") or "").removeprefix("models/") for m in data if isinstance(m, dict)] if isinstance(data, list) else []
    return sorted({i for i in ids if i and not _NO_CHAT.search(i)})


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


def of_profile(profile: dict, credentials) -> Endpoint:
    """The endpoint of one API profile (raises EndpointUnavailable with the reason)."""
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
        return of_profile(profile, credentials)
    raise EndpointUnavailable("Reasoning is disabled. Choose a local model or an API profile in the "
                              "selector above the chat.", "disabled")
