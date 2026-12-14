"""L2: Reproducible optional Laya setup and local checkpoint loading.

Provides:
- Explicit setup instructions and download command for 'convaiinnovations/laya-typed-decisions'
- Metadata (source, license, destination, expected size)
- Local checkpoint verification and loading support (no automatic downloads)
- Isolation from GUI dependencies
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional, Any

LAYA_CHECKPOINT_META = {
    "model_id": "convaiinnovations/laya-typed-decisions",
    "source": "https://huggingface.co/convaiinnovations/laya",
    "license": "Apache-2.0",
    "expected_files": [
        "model.safetensors",
        "config.json",
        "rl_agent_config.json",
        "rl_agent_api.py",
        "rl_common.py"
    ],
    "expected_size_mb": 850,
    "destination_dir": ".cache/laya/typed-decisions",
}


def get_laya_setup_instructions() -> str:
    """Return explicit setup and download commands for the pinned checkpoint."""
    return f"""
Laya Optional Setup (L2):
-------------------------
1. Install isolated dependencies (PyTorch, Transformers, Laya):
   .venv/Scripts/python.exe -m pip install torch transformers laya huggingface_hub safetensors

2. Download pinned checkpoint ({LAYA_CHECKPOINT_META['model_id']}) to local destination ({LAYA_CHECKPOINT_META['destination_dir']}):
   Source: {LAYA_CHECKPOINT_META['source']}
   License: {LAYA_CHECKPOINT_META['license']}
   Expected Size: ~{LAYA_CHECKPOINT_META['expected_size_mb']} MB
   
   Command using huggingface-cli or Python:
   .venv/Scripts/python.exe -c "from huggingface_hub import snapshot_download; snapshot_download(repo_id='convaiinnovations/laya', allow_patterns=['model.safetensors', 'config.json', 'rl_agent_config.json', 'rl_agent_api.py', 'rl_common.py'], local_dir='{LAYA_CHECKPOINT_META['destination_dir']}')"
"""


class LayaLocalLoader:
    """Loads the prepared Laya checkpoint from local files without automatic downloads."""

    def __init__(self, local_dir: Optional[str | Path] = None) -> None:
        self.local_dir = Path(local_dir or LAYA_CHECKPOINT_META["destination_dir"])

    def verify_local_checkpoint(self) -> tuple[bool, list[str]]:
        """Verify all expected checkpoint files exist locally."""
        missing = []
        if not self.local_dir.exists():
            return False, [f"Directory not found: {self.local_dir}"]

        for filename in LAYA_CHECKPOINT_META["expected_files"]:
            file_path = self.local_dir / filename
            if not file_path.exists():
                missing.append(filename)

        return len(missing) == 0, missing

    def load_local_agent(self) -> Any:
        """Load the agent strictly from local files. Raises FileNotFoundError if missing."""
        ok, missing = self.verify_local_checkpoint()
        if not ok:
            raise FileNotFoundError(
                f"Local Laya checkpoint incomplete in {self.local_dir}. Missing files: {missing}. "
                "Run setup instructions before attempting local load."
            )

        # Import laya locally only when requested
        import laya
        # Load directly from local directory
        return laya.Agent(str(self.local_dir))
