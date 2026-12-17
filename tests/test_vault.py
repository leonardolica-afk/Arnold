"""The vault: encrypted personal details behind a password."""
from __future__ import annotations

import json

import pytest

from arnold.core import vault as V


class Clock:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


def details(name="Ana Souza", skill="Python, Qt"):
    return {"fields": {"full_name": name, "skills": skill}, "custom": [{"label": "Badge", "value": "42"}]}


def test_a_new_vault_opens_only_with_the_temporary_password(tmp_path):
    v = V.Vault(tmp_path / "vault.json")
    assert not v.exists() and v.uses_default_password
    with pytest.raises(V.VaultError):
        v.unlock("guess")
    assert not v.exists()
    v.unlock(V.DEFAULT_PASSWORD)
    assert v.unlocked and v.exists() and v.uses_default_password


def test_details_are_encrypted_on_disk_and_come_back_after_a_restart(tmp_path):
    path = tmp_path / "vault.json"
    v = V.Vault(path)
    v.unlock(V.DEFAULT_PASSWORD)
    v.set_data(details())
    raw = path.read_text(encoding="utf-8")
    assert "Ana" not in raw and "Python" not in raw and "Badge" not in raw and V.DEFAULT_PASSWORD not in raw
    v.lock()
    with pytest.raises(V.VaultError):
        v.data()
    again = V.Vault(path)
    again.unlock(V.DEFAULT_PASSWORD)
    assert again.data()["fields"]["full_name"] == "Ana Souza"
    assert again.data()["custom"] == [{"label": "Badge", "value": "42"}]
    assert "Full name: Ana Souza" in again.profile_lines() and "Badge: 42" in again.profile_lines()


def test_changing_the_password_reencrypts_and_the_old_one_stops_working(tmp_path):
    path = tmp_path / "vault.json"
    v = V.Vault(path)
    v.unlock(V.DEFAULT_PASSWORD)
    v.set_data(details())
    before = json.loads(path.read_text(encoding="utf-8"))
    with pytest.raises(V.VaultError):
        v.change_password(V.DEFAULT_PASSWORD, "short")
    with pytest.raises(V.VaultError):
        v.change_password(V.DEFAULT_PASSWORD, V.DEFAULT_PASSWORD)
    with pytest.raises(V.VaultError):
        v.change_password("not the password", "a much better one")
    assert v.unlocked                                     # a failed change leaves the vault as it was
    v.change_password(V.DEFAULT_PASSWORD, "a much better one")
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["header"]["kdf"]["salt"] != before["header"]["kdf"]["salt"]
    assert not V.Vault(path).uses_default_password
    fresh = V.Vault(path)
    with pytest.raises(V.VaultError, match="Wrong password"):
        fresh.unlock(V.DEFAULT_PASSWORD)
    fresh.unlock("a much better one")
    assert fresh.data()["fields"]["skills"] == "Python, Qt"


def test_a_tampered_file_or_header_is_refused(tmp_path):
    path = tmp_path / "vault.json"
    v = V.Vault(path)
    v.unlock(V.DEFAULT_PASSWORD)
    v.set_data(details())
    envelope = json.loads(path.read_text(encoding="utf-8"))
    envelope["header"]["default_password"] = False          # authenticated: flipping it breaks the tag
    path.write_text(json.dumps(envelope), encoding="utf-8")
    with pytest.raises(V.VaultError):
        V.Vault(path).unlock(V.DEFAULT_PASSWORD)
    path.write_text("{\"header\": 3}", encoding="utf-8")
    with pytest.raises(V.VaultError, match="damaged"):
        V.Vault(path).unlock(V.DEFAULT_PASSWORD)


def test_wrong_passwords_are_throttled(tmp_path):
    clock = Clock()
    v = V.Vault(tmp_path / "vault.json", clock=clock)
    v.unlock(V.DEFAULT_PASSWORD)
    v.lock()
    for _ in range(3):
        with pytest.raises(V.VaultError, match="Wrong password"):
            v.unlock("nope")
    with pytest.raises(V.VaultError, match="Try again"):
        v.unlock(V.DEFAULT_PASSWORD)                         # even the right one waits
    clock.t += 5
    v.unlock(V.DEFAULT_PASSWORD)
    assert v.unlocked


def test_the_prompt_section_is_empty_without_details():
    assert V.vault_prompt([]) == ""
    assert "Full name: Ana" in V.vault_prompt(["Full name: Ana"])
