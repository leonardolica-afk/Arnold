"""Logging with secret redaction.

Every log record passes through :class:`RedactingFilter`, which masks
anything that looks like a credential (bearer tokens, ``sk-``/``hf_`` keys,
``api_key=...`` pairs) plus every secret value registered at runtime with
:func:`register_secret` (API keys loaded from the credential store, the
per-launch llama-server key). The same :func:`redact` is used for diagnostics
exports, so a key can reach neither the log file nor a bug report.
"""
from __future__ import annotations

import logging
import logging.handlers
import re
import threading

from .paths import logs_dir

_PATTERNS = [
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{6,}"), r"\1<redacted>"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"), "<redacted-key>"),
    (re.compile(r"\bhf_[A-Za-z0-9]{10,}"), "<redacted-token>"),
    (re.compile(r"(?i)((?:api[_-]?key|token|password|secret)[\"']?\s*[:=]\s*[\"']?)[^\s\"',}]{4,}"),
     r"\1<redacted>"),
]

_secrets: set[str] = set()
_lock = threading.Lock()


def register_secret(value: str) -> None:
    if value and len(value) >= 6:
        with _lock:
            _secrets.add(value)


def unregister_secret(value: str) -> None:
    with _lock:
        _secrets.discard(value)


def redact(text: str) -> str:
    if not text:
        return text
    with _lock:
        secrets = sorted(_secrets, key=len, reverse=True)
    for secret in secrets:
        text = text.replace(secret, "<redacted>")
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        cleaned = redact(message)
        if cleaned != message or record.args:
            record.msg = cleaned
            record.args = ()
        return True


_configured = False


def configure(level: int = logging.INFO) -> None:
    global _configured
    if _configured:
        return
    _configured = True
    root = logging.getLogger()
    root.setLevel(level)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    redactor = RedactingFilter()
    try:
        handler = logging.handlers.RotatingFileHandler(
            logs_dir() / "arnold.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(fmt)
        handler.addFilter(redactor)
        root.addHandler(handler)
    except OSError:
        pass
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    console.addFilter(redactor)
    console.setLevel(logging.WARNING)
    root.addHandler(console)
