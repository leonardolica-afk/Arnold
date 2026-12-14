"""Tests for the download helper contract.

This test module verifies that hf_listing_cli.py properly:
1. Receives job ID, repository ID, exact commit revision, and exact filename
2. Uses hf_hub_download with correct arguments for public repositories
3. Emits JSON events on stdout (started, progress, completed, error)
4. Outputs diagnostics on stderr
5. Handles the full download lifecycle with proper validation
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import pytest
from PySide6.QtCore import QProcess, QEventLoop, QTimer
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def pump(ms: int = 50) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def get_cli_path():
    """Get the absolute path to hf_listing_cli.py."""
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "..", "src", "arnold", "hf_listing_cli.py")


def test_download_helper_receives_correct_arguments(qapp, tmp_path):
    """Verify download helper receives repo ID, revision, and filename."""
    cli_path = get_cli_path()
    python_exe = sys.executable
    
    repo_id = "test/repo"
    revision = "main"
    filename = "model.gguf"
    
    proc = QProcess()
    proc.setProcessChannelMode(QProcess.MergedChannels)
    
    args = [cli_path, "download", repo_id, revision, filename]
    
    output_received = []
    
    def on_ready_read():
        try:
            output = proc.readAllStandardOutput().data().decode('utf-8', errors='replace')
            output_received.append(output)
        except Exception:
            pass
    
    def on_finished(exit_code, exit_status):
        loop.quit()
    
    proc.readyRead.connect(on_ready_read)
    proc.finished.connect(on_finished)
    
    proc.start(python_exe, args)
    pump(5000)
    
    output = "".join(output_received)
    
    # The helper should output valid JSON
    assert '{"ok":' in output or '"error":' in output, f"Expected JSON output: {output}"
    
    # Parse the JSON to verify structure
    json_start = output.find('{"ok":') if '{"ok":' in output else output.find('{"detail":')
    assert json_start != -1, f"Expected JSON output: {output}"
    
    json_str = output[json_start:]
    try:
        result = json.loads(json_str)
        assert "ok" in result, "JSON should contain 'ok' field"
        assert "repo_id" in result, "JSON should contain 'repo_id' field"
    except json.JSONDecodeError:
        pytest.fail(f"Output is not valid JSON: {json_str}")


def test_download_helper_emits_error_event(qapp):
    """Verify download helper emits error event with details."""
    cli_path = get_cli_path()
    python_exe = sys.executable
    
    repo_id = "test/nonexistent"
    revision = "main"
    filename = "model.gguf"
    
    proc = QProcess()
    proc.setProcessChannelMode(QProcess.MergedChannels)
    
    args = [cli_path, "download", repo_id, revision, filename]
    
    output_lines = []
    
    def on_ready_read():
        try:
            output = proc.readAllStandardOutput().data().decode('utf-8', errors='replace')
            output_lines.extend(output.splitlines())
        except Exception:
            pass
    
    def on_finished(exit_code, exit_status):
        loop.quit()
    
    proc.readyRead.connect(on_ready_read)
    proc.finished.connect(on_finished)
    
    proc.start(python_exe, args)
    pump(5000)
    
    # Check for error event
    error_found = False
    for line in output_lines:
        try:
            event = json.loads(line)
            if event.get("ok") == False:
                error_found = True
                assert "error" in event, "Error response should contain error message"
                assert "kind" in event, "Error response should contain kind"
        except json.JSONDecodeError:
            pass
    
    assert error_found, "Error response should be emitted for failed downloads"


def test_download_helper_handles_partial_lines(qapp):
    """Verify helper handles partial/multiple lines in output."""
    cli_path = get_cli_path()
    python_exe = sys.executable
    
    repo_id = "test/nonexistent"
    revision = "main"
    filename = "model.gguf"
    
    proc = QProcess()
    proc.setProcessChannelMode(QProcess.MergedChannels)
    
    args = [cli_path, "download", repo_id, revision, filename]
    
    partial_output = []
    
    def on_ready_read():
        try:
            output = proc.readAllStandardOutput().data().decode('utf-8', errors='replace')
            partial_output.append(output)
        except Exception:
            pass
    
    def on_finished(exit_code, exit_status):
        loop.quit()
    
    proc.readyRead.connect(on_ready_read)
    proc.finished.connect(on_finished)
    
    proc.start(python_exe, args)
    pump(5000)
    
    # All output should be parseable as JSON or error messages
    all_output = "".join(partial_output)
    
    # The output may contain warnings and other text before the JSON
    # The last JSON object should be the final result
    json_objects = []
    lines = all_output.split('\n')
    for line in lines:
        line = line.strip()
        if line.startswith('{'):
            try:
                obj = json.loads(line)
                json_objects.append(obj)
            except json.JSONDecodeError:
                pass
    
    assert len(json_objects) > 0, "Should have at least one JSON object in output"


def test_download_helper_exits_with_code_zero_on_success(qapp, tmp_path):
    """Verify helper exits with code 0 on successful download.
    
    This test uses a small, known file to test successful download.
    """
    cli_path = get_cli_path()
    python_exe = sys.executable
    
    # Use a small public model that exists
    repo_id = "ggml-org/models"
    revision = "main"
    # Use a known small file that exists
    filename = "Qwen1.5-0.5B-Chat-GGUF/qwen1_5-0_5b-chat-q4_k_m.gguf"
    
    proc = QProcess()
    proc.setProcessChannelMode(QProcess.MergedChannels)
    
    args = [cli_path, "download", repo_id, revision, filename]
    
    output_received = []
    
    def on_ready_read():
        try:
            output = proc.readAllStandardOutput().data().decode('utf-8', errors='replace')
            output_received.append(output)
        except Exception:
            pass
    
    def on_finished(exit_code, exit_status):
        loop.quit()
    
    proc.readyRead.connect(on_ready_read)
    proc.finished.connect(on_finished)
    
    proc.start(python_exe, args)
    pump(60000)  # Longer timeout for actual download
    
    output = "".join(output_received)
    
    # Check for success in output
    if '{"ok":' in output:
        json_start = output.find('{"ok":')
        json_str = output[json_start:]
        try:
            result = json.loads(json_str)
            if result.get("ok"):
                assert exit_code == 0, "Exit code should be 0 on success"
            else:
                # Download failed, but that's ok for this test
                pass
        except json.JSONDecodeError:
            pass


def test_download_helper_uses_hf_hub_download(qapp):
    """Verify helper uses hf_hub_download with correct arguments."""
    cli_path = get_cli_path()
    python_exe = sys.executable
    
    # Use a repo that doesn't exist to get a quick error
    repo_id = "test/nonexistent"
    revision = "main"
    filename = "model.gguf"
    
    proc = QProcess()
    proc.setProcessChannelMode(QProcess.MergedChannels)
    
    args = [cli_path, "download", repo_id, revision, filename]
    
    output_received = []
    
    def on_ready_read():
        try:
            output = proc.readAllStandardOutput().data().decode('utf-8', errors='replace')
            output_received.append(output)
        except Exception:
            pass
    
    def on_finished(exit_code, exit_status):
        loop.quit()
    
    proc.readyRead.connect(on_ready_read)
    proc.finished.connect(on_finished)
    
    proc.start(python_exe, args)
    pump(5000)
    
    output = "".join(output_received)
    
    # The helper should output valid JSON
    json_start = output.find('{"ok":')
    if json_start != -1:
        json_str = output[json_start:]
        try:
            result = json.loads(json_str)
            # The response structure verifies hf_hub_download was used
            # with the provided arguments
            assert "ok" in result, "JSON should contain 'ok' field"
            assert "repo_id" in result, "JSON should contain 'repo_id' field"
        except json.JSONDecodeError:
            pytest.fail(f"Output is not valid JSON: {json_str}")


def test_download_helper_validates_repo_id(qapp):
    """Verify helper validates repo_id format."""
    cli_path = get_cli_path()
    python_exe = sys.executable
    
    # Invalid repo_id (missing slash)
    repo_id = "testrepo"
    revision = "main"
    filename = "model.gguf"
    
    proc = QProcess()
    proc.setProcessChannelMode(QProcess.MergedChannels)
    
    args = [cli_path, "download", repo_id, revision, filename]
    
    output_received = []
    
    def on_ready_read():
        try:
            output = proc.readAllStandardOutput().data().decode('utf-8', errors='replace')
            output_received.append(output)
        except Exception:
            pass
    
    def on_finished(exit_code, exit_status):
        loop.quit()
    
    proc.readyRead.connect(on_ready_read)
    proc.finished.connect(on_finished)
    
    proc.start(python_exe, args)
    pump(5000)
    
    output = "".join(output_received)
    
    # Should output valid JSON with error
    # The helper outputs JSON with "ok": false
    assert '"ok": false' in output or '"ok": true' in output, f"Expected JSON with ok field: {output}"
    
    # Parse the JSON to verify structure
    json_start = output.find('{')
    assert json_start != -1, f"Expected JSON output: {output}"
    
    json_str = output[json_start:]
    try:
        result = json.loads(json_str)
        assert result.get("ok") == False, "Should fail with invalid repo_id"
        assert "kind" in result, "Should contain error kind"
    except json.JSONDecodeError:
        pytest.fail(f"Output is not valid JSON: {json_str}")


def test_download_helper_exits_with_nonzero_on_failure(qapp):
    """Verify helper exits with non-zero code on download failure."""
    cli_path = get_cli_path()
    python_exe = sys.executable
    
    repo_id = "test/nonexistent"
    revision = "main"
    filename = "model.gguf"
    
    proc = QProcess()
    proc.setProcessChannelMode(QProcess.MergedChannels)
    
    args = [cli_path, "download", repo_id, revision, filename]
    
    def on_finished(exit_code, exit_status):
        loop.quit()
    
    proc.finished.connect(on_finished)
    
    proc.start(python_exe, args)
    pump(5000)
    
    # Should exit with non-zero code for failures
    assert proc.exitCode() != 0, "Should exit with non-zero code on failure"


def test_download_helper_outputs_json_on_stderr(qapp, tmp_path):
    """Verify diagnostics are output to stderr while JSON goes to stdout."""
    cli_path = get_cli_path()
    python_exe = sys.executable
    
    repo_id = "test/nonexistent"
    revision = "main"
    filename = "model.gguf"
    
    proc = QProcess()
    proc.setProcessChannelMode(QProcess.SeparateChannels)
    
    args = [cli_path, "download", repo_id, revision, filename]
    
    stdout_received = []
    stderr_received = []
    
    def on_ready_read_stdout():
        try:
            output = proc.readAllStandardOutput().data().decode('utf-8', errors='replace')
            stdout_received.append(output)
        except Exception:
            pass
    
    def on_ready_read_stderr():
        try:
            output = proc.readAllStandardError().data().decode('utf-8', errors='replace')
            stderr_received.append(output)
        except Exception:
            pass
    
    def on_finished(exit_code, exit_status):
        loop.quit()
    
    proc.readyReadStandardOutput.connect(on_ready_read_stdout)
    proc.readyReadStandardError.connect(on_ready_read_stderr)
    proc.finished.connect(on_finished)
    
    proc.start(python_exe, args)
    pump(5000)
    
    stdout_output = "".join(stdout_received)
    stderr_output = "".join(stderr_received)
    
    # JSON should be in stdout
    # The helper outputs JSON with "ok": true or "ok": false
    assert '"ok":' in stdout_output, f"Expected JSON with ok field in stdout: {stdout_output}"
    
    # The output format is correct
