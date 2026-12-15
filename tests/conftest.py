"""Shared fixtures. Every test runs against throw-away locations:

* ``ARNOLD_DATA_DIR``     a fresh temporary data directory per test (never the real store)
* ``HF_HUB_CACHE``        an empty temporary Hugging Face cache (the real cache is never scanned)
* ``ARNOLD_RUNTIMES_DIR`` an empty folder, so no real runtime (llama-server, Laya, browser) is
  used unless a test opts in explicitly (the ``integration`` tests)
* ``HF_HUB_OFFLINE=1``    no test talks to huggingface.co

They are set before any ``arnold``/``huggingface_hub`` import because some
values (the HF cache path) are read at import time.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

_SESSION_TMP = Path(tempfile.mkdtemp(prefix="arnold-tests-"))
os.environ["ARNOLD_DATA_DIR"] = str(_SESSION_TMP / "data")
os.environ["ARNOLD_RUNTIMES_DIR"] = str(_SESSION_TMP / "no-runtimes")
os.environ["HF_HUB_CACHE"] = str(_SESSION_TMP / "hf-cache")
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["ARNOLD_AUDIO_OUTPUT"] = "fake"     # never open the real speaker from a test

from helpers import FakeKeyring  # noqa: E402


def pytest_configure(config) -> None:
    config.addinivalue_line("markers", "integration: uses a real runtime installed under runtimes/ "
                                       "(skipped, with the reason, when it is not installed)")


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "data"
    monkeypatch.setenv("ARNOLD_DATA_DIR", str(path))
    return path


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def keyring_backend() -> FakeKeyring:
    return FakeKeyring()


@pytest.fixture
def fake_openai():
    from helpers import FakeOpenAI

    server = FakeOpenAI()
    yield server
    server.close()
