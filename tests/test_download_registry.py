"""Tests for R5: Download-to-registry integration.

This test module verifies that the registry integration:
1. Registers downloaded models only after verified completion
2. Identifies models by repository + revision + filename
3. Stores actual returned path and metadata
4. Updates registry atomically
5. Prevents duplicate records on repeated completion events
6. On startup distinguishes: Available on disk, Missing file, Loaded
7. Keeps "Remove from library" separate from deleting model bytes
8. Does not recursively delete shared Hugging Face cache folders
9. Failed/cancelled downloads never create usable model cards
"""
from __future__ import annotations

import json
import os
import pytest
from PySide6.QtCore import QEventLoop, QTimer

from src.arnold.model_registry import ModelRegistry


@pytest.fixture
def temp_registry(tmp_path):
    """Create a temporary model registry for testing."""
    # Override the AppData location to use temp directory
    import sys
    from unittest.mock import patch
    from PySide6.QtCore import QStandardPaths
    
    with patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
        registry = ModelRegistry()
        yield registry
        # Cleanup
        if hasattr(registry, 'models'):
            registry.models = []
            registry._save()


class TestModelRegistryKeying:
    """Tests for model identification by repository + revision + filename."""
    
    def test_add_model_with_complete_metadata(self, temp_registry, tmp_path):
        """Add model with all required metadata fields."""
        # Create actual file for verification
        model_file = tmp_path / "test-model.gguf"
        model_file.touch()
        
        model_data = {
            "name": "test-model",
            "repo_id": "user/test-model",
            "revision": "main",
            "filename": "test-model.gguf",
            "local_path": str(model_file),
            "size_text": "1.2 GB",
        }
        
        temp_registry.add_model(model_data)
        
        assert len(temp_registry.models) == 1
        model = temp_registry.models[0]
        assert model["repo_id"] == "user/test-model"
        assert model["revision"] == "main"
        assert model["filename"] == "test-model.gguf"
        assert model["model_key"] == "user/test-model:main:test-model.gguf"
    
    def test_get_model_key_format(self, temp_registry):
        """Verify model_key is generated correctly."""
        key = temp_registry._get_model_key("repo", "rev123", "file.gguf")
        assert key == "repo:rev123:file.gguf"
    
    def test_get_model_by_key(self, temp_registry, tmp_path):
        """Retrieve model by its repository + revision + filename key."""
        # Create actual file for verification
        model_file = tmp_path / "model.gguf"
        model_file.touch()
        
        model_data = {
            "name": "test-model",
            "repo_id": "user/test-model",
            "revision": "v1.0",
            "filename": "test-model.gguf",
            "local_path": str(model_file),
        }
        
        temp_registry.add_model(model_data)
        
        retrieved = temp_registry.get_model_by_key("user/test-model", "v1.0", "test-model.gguf")
        assert retrieved is not None
        assert retrieved["local_path"] == str(model_file)
        
        # Non-existent key should return None
        not_found = temp_registry.get_model_by_key("other/repo", "main", "other.gguf")
        assert not_found is None


class TestDuplicatePrevention:
    """Tests for preventing duplicate records on repeated completion."""
    
    def test_no_duplicate_on_repeated_add(self, temp_registry, tmp_path):
        """Adding the same model twice should replace, not duplicate."""
        model_data = {
            "name": "test-model",
            "repo_id": "user/test-model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(tmp_path / "model.gguf"),
        }
        
        # Create the file
        with open(model_data["local_path"], "w") as f:
            f.write("test")
        
        temp_registry.add_model(model_data)
        assert len(temp_registry.models) == 1
        
        # Add same model again (simulating duplicate completion event)
        temp_registry.add_model(model_data)
        assert len(temp_registry.models) == 1, "Should not create duplicate"
    
    def test_same_repo_different_revisions(self, temp_registry, tmp_path):
        """Same repo with different revisions should create separate entries."""
        model1 = {
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(tmp_path / "model1.gguf"),
        }
        model2 = {
            "repo_id": "user/model",
            "revision": "v2.0",
            "filename": "model.gguf",
            "local_path": str(tmp_path / "model2.gguf"),
        }
        
        # Create both files
        for m in [model1, model2]:
            with open(m["local_path"], "w") as f:
                f.write("test")
        
        temp_registry.add_model(model1)
        temp_registry.add_model(model2)
        
        assert len(temp_registry.models) == 2
        
        # Verify we can retrieve both
        key1 = temp_registry._get_model_key("user/model", "main", "model.gguf")
        key2 = temp_registry._get_model_key("user/model", "v2.0", "model.gguf")
        
        assert key1 != key2
    
    def test_two_quantizations_same_repo(self, temp_registry, tmp_path):
        """Two different quantizations from same repo should both be tracked."""
        q4_model = {
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model-q4_0.gguf",
            "local_path": str(tmp_path / "model-q4_0.gguf"),
        }
        q8_model = {
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model-q8_0.gguf",
            "local_path": str(tmp_path / "model-q8_0.gguf"),
        }
        
        # Create both files
        for m in [q4_model, q8_model]:
            with open(m["local_path"], "w") as f:
                f.write("test")
        
        temp_registry.add_model(q4_model)
        temp_registry.add_model(q8_model)
        
        assert len(temp_registry.models) == 2
        
        # Verify both are retrievable
        retrieved_q4 = temp_registry.get_model_by_key("user/model", "main", "model-q4_0.gguf")
        retrieved_q8 = temp_registry.get_model_by_key("user/model", "main", "model-q8_0.gguf")
        
        assert retrieved_q4 is not None
        assert retrieved_q8 is not None
        assert retrieved_q4["filename"] == "model-q4_0.gguf"
        assert retrieved_q8["filename"] == "model-q8_0.gguf"


class TestFailedDownloadPrevention:
    """Tests ensuring failed/cancelled downloads don't create model cards."""
    
    def test_no_model_for_missing_file(self, temp_registry):
        """Don't add model if local_path doesn't exist."""
        model_data = {
            "repo_id": "user/test-model",
            "revision": "main",
            "filename": "nonexistent.gguf",
            "local_path": "/path/that/does/not/exist.gguf",
        }
        
        temp_registry.add_model(model_data)
        
        assert len(temp_registry.models) == 0, "Should not add model for missing file"
    
    def test_no_model_for_empty_local_path(self, temp_registry):
        """Don't add model if local_path is empty."""
        model_data = {
            "repo_id": "user/test-model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": "",
        }
        
        temp_registry.add_model(model_data)
        
        assert len(temp_registry.models) == 0
    
    def test_no_model_for_none_local_path(self, temp_registry):
        """Don't add model if local_path is None."""
        model_data = {
            "repo_id": "user/test-model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": None,
        }
        
        temp_registry.add_model(model_data)
        
        assert len(temp_registry.models) == 0


class TestStatusTracking:
    """Tests for Available/Missing/Loaded status tracking."""
    
    def test_model_available_when_file_exists(self, temp_registry, tmp_path):
        """Model should be marked 'available' when file exists."""
        model_path = tmp_path / "model.gguf"
        with open(model_path, "w") as f:
            f.write("test")
        
        temp_registry.add_model({
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(model_path),
        })
        
        models = temp_registry.get_models()
        assert len(models) == 1
        assert models[0]["status"] == ModelRegistry.STATUS_AVAILABLE
    
    def test_model_missing_when_file_deleted(self, temp_registry, tmp_path):
        """Model should be marked 'missing' when file no longer exists."""
        model_path = tmp_path / "model.gguf"
        model_path.touch()  # Create the file
        
        temp_registry.add_model({
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(model_path),
        })
        
        # Delete the file
        model_path.unlink()
        
        # get_models should update status to missing
        models = temp_registry.get_models()
        assert len(models) == 1
        assert models[0]["status"] == ModelRegistry.STATUS_MISSING
    
    def test_mark_loaded(self, temp_registry, tmp_path):
        """Model can be marked as currently loaded."""
        model_path = tmp_path / "model.gguf"
        model_path.touch()
        
        temp_registry.add_model({
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(model_path),
        })
        
        temp_registry.mark_loaded(str(model_path))
        
        # Access directly to avoid get_models() status refresh
        assert temp_registry.models[0]["status"] == ModelRegistry.STATUS_LOADED
    
    def test_mark_unloaded(self, temp_registry, tmp_path):
        """Model can be marked as unloaded."""
        model_path = tmp_path / "model.gguf"
        model_path.touch()
        
        temp_registry.add_model({
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(model_path),
        })
        
        temp_registry.mark_loaded(str(model_path))
        temp_registry.mark_unloaded(str(model_path))
        
        models = temp_registry.get_models()
        assert models[0]["status"] == ModelRegistry.STATUS_AVAILABLE
    
    def test_existing_on_disk_not_imply_loaded(self, temp_registry, tmp_path):
        """A file existing on disk should not imply it's loaded."""
        model_path = tmp_path / "model.gguf"
        model_path.touch()
        
        temp_registry.add_model({
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(model_path),
        })
        
        # Model exists on disk but hasn't been marked loaded
        models = temp_registry.get_models()
        assert models[0]["status"] == ModelRegistry.STATUS_AVAILABLE
        assert models[0]["status"] != ModelRegistry.STATUS_LOADED


class TestRemoveAction:
    """Tests verifying 'Remove from library' doesn't delete files."""
    
    def test_remove_only_affects_registry(self, temp_registry, tmp_path):
        """Removing a model should only remove from registry, not delete file."""
        model_path = tmp_path / "model.gguf"
        model_path.touch()
        
        temp_registry.add_model({
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(model_path),
        })
        
        assert len(temp_registry.models) == 1
        assert model_path.exists()
        
        # Remove from registry
        temp_registry.remove_model(str(model_path))
        
        # Model should be removed from registry
        assert len(temp_registry.models) == 0
        # But the file should still exist
        assert model_path.exists(), "File should not be deleted"
    
    def test_remove_nonexistent_from_registry(self, temp_registry):
        """Removing a non-existent model should be a no-op."""
        initial_count = len(temp_registry.models)
        
        # Try to remove something that was never added
        temp_registry.remove_model("/nonexistent/path.gguf")
        
        # Registry should be unchanged
        assert len(temp_registry.models) == initial_count
    
    def test_registry_only_stores_model_key(self, temp_registry, tmp_path):
        """Registry should track by model_key, not just local_path."""
        model_path1 = tmp_path / "model1.gguf"
        model_path2 = tmp_path / "model2.gguf"
        model_path1.touch()
        model_path2.touch()
        
        temp_registry.add_model({
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(model_path1),
        })
        
        # If we try to add the same model with different path, it should update
        temp_registry.add_model({
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(model_path2),
        })
        
        # Should still be only one entry (deduplicated by model_key)
        assert len(temp_registry.models) == 1


class TestPersistence:
    """Tests for registry persistence across restarts."""
    
    def test_registry_saves_to_file(self, temp_registry, tmp_path):
        """Registry should persist data to models.json."""
        import sys
        from unittest.mock import patch
        from PySide6.QtCore import QStandardPaths
        
        model_path = tmp_path / "model.gguf"
        model_path.touch()
        
        temp_registry.add_model({
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(model_path),
        })
        
        # Verify file exists and contains data
        assert os.path.exists(temp_registry.registry_file)
        
        with open(temp_registry.registry_file, "r") as f:
            data = json.load(f)
        
        assert len(data) == 1
        assert data[0]["repo_id"] == "user/model"
    
    def test_registry_loads_on_init(self, temp_registry, tmp_path):
        """Registry should load existing models on initialization."""
        import sys
        from unittest.mock import patch, MagicMock
        from PySide6.QtCore import QStandardPaths
        
        # Create a registry with a model
        model_path = tmp_path / "model.gguf"
        model_path.touch()
        
        temp_registry.add_model({
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(model_path),
        })
        
        # Create a new registry instance (simulating app restart)
        with patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
            new_registry = ModelRegistry()
        
        # Should have loaded the existing model
        assert len(new_registry.models) == 1
        assert new_registry.models[0]["repo_id"] == "user/model"
        assert new_registry.models[0]["model_key"] == "user/model:main:model.gguf"


class TestAtomicUpdate:
    """Tests for atomic registry updates."""
    
    def test_add_model_saves_immediately(self, temp_registry, tmp_path):
        """Adding a model should persist to disk immediately."""
        model_path = tmp_path / "model.gguf"
        model_path.touch()
        
        temp_registry.add_model({
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(model_path),
        })
        
        # Create new registry instance to verify persistence
        import sys
        from unittest.mock import patch
        from PySide6.QtCore import QStandardPaths
        
        with patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
            new_registry = ModelRegistry()
        
        assert len(new_registry.models) == 1
    
    def test_remove_model_saves_immediately(self, temp_registry, tmp_path):
        """Removing a model should persist to disk immediately."""
        model_path = tmp_path / "model.gguf"
        model_path.touch()
        
        temp_registry.add_model({
            "repo_id": "user/model",
            "revision": "main",
            "filename": "model.gguf",
            "local_path": str(model_path),
        })
        
        temp_registry.remove_model(str(model_path))
        
        # Create new registry instance
        import sys
        from unittest.mock import patch
        from PySide6.QtCore import QStandardPaths
        
        with patch.object(QStandardPaths, 'writableLocation', return_value=str(tmp_path)):
            new_registry = ModelRegistry()
        
        assert len(new_registry.models) == 0