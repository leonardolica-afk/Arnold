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


PASSWORD = "first-chosen-pw"
OLD_TEMPORARY = "older-temp-pw"     # stands in for the published password of earlier versions


def legacy_vault(path, password=OLD_TEMPORARY):
    """A vault as earlier versions made it: on their temporary password, flagged in the header."""
    v = V.Vault(path)
    v.create(password)
    v._header["default_password"] = True      # the flag is part of the authenticated header: re-save
    v.save()
    v.lock()
    return V.Vault(path)


def details(name="Ana Souza", skill="Python, Qt"):
    return {"fields": {"full_name": name, "skills": skill}, "custom": [{"label": "Badge", "value": "42"}]}


def test_there_is_no_built_in_password(tmp_path):
    assert not hasattr(V, "DEFAULT_PASSWORD")
    v = V.Vault(tmp_path / "vault.json")
    assert not v.exists() and not v.needs_new_password
    for guess in ("guess", OLD_TEMPORARY, ""):
        with pytest.raises(V.VaultError, match="no vault yet"):
            v.unlock(guess)
    assert not v.exists() and not v.unlocked and v.wait_seconds() == 0   # not counted as wrong tries


def test_first_use_creates_the_vault_with_the_chosen_password(tmp_path):
    path = tmp_path / "vault.json"
    v = V.Vault(path)
    with pytest.raises(V.VaultError, match="at least"):
        v.create("short")
    assert not v.exists()
    v.create(PASSWORD)
    assert v.unlocked and v.exists() and not v.needs_new_password
    assert v.data() == {"fields": {k: "" for k in V.FIELD_KEYS}, "custom": []}
    assert PASSWORD not in path.read_text(encoding="utf-8")
    with pytest.raises(V.VaultError, match="already exists"):
        V.Vault(path).create("another password")      # never overwrites an existing vault
    fresh = V.Vault(path)
    with pytest.raises(V.VaultError, match="Wrong password"):
        fresh.unlock("another password")
    fresh.unlock(PASSWORD)
    assert fresh.unlocked


def test_an_older_vault_on_the_temporary_password_must_get_a_new_one_first(tmp_path):
    path = tmp_path / "vault.json"
    v = legacy_vault(path)
    assert v.needs_new_password                          # readable while locked
    v.unlock(OLD_TEMPORARY)
    assert v.unlocked and v.needs_new_password
    for use in (v.data, v.profile_lines, lambda: v.set_data(details())):
        with pytest.raises(V.VaultError, match="new password"):
            use()
    with pytest.raises(V.VaultError, match="at least"):
        v.set_new_password("short")
    with pytest.raises(V.VaultError, match="different"):
        v.set_new_password(OLD_TEMPORARY)
    assert v.needs_new_password
    v.set_new_password("my own password")
    assert not v.needs_new_password and v.data()["fields"]["full_name"] == ""
    with pytest.raises(V.VaultError, match="Change password"):
        v.set_new_password("yet another one")            # only for the temporary password
    assert not V.Vault(path).needs_new_password
    with pytest.raises(V.VaultError, match="Wrong password"):
        V.Vault(path).unlock(OLD_TEMPORARY)
    V.Vault(path).unlock("my own password")


def test_an_older_vault_keeps_its_details_through_the_new_password(tmp_path):
    path = tmp_path / "vault.json"
    v = V.Vault(path)
    v.create(OLD_TEMPORARY)
    v.set_data(details())
    v._header["default_password"] = True
    v.save()
    old = V.Vault(path)
    old.unlock(OLD_TEMPORARY)
    with pytest.raises(V.VaultError):
        old.data()
    old.set_new_password("my own password")
    assert old.data()["fields"]["full_name"] == "Ana Souza"
    with pytest.raises(V.VaultError):
        V.Vault(path).set_new_password("my own password")   # locked: nothing to replace


def test_change_password_also_replaces_the_temporary_one(tmp_path):
    path = tmp_path / "vault.json"
    legacy_vault(path).change_password(OLD_TEMPORARY, "my own password")
    assert not V.Vault(path).needs_new_password
    with pytest.raises(V.VaultError, match="no vault yet"):
        V.Vault(tmp_path / "missing.json").change_password("anything", "a long new one")


def test_details_are_encrypted_on_disk_and_come_back_after_a_restart(tmp_path):
    path = tmp_path / "vault.json"
    v = V.Vault(path)
    v.create(PASSWORD)
    v.set_data(details())
    raw = path.read_text(encoding="utf-8")
    assert "Ana" not in raw and "Python" not in raw and "Badge" not in raw and PASSWORD not in raw
    v.lock()
    with pytest.raises(V.VaultError):
        v.data()
    again = V.Vault(path)
    again.unlock(PASSWORD)
    assert again.data()["fields"]["full_name"] == "Ana Souza"
    assert again.data()["custom"] == [{"label": "Badge", "value": "42"}]
    assert "Full name: Ana Souza" in again.profile_lines() and "Badge: 42" in again.profile_lines()


def test_changing_the_password_reencrypts_and_the_old_one_stops_working(tmp_path):
    path = tmp_path / "vault.json"
    v = V.Vault(path)
    v.create(PASSWORD)
    v.set_data(details())
    before = json.loads(path.read_text(encoding="utf-8"))
    with pytest.raises(V.VaultError):
        v.change_password(PASSWORD, "short")
    with pytest.raises(V.VaultError, match="different"):
        v.change_password(PASSWORD, PASSWORD)
    with pytest.raises(V.VaultError):
        v.change_password("not the password", "a much better one")
    assert v.unlocked                                     # a failed change leaves the vault as it was
    v.change_password(PASSWORD, "a much better one")
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["header"]["kdf"]["salt"] != before["header"]["kdf"]["salt"]
    assert not V.Vault(path).needs_new_password
    fresh = V.Vault(path)
    with pytest.raises(V.VaultError, match="Wrong password"):
        fresh.unlock(PASSWORD)
    fresh.unlock("a much better one")
    assert fresh.data()["fields"]["skills"] == "Python, Qt"


def test_a_tampered_file_or_header_is_refused(tmp_path):
    path = tmp_path / "vault.json"
    v = V.Vault(path)
    v.create(PASSWORD)
    v.set_data(details())
    envelope = json.loads(path.read_text(encoding="utf-8"))
    envelope["header"]["default_password"] = True           # authenticated: flipping it breaks the tag
    path.write_text(json.dumps(envelope), encoding="utf-8")
    with pytest.raises(V.VaultError):
        V.Vault(path).unlock(PASSWORD)
    legacy = tmp_path / "legacy.json"
    legacy_vault(legacy)
    envelope = json.loads(legacy.read_text(encoding="utf-8"))
    envelope["header"]["default_password"] = False          # clearing the "new password needed" flag
    legacy.write_text(json.dumps(envelope), encoding="utf-8")
    with pytest.raises(V.VaultError, match="Wrong password"):
        V.Vault(legacy).unlock(OLD_TEMPORARY)
    path.write_text("{\"header\": 3}", encoding="utf-8")
    with pytest.raises(V.VaultError, match="damaged"):
        V.Vault(path).unlock(PASSWORD)


def test_wrong_passwords_are_throttled(tmp_path):
    clock = Clock()
    v = V.Vault(tmp_path / "vault.json", clock=clock)
    v.create(PASSWORD)
    v.lock()
    for _ in range(3):
        with pytest.raises(V.VaultError, match="Wrong password"):
            v.unlock("nope")
    with pytest.raises(V.VaultError, match="Try again"):
        v.unlock(PASSWORD)                         # even the right one waits
    clock.t += 5
    v.unlock(PASSWORD)
    assert v.unlocked


def test_the_prompt_section_is_empty_without_details():
    assert V.vault_prompt([]) == ""
    assert "Full name: Ana" in V.vault_prompt(["Full name: Ana"])
