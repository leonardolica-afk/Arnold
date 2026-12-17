"""The Vault page on the real window: unlock, edit, save, auto-lock, password change, chat use."""
from __future__ import annotations

import pytest

from arnold.core.credentials import CredentialStore
from arnold.core.vault import DEFAULT_PASSWORD, Vault
from helpers import pump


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
    assert page.stack.currentIndex() == 0 and page.lock_hint.isVisible()
    page.password.setText("wrong")
    page.btn_unlock.click()
    assert page.lock_error.text() and page.stack.currentIndex() == 0 and page.password.text() == ""
    page.password.setText(DEFAULT_PASSWORD)
    page.btn_unlock.click()
    pump(qapp, 0.05)
    assert page.stack.currentIndex() == 1 and page.banner.isVisible()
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
    other = Vault(services.vault.path)
    other.unlock(DEFAULT_PASSWORD)
    assert other.data()["fields"]["skills"] == "Python" and other.data()["custom"][0]["value"] == "42"


def test_idle_auto_lock_saves_pending_edits_first(qapp, window):
    win, services = window
    page = win.vault
    services.vault.unlock(DEFAULT_PASSWORD)
    win.show_page("vault")
    pump(qapp, 0.05)
    page._editors["occupation"].setText("Designer")
    page._editors["occupation"].textEdited.emit("Designer")
    assert page._dirty and page._idle.isActive()
    page._idle.timeout.emit()
    assert not services.vault.unlocked and page.stack.currentIndex() == 0
    again = Vault(services.vault.path)
    again.unlock(DEFAULT_PASSWORD)
    assert again.data()["fields"]["occupation"] == "Designer"


def test_only_local_models_read_the_vault_and_only_when_allowed(qapp, window):
    _win, services = window
    services.vault.unlock(DEFAULT_PASSWORD)
    services.vault.set_data({"fields": {"full_name": "Ana Souza"}})
    chat = services.chat
    assert "Ana Souza" not in chat._system(local=True, include_private=True)          # off by default
    services.config.set("vault.share_with_local", True)
    assert "Full name: Ana Souza" in chat._system(local=True, include_private=True)
    assert "Ana Souza" not in chat._system(local=False, include_private=True)        # API models never
    services.vault.lock()
    assert "Ana Souza" not in chat._system(local=True, include_private=True)         # locked: nothing
