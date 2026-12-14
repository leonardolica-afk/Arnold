import json
import os
from PySide6.QtCore import QObject, Signal, QStandardPaths


class ModelRegistry(QObject):
    """Persistent registry of downloaded and imported models."""
    registry_changed = Signal()
    
    # Status constants for model state
    STATUS_AVAILABLE = "available"      # Model file exists on disk
    STATUS_MISSING = "missing"          # Model file no longer exists
    STATUS_LOADED = "loaded"            # Model is currently loaded in the runtime
    
    def __init__(self, parent=None):
        super().__init__(parent)
        # Use Arnold-specific subfolder in AppData
        app_data = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
        self.data_dir = os.path.join(app_data, "Arnold")
        if not os.path.exists(self.data_dir):
            os.makedirs(self.data_dir, exist_ok=True)
        
        self.registry_file = os.path.join(self.data_dir, "models.json")
        self.models = self._load()
    
    def _load(self) -> list[dict]:
        if os.path.exists(self.registry_file):
            try:
                with open(self.registry_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        return data
            except Exception:
                pass
        return []
    
    def _save(self):
        try:
            with open(self.registry_file, "w", encoding="utf-8") as f:
                json.dump(self.models, f, indent=2)
            self.registry_changed.emit()
        except Exception as e:
            print(f"Error saving model registry: {e}")
    
    def _get_model_key(self, repo_id: str, revision: str, filename: str) -> str:
        """Generate a unique key for identifying a model."""
        return f"{repo_id}:{revision}:{filename}"
    
    def add_model(self, model_data: dict) -> None:
        """Add or update a model in the registry.
        
        Only adds models that have been verified as successfully downloaded.
        Uses repository + revision + filename as the unique identifier to prevent
        duplicate records on repeated completion events.
        """
        repo_id = model_data.get("repo_id", "")
        revision = model_data.get("revision", "main")
        filename = model_data.get("filename", "")
        local_path = model_data.get("local_path", "")
        
        if not local_path or not repo_id or not filename:
            return  # Cannot register without complete identification
        
        # Verify the file exists before adding
        if not os.path.isfile(local_path):
            return  # Don't add if file doesn't exist
        
        # Generate key from repository + revision + filename
        model_key = self._get_model_key(repo_id, revision, filename)
        
        # Avoid duplicates by model key (repo:revision:filename)
        self.models = [
            m for m in self.models 
            if self._get_model_key(
                m.get("repo_id", ""), 
                m.get("revision", "main"), 
                m.get("filename", "")
            ) != model_key
        ]
        
        # Add/update with status tracking
        model_entry = {
            **model_data,
            "model_key": model_key,
            "status": self.STATUS_AVAILABLE,  # File verified to exist
            "download_complete": True,
        }
        
        self.models.append(model_entry)
        self._save()
    
    def remove_model(self, local_path: str) -> None:
        """Remove a model from the registry.
        
        Does NOT delete the actual model file or Hugging Face cache.
        Only removes the registry entry.
        """
        self.models = [m for m in self.models if m.get("local_path") != local_path]
        self._save()
    
    def get_models(self) -> list[dict]:
        """Return all models currently in the registry.
        
        Updates status based on actual file availability on disk.
        Does NOT delete from registry if file is missing - marks as 'missing'.
        """
        valid_models = []
        changed = False
        for m in self.models:
            path = m.get("local_path", "")
            model_key = m.get("model_key", "")
            
            if path and os.path.exists(path):
                # File exists, mark as available
                m["status"] = self.STATUS_AVAILABLE
                valid_models.append(m)
            elif model_key:
                # Model was identified but file doesn't exist
                # Keep in registry with 'missing' status for UI feedback
                m["status"] = self.STATUS_MISSING
                valid_models.append(m)
                changed = True
            else:
                # Invalid entry
                changed = True
        
        if changed:
            self.models = valid_models
            self._save()
            
        return self.models
    
    def mark_loaded(self, local_path: str) -> None:
        """Mark a model as currently loaded in the runtime."""
        for m in self.models:
            if m.get("local_path") == local_path:
                m["status"] = self.STATUS_LOADED
                self._save()
                return
    
    def mark_unloaded(self, local_path: str) -> None:
        """Mark a model as no longer loaded."""
        for m in self.models:
            if m.get("local_path") == local_path:
                m["status"] = self.STATUS_AVAILABLE
                self._save()
                return
    
    def get_model_by_path(self, local_path: str) -> dict | None:
        """Get a model by its local path."""
        for m in self.models:
            if m.get("local_path") == local_path:
                return m
        return None
    
    def get_model_by_key(self, repo_id: str, revision: str, filename: str) -> dict | None:
        """Get a model by its repository + revision + filename key."""
        model_key = self._get_model_key(repo_id, revision, filename)
        for m in self.models:
            if m.get("model_key") == model_key:
                return m
        return None
