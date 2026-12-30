"""The Vault page on the real window: unlock, edit, save, auto-lock, password change, chat use."""
from __future__ import annotations

import pytest

from arnold.core.credentials import CredentialStore
from arnold.core.vault import Vault
from helpers import pump

PASSWORD = "first-chosen-pw"


@pytest.fixture
def window(qapp, keyring_backend):
    from arnold.services import Services
    from arnold.ui import theme
    from arnold.ui.main_window import MainWindow

    theme.apply(qapp)
    services = Services(credentials=CredentialStore(backend=keyring_backend))
    services.start(scan_cache=False)
    win = MainWindow(services)
    win.show()
    pump(qapp, 0.1)
    yield win, services
    win.close()
    pump(qapp, 0.1)


def test_unlock_edit_save_and_lock(qapp, window):
    win, services = window
    win.show_page("vault")
    page = win.vault
    pump(qapp, 0.05)
    assert page.stack.currentIndex() == 0 and page.repeat.isVisible() and page.btn_unlock.text() == "Create"
    page.password.setText(PASSWORD)
    page.repeat.setText("something else")
    page.btn_unlock.click()
    assert "differ" in page.lock_error.text() and not services.vault.exists()
    assert page.password.text() == "" and page.repeat.text() == ""
    page.password.setText("short")
    page.repeat.setText("short")
    page.btn_unlock.click()
    assert "at least" in page.lock_error.text() and not services.vault.exists()
    page.password.setText(PASSWORD)
    page.repeat.setText(PASSWORD)
    page.btn_unlock.click()
    pump(qapp, 0.05)
    assert page.stack.currentIndex() == 1 and services.vault.exists() and not page.lock_error.isVisible()
    page._editors["full_name"].setText("Ana Souza")
    page._editors["skills"].setPlainText("Python")
    page._add_custom("Badge", "42")
    win.show_page("models")                          # leaving and coming back keeps unsaved edits
    win.show_page("vault")
    pump(qapp, 0.05)
    assert page._editors["full_name"].text() == "Ana Souza"
    page.btn_save.click()
    page.btn_lock.click()
    assert not services.vault.unlocked and page._editors["full_name"].text() == ""
    assert page.stack.currentIndex() == 0 and not page.repeat.isVisible() and page.btn_unlock.text() == "Unlock"
    page.password.setText("wrong password")
    page.btn_unlock.click()
    assert page.lock_error.text() and page.stack.currentIndex() == 0 and page.password.text() == ""
    other = Vault(services.vault.path)
    other.unlock(PASSWORD)
    assert other.data()["fields"]["skills"] == "Python" and other.data()["custom"][0]["value"] == "42"


def test_idle_auto_lock_saves_pending_edits_first(qapp, window):
    win, services = window
    page = win.vault
    services.vault.create(PASSWORD)
    win.show_page("vault")
    pump(qapp, 0.05)
    page._editors["occupation"].setText("Designer")
    page._editors["occupation"].textEdited.emit("Designer")
    assert page._dirty and page._idle.isActive()
    page._idle.timeout.emit()
    assert not services.vault.unlocked and page.stack.currentIndex() == 0
    again = Vault(services.vault.path)
    again.unlock(PASSWORD)
    assert again.data()["fields"]["occupation"] == "Designer"


def test_only_local_models_read_the_vault_and_only_when_allowed(qapp, window):
    _win, services = window
    services.vault.create(PASSWORD)
    services.vault.set_data({"fields": {"full_name": "Ana Souza"}})
    chat = services.chat
    assert "Ana Souza" not in chat._system(local=True, include_private=True)          # off by default
    services.config.set("vault.share_with_local", True)
    assert "Full name: Ana Souza" in chat._system(local=True, include_private=True)
    assert "Ana Souza" not in chat._system(local=False, include_private=True)        # API models never
    services.vault.lock()
    assert "Ana Souza" not in chat._system(local=True, include_private=True)         # locked: nothing


def test_an_older_vault_shows_nothing_until_a_new_password_is_set(qapp, window):
    win, services = window
    old = Vault(services.vault.path)
    old.create("older-temp-pw")
    old.set_data({"fields": {"full_name": "Ana Souza"}})
    old._header["default_password"] = True          # as earlier versions saved it (authenticated flag)
    old.save()
    old.lock()
    win.show_page("vault")
    page = win.vault
    pump(qapp, 0.05)
    page.password.setText("older-temp-pw")
    page.btn_unlock.click()
    pump(qapp, 0.05)
    assert page.stack.currentIndex() == 2 and page._editors["full_name"].text() == ""
    services.config.set("vault.share_with_local", True)
    assert "Ana Souza" not in services.chat._system(local=True, include_private=True)
    page.new_password.setText("older-temp-pw")
    page.new_repeat.setText("older-temp-pw")
    page.btn_new_password.click()
    assert "different" in page.new_error.text() and page.stack.currentIndex() == 2
    page.new_password.setText("my own password")
    page.new_repeat.setText("my own password")
    page.btn_new_password.click()
    pump(qapp, 0.05)
    assert page.stack.currentIndex() == 1 and page._editors["full_name"].text() == "Ana Souza"
    assert not services.vault.needs_new_password
    page.btn_lock.click()
    again = Vault(services.vault.path)
    again.unlock("my own password")
    assert again.data()["fields"]["full_name"] == "Ana Souza"


def test_the_chat_button_covers_nothing_in_the_vault(qapp, window):
    win, services = window
    services.vault.create(PASSWORD)
    for size in ((1100, 700), (960, 620)):
        win.resize(*size)
        win.show_page("vault")
        pump(qapp, 0.4)
        save = win.vault.btn_save
        at = save.rect().translated(save.mapTo(win.desk, save.rect().topLeft()))
        assert not at.intersects(win.bubble.geometry())
