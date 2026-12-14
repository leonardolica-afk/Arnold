import pytest
import sys
import keyring
from src.arnold.main import ArnoldWindow
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app

def test_credential_persistence(qapp, tmp_path, monkeypatch):
    """Verify that credentials can be saved and retrieved securely via keyring."""
    store = {}
    monkeypatch.setattr(keyring, "set_password", lambda s, u, p: store.update({(s, u): p}))
    monkeypatch.setattr(keyring, "get_password", lambda s, u: store.get((s, u)))
    
    settings = QSettings(str(tmp_path / "test.ini"), QSettings.IniFormat)
    window = ArnoldWindow(settings=settings)
    
    test_key = "sk-test-12345"
    window.api_key_input.setText(test_key)
    
    window._on_remember_api_key_toggled(True)
    
    retrieved = keyring.get_password("Arnold", "api_key")
    assert retrieved == test_key

def test_credential_not_in_settings(qapp, tmp_path, monkeypatch):
    """Verify that the API key never touches the QSettings file."""
    store = {}
    monkeypatch.setattr(keyring, "set_password", lambda s, u, p: store.update({(s, u): p}))
    
    settings_file = tmp_path / "test.ini"
    settings = QSettings(str(settings_file), QSettings.IniFormat)
    window = ArnoldWindow(settings=settings)
    
    window.api_key_input.setText("sk-secret-key")
    window._on_remember_api_key_toggled(True)
    window.save_settings()
    settings.sync()
    
    if settings_file.exists():
        content = settings_file.read_text()
        assert "sk-secret-key" not in content
    else:
        # File not created because no settings changed, which is also fine (no secrets stored)
        assert True
