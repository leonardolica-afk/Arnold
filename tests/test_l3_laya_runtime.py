"""L3: Tests for Laya runtime process management and lifecycle."""

import pytest
from src.arnold.browser.laya_runtime import LayaRuntime, LayaState

def test_laya_runtime_lifecycle():
    runtime = LayaRuntime("dummy_checkpoint_path")
    assert runtime.state == LayaState.STOPPED

    # Mock subprocess to avoid real process spawning in unit test
    class MockPopen:
        def terminate(self):
            pass
        def wait(self):
            return 0

    import subprocess
    original_popen = subprocess.Popen
    subprocess.Popen = lambda *args, **kwargs: MockPopen()

    try:
        assert runtime.start() is True
        assert runtime.state == LayaState.AVAILABLE
        assert runtime.test_decision() is True

        runtime.stop()
        assert runtime.state == LayaState.STOPPED
    finally:
        subprocess.Popen = original_popen
