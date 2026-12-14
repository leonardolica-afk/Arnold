"""Tests for L2 Laya local setup and loader validation."""

import pytest
from pathlib import Path
from src.arnold.laya_setup import LAYA_CHECKPOINT_META, get_laya_setup_instructions, LayaLocalLoader

def test_laya_metadata():
    assert LAYA_CHECKPOINT_META["model_id"] == "convaiinnovations/laya-typed-decisions"
    assert LAYA_CHECKPOINT_META["license"] == "Apache-2.0"
    assert len(LAYA_CHECKPOINT_META["expected_files"]) > 0

def test_setup_instructions():
    instructions = get_laya_setup_instructions()
    assert "convaiinnovations/laya-typed-decisions" in instructions
    assert "snapshot_download" in instructions

def test_local_loader_missing_files(tmp_path):
    loader = LayaLocalLoader(local_dir=tmp_path / "nonexistent")
    ok, missing = loader.verify_local_checkpoint()
    assert ok is False
    
    with pytest.raises(FileNotFoundError):
        loader.load_local_agent()
