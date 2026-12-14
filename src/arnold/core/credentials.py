"""API credentials: session memory plus opt-in OS credential storage.

* Keys are always held in memory for the running session only.
* With the user's explicit opt-in ("Remember key") a key is written to the
  operating system's credential store through ``keyring`` (Windows Credential
  Locker / Credential Manager on Windows). There is deliberately **no**
  plaintext fallback: when no secure backend exists the key stays
  session-only and the UI says so.
* Each API profile has its own entry, so a key can never be sent to a
  different provider/destination than the one it was saved for: the entry is
  bound to the profile id *and* the profile's base URL host.
* Nothing here logs, prints or returns key material except to the request
  builder that needs it.
"""
from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import urlsplit

log = logging.getLogger(__name__)

SERVICE = "Arnold"
LEGACY_USERNAME = "api_key"


def _entry_name(profile_id: str, base_url: str) -> str:
    host = (urlsplit(base_url).hostname or "").lower() if base_url else ""
    return f"api-profile:{profile_id}@{host}"


class CredentialStore:
    def __init__(self, backend=None) -> None:
        self._session: dict[str, str] = {}
        self._backend = backend
        self._backend_error: Optional[str] = None
        if self._backend is None:
            try:
                import keyring  # noqa: F401
                from keyring.backends import fail

                kr = keyring.get_keyring()
                if isinstance(kr, fail.Keyring):
                    self._backend_error = "No secure credential store is available on this system."
                else:
                    self._backend = kr
            except Exception as exc:  # pragma: no cover - depends on the machine
                self._backend_error = f"keyring unavailable: {exc}"

    # -- capability -------------------------------------------------------
    @property
    def secure_storage_available(self) -> bool:
        return self._backend is not None

    @property
    def backend_description(self) -> str:
        if self._backend is None:
            return self._backend_error or "unavailable"
        return f"{type(self._backend).__module__}.{type(self._backend).__name__}"

    # -- session + persistent --------------------------------------------
    def get(self, profile_id: str, base_url: str) -> str:
        name = _entry_name(profile_id, base_url)
        if name in self._session:
            return self._session[name]
        if self._backend is None:
            return ""
        try:
            value = self._backend.get_password(SERVICE, name) or ""
        except Exception as exc:
            log.warning("Credential store read failed for profile %s: %s", profile_id, type(exc).__name__)
            return ""
        if value:
            self._session[name] = value
        return value

    def set_session(self, profile_id: str, base_url: str, key: str) -> None:
        name = _entry_name(profile_id, base_url)
        if key:
            self._session[name] = key
        else:
            self._session.pop(name, None)

    def remember(self, profile_id: str, base_url: str, key: str) -> None:
        """Persist ``key`` in the OS credential store. Raises if impossible."""
        if self._backend is None:
            raise RuntimeError(self._backend_error or "No secure credential store is available.")
        if not key:
            raise ValueError("Nothing to remember: the key is empty.")
        name = _entry_name(profile_id, base_url)
        self._backend.set_password(SERVICE, name, key)
        self._session[name] = key

    def forget(self, profile_id: str, base_url: str) -> None:
        """Remove the persisted key (the session copy is cleared too)."""
        name = _entry_name(profile_id, base_url)
        self._session.pop(name, None)
        if self._backend is None:
            return
        try:
            self._backend.delete_password(SERVICE, name)
        except Exception:
            pass  # nothing stored

    def is_remembered(self, profile_id: str, base_url: str) -> bool:
        if self._backend is None:
            return False
        try:
            return bool(self._backend.get_password(SERVICE, _entry_name(profile_id, base_url)))
        except Exception:
            return False

    def rebind(self, profile_id: str, old_base_url: str, new_base_url: str) -> None:
        """A profile's destination changed: never carry the key to a new host."""
        if _entry_name(profile_id, old_base_url) != _entry_name(profile_id, new_base_url):
            self.forget(profile_id, old_base_url)

    def migrate_legacy_key(self, profile_id: str, base_url: str) -> bool:
        """Move the pre-recovery single key ('Arnold', 'api_key') to a profile."""
        if self._backend is None:
            return False
        legacy = self._backend.get_password(SERVICE, LEGACY_USERNAME)
        if not legacy:
            return False
        self.remember(profile_id, base_url, legacy)
        try:
            self._backend.delete_password(SERVICE, LEGACY_USERNAME)
        except Exception:
            pass
        return True
