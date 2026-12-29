"""The vault: personal details for filling forms, encrypted with a password (``<data>/vault.json``).

Format: a small JSON envelope; the details themselves are one AES-256-GCM ciphertext. The key
comes from the password through scrypt (n=2**15, r=8, p=1, 16-byte random salt); every save uses a
fresh 12-byte nonce. The envelope header (format, version, KDF parameters, the "still on the first
password" flag) is the AEAD associated data, so it cannot be altered without detection.

Rules:
* Nothing here logs, prints or returns the password or the details except to the caller that
  unlocked the vault. The password itself is never stored; only the derived key is kept in memory
  while unlocked (Python cannot guarantee it is wiped from memory afterwards).
* There is no built-in password: the first use creates the vault with a password the user chooses
  (``create``). Vaults made by older versions with their published temporary password carry the
  ``default_password`` header flag; they still open with it (it is their only key), but the details
  stay unavailable until a new password is set (``set_new_password``).
* Wrong passwords are throttled (a growing wait after three wrong tries).
* The details never go to a remote (API) model. A local model may read them only when the user
  turned that on and the vault is unlocked (``vault.share_with_local``).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from typing import Optional

from .config import atomic_write_json, read_json
from .paths import data_dir

FORMAT = "arnold-vault"
VERSION = 1
MIN_PASSWORD = 8
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}
MAX_VALUE = 8000

# (key, label, multi-line)
FIELDS: list[tuple[str, str, bool]] = [
    ("full_name", "Full name", False),
    ("preferred_name", "Preferred name", False),
    ("email", "Email", False),
    ("phone", "Phone", False),
    ("birth_date", "Date of birth", False),
    ("nationality", "Nationality", False),
    ("address", "Address", True),
    ("occupation", "Occupation", False),
    ("employer", "Company or school", False),
    ("education", "Education", True),
    ("skills", "Technical skills", True),
    ("languages", "Languages", False),
    ("links", "Links (portfolio, LinkedIn, GitHub)", True),
    ("psych_profile", "Psychological profile", True),
    ("preferences", "Preferences and how I like things done", True),
    ("notes", "Other notes", True),
]
FIELD_KEYS = [k for k, _l, _m in FIELDS]


class VaultError(Exception):
    pass


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"), validate=True)


def _derive(password: str, salt: bytes, kdf: dict) -> bytes:
    n, r, p = int(kdf["n"]), int(kdf["r"]), int(kdf["p"])
    if not (2 ** 14 <= n <= 2 ** 20 and 1 <= r <= 16 and 1 <= p <= 4):
        raise VaultError("The vault file has unsupported key settings.")
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32,
                          maxmem=256 * n * r + (1 << 20))


def _aad(header: dict) -> bytes:
    return json.dumps(header, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _empty() -> dict:
    return {"fields": {k: "" for k in FIELD_KEYS}, "custom": []}


def _clean(data: dict) -> dict:
    fields = data.get("fields") if isinstance(data, dict) else None
    fields = fields if isinstance(fields, dict) else {}
    out = {k: str(fields.get(k, ""))[:MAX_VALUE] for k in FIELD_KEYS}
    custom = []
    for item in (data.get("custom") or [])[:100] if isinstance(data, dict) else []:
        if isinstance(item, dict) and str(item.get("label", "")).strip():
            custom.append({"label": str(item["label"]).strip()[:80], "value": str(item.get("value", ""))[:MAX_VALUE]})
    return {"fields": out, "custom": custom}


class Vault:
    def __init__(self, path: Optional[Path] = None, clock=time.monotonic) -> None:
        self.path = path or (data_dir() / "vault.json")
        self._clock = clock
        self._key: Optional[bytes] = None
        self._header: Optional[dict] = None
        self._data: Optional[dict] = None
        self._failures = 0
        self._blocked_until = 0.0

    # -- state ------------------------------------------------------------------------------------------
    def exists(self) -> bool:
        return self.path.exists()

    @property
    def unlocked(self) -> bool:
        return self._key is not None

    @property
    def needs_new_password(self) -> bool:
        """True for a vault from an older version still on its published temporary password
        (readable while locked; the flag is authenticated, so it cannot be cleared by editing the file)."""
        header = self._header
        if header is None:
            if not self.exists():
                return False
            envelope = read_json(self.path)
            header = envelope.get("header") if isinstance(envelope, dict) else None
        return bool(isinstance(header, dict) and header.get("default_password"))

    def wait_seconds(self) -> float:
        return max(0.0, self._blocked_until - self._clock())

    # -- unlock / lock -------------------------------------------------------------------------------------
    def create(self, password: str) -> None:
        """First use: make an empty vault protected by ``password`` (and leave it unlocked)."""
        if self.exists():
            raise VaultError("A vault already exists.")
        _check_new(password)
        self._rekey(password, _empty())

    def unlock(self, password: str) -> None:
        if not self.exists():
            raise VaultError("There is no vault yet. Choose a password to create it.")
        self._key, self._header, self._data = self._open(password)

    def _throttle(self) -> None:
        wait = self.wait_seconds()
        if wait > 0:
            raise VaultError(f"Too many wrong passwords. Try again in {int(wait) + 1} s.")

    def _open(self, password: str) -> tuple[bytes, dict, dict]:
        """Decrypt the file with ``password`` without changing the vault's state (throttled)."""
        self._throttle()
        envelope = read_json(self.path)
        try:
            header = envelope["header"]
            if header.get("format") != FORMAT or int(header.get("version", 0)) != VERSION:
                raise VaultError("The vault file is from an unknown version.")
            key = _derive(password, _unb64(header["kdf"]["salt"]), header["kdf"])
            from cryptography.exceptions import InvalidTag
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            try:
                plain = AESGCM(key).decrypt(_unb64(envelope["nonce"]), _unb64(envelope["ciphertext"]), _aad(header))
            except InvalidTag:
                self._failed()
                raise VaultError("Wrong password.") from None
            data = _clean(json.loads(plain.decode("utf-8")))
        except VaultError:
            raise
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise VaultError(f"The vault file is damaged ({type(exc).__name__}).") from None
        self._failures, self._blocked_until = 0, 0.0
        return key, header, data

    def _failed(self) -> None:
        self._failures += 1
        if self._failures >= 3:
            self._blocked_until = self._clock() + min(60.0, 2.0 ** (self._failures - 2))

    def lock(self) -> None:
        self._key = self._header = self._data = None

    def _rekey(self, password: str, data: dict) -> None:
        """Encrypt ``data`` under ``password`` with a fresh salt and write it (the vault stays unlocked)."""
        salt = secrets.token_bytes(16)
        header = {"format": FORMAT, "version": VERSION, "kdf": {"name": "scrypt", **SCRYPT, "salt": _b64(salt)},
                  "default_password": False}
        self._key, self._header, self._data = _derive(password, salt, header["kdf"]), header, _clean(data)
        self.save()

    # -- data ---------------------------------------------------------------------------------------------
    def _need(self) -> dict:
        if self._data is None:
            raise VaultError("The vault is locked.")
        if self.needs_new_password:
            raise VaultError("Choose a new password before using the vault.")
        return self._data

    def data(self) -> dict:
        d = self._need()
        return {"fields": dict(d["fields"]), "custom": [dict(c) for c in d["custom"]]}

    def set_data(self, data: dict) -> None:
        self._need()
        self._data = _clean(data)
        self.save()

    def save(self) -> None:
        if self._key is None or self._header is None or self._data is None:
            raise VaultError("The vault is locked.")
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = os.urandom(12)
        plain = json.dumps(self._data, ensure_ascii=False).encode("utf-8")
        ciphertext = AESGCM(self._key).encrypt(nonce, plain, _aad(self._header))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self.path, {"header": self._header, "nonce": _b64(nonce), "ciphertext": _b64(ciphertext)})

    def change_password(self, old: str, new: str) -> None:
        if not self.exists():
            raise VaultError("There is no vault yet. Choose a password to create it.")
        _check_new(new)
        if new == old:
            raise VaultError("Choose a password different from the current one.")
        _key, _header, stored = self._open(old)  # proves the old password; state is untouched on failure
        self._rekey(new, self._data if self._data is not None else stored)

    def set_new_password(self, new: str) -> None:
        """Replace the published temporary password of an older vault. Unlocking it just proved the
        old password, so it is not asked again (and never kept: the new one is compared by key)."""
        if self._key is None or self._header is None or self._data is None:
            raise VaultError("The vault is locked.")
        if not self.needs_new_password:
            raise VaultError("Use Change password instead.")
        _check_new(new)
        kdf = self._header["kdf"]
        if hmac.compare_digest(_derive(new, _unb64(kdf["salt"]), kdf), self._key):
            raise VaultError("Choose a password different from the temporary one.")
        self._rekey(new, self._data)

    # -- use ----------------------------------------------------------------------------------------------
    def profile_lines(self) -> list[str]:
        """Filled-in details as "Label: value" lines (unlocked only)."""
        d = self._need()
        lines = [f"{label}: {d['fields'][key].strip()}" for key, label, _m in FIELDS if d["fields"][key].strip()]
        lines += [f"{c['label']}: {c['value'].strip()}" for c in d["custom"] if c["value"].strip()]
        return lines


def _check_new(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise VaultError(f"Use at least {MIN_PASSWORD} characters.")


def vault_prompt(lines: list[str]) -> str:
    if not lines:
        return ""
    body = "\n".join(lines)
    return ("Private details the user stored in their vault so you can fill in forms for them. Use them only "
            "when the user asks for something that needs them; never repeat them otherwise, and never put "
            "them on a web page without the user's approval.\n" + body)
