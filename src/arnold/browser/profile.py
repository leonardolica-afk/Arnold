from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional


class IsolatedBrowserProfile:
    def __init__(self, name: str = "default-profile") -> None:
        self.name = name
        self.temp_dir: Optional[tempfile.TemporaryDirectory] = None
        self.path: Optional[Path] = None

    def __enter__(self) -> Path:
        self.temp_dir = tempfile.TemporaryDirectory(prefix=f"arnold-{self.name}-")
        self.path = Path(self.temp_dir.name)
        return self.path

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self.temp_dir:
            try:
                self.temp_dir.cleanup()
            except Exception:
                pass
