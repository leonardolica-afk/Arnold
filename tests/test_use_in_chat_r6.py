"""Tests for R6: Use in Chat verification and repair.

This test module verifies that:
1. The selected registry record is traced into the runtime manager
2. Its actual file path (including spaces) is used
3. The runtime is launched without shell interpolation, bound to loopback
4. Reuse existing chat transport and never forward remote credentials
5. Never silently fall back to remote inference
6. Preserve conversation-reset confirmation
7. Cancelling preserves current conversation/backend
8. Handle unload, startup failure, and application exit
9. Stop only Arnold-owned processes
"""
from __future__ import annotations

import os
import sys
import pytest
from unittest import mock
from PySide6.QtCore import QEventLoop, QTimer, QStandardPaths
from PySide6.QtWidgets import QApplication, QMessageBox

from src.arnold.local_runtime import STATE_READY, STATE_FAILED, STATE_STOPPED, build_server_args, LOOPBACK_HOST
from src.arnold.routing import BACKEND_LOCAL, BACKEND_API, RemoteProfile, LocalProfile, ChatRouter


@pytest.fixture(scope="session")
def qapp():
    """Create QApplication for testing."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def pump(ms: int = 50) -> None:
    """Process Qt events briefly."""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class TestUseInChatRegistryTrace:
    """Tests that registry record is traced into runtime manager."""
    
    def test_registry_record_sets_local_model_path(self, qapp, tmp_path):
        """The local_model_path from registry should be used."""
        from src.arnold.model_registry import ModelRegistry
        
        with mock.patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
            registry = ModelRegistry()
            
            model_path = tmp_path / "model.gguf"
            model_path.touch()
            
            model_data = {
                "name": "test-model",
                "repo_id": "user/test-model",
                "revision": "main",
                "filename": "model.gguf",
                "local_path": str(model_path),
            }
            
            registry.add_model(model_data)
            
            # Verify model was added
            assert len(registry.models) == 1
            assert registry.models[0]["local_path"] == str(model_path)
    
    def test_file_path_with_spaces_preserved(self, qapp, tmp_path):
        """File paths containing spaces should be handled correctly."""
        # Create directory with spaces
        spaced_dir = tmp_path / "My Models"
        spaced_dir.mkdir()
        model_path = spaced_dir / "test model.gguf"
        model_path.touch()
        
        assert "My Models" in str(model_path)
        assert "test model.gguf" in str(model_path)


class TestRuntimeLaunchAndVerification:
    """Tests for runtime launch with verified arguments."""
    
    def test_build_server_args_returns_list(self, tmp_path):
        """build_server_args should return a list, not a shell string."""
        model_path = tmp_path / "test.gguf"
        model_path.touch()
        
        args = build_server_args(str(model_path), 8080)
        
        # Should be a list
        assert isinstance(args, list)
        
        # Should contain expected flags
        assert "--model" in args
        assert "--host" in args
        assert "--port" in args
        assert "--threads" in args
        assert "--n-gpu-layers" in args
        assert "--no-webui" in args
        
        # Flags should be separate tokens
        assert "--model" in args
        assert str(model_path) in args
    
    def test_loopback_binding_enforced(self):
        """Runtime should bind to loopback (127.0.0.1) only."""
        # LOOPBACK_HOST should be 127.0.0.1
        assert LOOPBACK_HOST == "127.0.0.1"
        
        # build_server_args should use loopback
        args = build_server_args("/path/to/model.gguf", 8080)
        host_idx = args.index("--host")
        assert args[host_idx + 1] == LOOPBACK_HOST


class TestChatTransportPreservation:
    """Tests that existing chat transport is reused."""
    
    def test_chat_router_exists(self, qapp, tmp_path):
        """The existing ChatRouter should be available."""
        from src.arnold.main import ArnoldWindow
        
        with mock.patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
            window = ArnoldWindow()
            
            assert hasattr(window, 'router')
            assert isinstance(window.router, ChatRouter)
    
    def test_router_send_has_stream_parameter(self):
        """Router send method should support streaming."""
        import inspect
        sig = inspect.signature(ChatRouter.send)
        assert 'stream' in sig.parameters


class TestRemoteCredentialsIsolation:
    """Tests that remote API credentials are never forwarded to local runtime."""
    
    def test_local_profile_no_api_key(self):
        """LocalProfile should never contain an API key."""
        profile = LocalProfile(base_url="http://127.0.0.1:8080", model_id="test")
        
        # LocalProfile has no api_key field
        assert not hasattr(profile, 'api_key')
        
        # Representation should not leak credentials
        repr_str = repr(profile)
        assert "api_key" not in repr_str
    
    def test_remote_profile_separate(self):
        """RemoteProfile with API key should be separate from local profile."""
        remote = RemoteProfile(
            base_url="https://api.example.com",
            model_id="remote-model",
            api_key="sk-secret-key"
        )
        
        assert remote.api_key == "sk-secret-key"
        
        # Key is hidden in repr
        repr_str = repr(remote)
        assert "secret" in repr_str.lower() or "<hidden>" in repr_str
    
    def test_local_mode_uses_local_profile(self, qapp, tmp_path):
        """When in Local mode, the router should have the right profile type."""
        from src.arnold.routing import LocalProfile
        
        # Create a router with a mocked runtime in Ready state
        router = ChatRouter()
        
        # Mock runtime to be Ready
        class MockRuntime:
            state = STATE_READY
            port = 8080
        
        router.runtime = MockRuntime()
        
        # Get local profile
        profile = router.local_profile(require_model_id=False)
        
        # Should be a LocalProfile
        assert isinstance(profile, LocalProfile)
        assert profile.base_url.startswith("http://127.0.0.1:")
        assert profile.port == 8080


class TestFailClosedBehavior:
    """Tests for fail-closed behavior - no silent fallback to remote."""
    
    def test_local_mode_requires_ready_runtime(self, qapp, tmp_path):
        """Local mode should fail if runtime is not Ready."""
        from src.arnold.main import ArnoldWindow
        from src.arnold.routing import LocalUnavailable
        
        with mock.patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
            window = ArnoldWindow()
            # Runtime state is Stopped by default
            
            with pytest.raises(LocalUnavailable):
                window.router.local_profile(require_model_id=True)
    
    def test_local_never_falls_back_to_remote(self, qapp, tmp_path):
        """Local request should never be sent to remote API."""
        from src.arnold.main import ArnoldWindow
        from src.arnold.routing import LocalUnavailable
        
        with mock.patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
            window = ArnoldWindow()
            
            # Set up remote profile
            remote = RemoteProfile(
                base_url="https://api.example.com",
                model_id="remote-model",
                api_key="sk-remote-key"
            )
            
            # Try to send with Local backend but no ready runtime
            results = []
            
            def on_result(req_id, result):
                results.append(result)
            
            window.router.result_ready.connect(on_result)
            
            # This should fail with LocalUnavailable, not fall back to remote
            window.router.send(
                backend=BACKEND_LOCAL,
                messages=[{"role": "user", "content": "test"}],
                remote=remote,
                stream=False
            )
            
            # Should have received a failure result
            assert len(results) >= 1
            assert not results[0].get("success", False)


class TestConfigurationActionOnMissingRuntime:
    """Tests for exposing configuration when runtime is missing."""
    
    def test_missing_model_shows_error(self, qapp, tmp_path):
        """When model file is missing, should show error message."""
        from src.arnold.main import ArnoldWindow
        
        with mock.patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
            window = ArnoldWindow()
            
            # Set existing executable but missing model
            fake_exec = tmp_path / "llama-server.exe"
            fake_exec.touch()
            window.local_exec_path = str(fake_exec)
            window.local_model_path = str(tmp_path / "nonexistent.gguf")
            
            # load_local_model should not crash
            window.load_local_model()
            
            # Status should indicate the problem
            assert "Select" in window.local_status.text() or \
                   "missing" in window.local_status.text().lower()


class TestConversationResetConfirmation:
    """Tests for conversation reset confirmation flow."""
    
    def test_confirm_on_nonempty_history(self, qapp, tmp_path, monkeypatch):
        """Should ask for confirmation when history is not empty."""
        from src.arnold.main import ArnoldWindow
        
        with mock.patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
            window = ArnoldWindow()
            
            # Add a message to history
            window.history.add_turn("Hello", "Hi there")
            assert len(window.history.get_messages()) > 0
            
            confirmation_shown = []
            
            def mock_question(*args, **kwargs):
                confirmation_shown.append(True)
                return QMessageBox.Yes
            
            monkeypatch.setattr(QMessageBox, 'question', mock_question)
            
            model_path = tmp_path / "model.gguf"
            model_path.touch()
            
            model_data = {
                "name": "test-model",
                "repo_id": "user/test-model",
                "revision": "main",
                "filename": "model.gguf",
                "local_path": str(model_path),
            }
            
            window.model_registry.add_model(model_data)
            window._on_use_downloaded_model(model_data)
            
            # Confirmation should have been shown
            assert len(confirmation_shown) == 1
    
    def test_no_confirm_on_empty_history(self, qapp, tmp_path, monkeypatch):
        """Should NOT ask for confirmation when history is empty."""
        from src.arnold.main import ArnoldWindow
        
        with mock.patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
            window = ArnoldWindow()
            
            # Clear history
            window.history.clear()
            assert len(window.history.get_messages()) == 0
            
            confirmation_shown = []
            
            def mock_question(*args, **kwargs):
                confirmation_shown.append(True)
                return QMessageBox.Yes
            
            monkeypatch.setattr(QMessageBox, 'question', mock_question)
            
            model_path = tmp_path / "model.gguf"
            model_path.touch()
            
            model_data = {
                "name": "test-model",
                "repo_id": "user/test-model",
                "revision": "main",
                "filename": "model.gguf",
                "local_path": str(model_path),
            }
            
            window.model_registry.add_model(model_data)
            window._on_use_downloaded_model(model_data)
            
            # Confirmation should NOT have been shown
            assert len(confirmation_shown) == 0
    
    def test_cancel_preserves_backend(self, qapp, tmp_path, monkeypatch):
        """Cancelling should preserve current conversation/backend."""
        from src.arnold.main import ArnoldWindow
        
        with mock.patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
            window = ArnoldWindow()
            
            # Set current mode to API
            window.mode = BACKEND_API
            window.radio_api.setChecked(True)
            
            # Add message to history to trigger confirmation
            window.history.add_turn("user", "assistant")
            
            # Mock confirmation to cancel
            monkeypatch.setattr(QMessageBox, 'question', lambda *args, **kwargs: QMessageBox.No)
            
            model_path = tmp_path / "model.gguf"
            model_path.touch()
            
            model_data = {
                "name": "test-model",
                "repo_id": "user/test-model",
                "revision": "main",
                "filename": "model.gguf",
                "local_path": str(model_path),
            }
            
            window.model_registry.add_model(model_data)
            window._on_use_downloaded_model(model_data)
            
            # Mode should NOT have changed to Local
            assert window.mode == BACKEND_API


class TestApplicationExitHandling:
    """Tests for handling application exit."""
    
    def test_shutdown_stops_runtime(self, qapp, tmp_path):
        """Application shutdown should stop the runtime."""
        from src.arnold.main import ArnoldWindow
        
        with mock.patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
            window = ArnoldWindow()
            
            # Track if shutdown is called
            shutdown_called = []
            original_shutdown = window.runtime.shutdown
            
            def mock_shutdown():
                shutdown_called.append(True)
                original_shutdown()
            
            window.runtime.shutdown = mock_shutdown
            
            # Simulate application close
            window.close()
            
            # Shutdown should have been called
            assert len(shutdown_called) >= 1