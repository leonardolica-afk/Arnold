"""Download tracking for the Model Library Downloads tab.

Lifecycle states:
- idle: Job created but not yet started
- starting: Helper process launched
- downloading: Active download in progress
- complete: Successfully downloaded
- failed: Download failed
- cancelled: User cancelled the download
"""
from __future__ import annotations
import uuid
from typing import Optional
from PySide6.QtCore import QObject, Signal, QMutex


class DownloadJob(QObject):
    """Represents a single download job."""
    
    state_changed = Signal(str)  # New state
    progress_changed = Signal(int)  # Percentage (0-100)
    bytes_changed = Signal(int, int)  # (bytes_downloaded, total_bytes)
    
    # Terminal states that stop progress tracking
    TERMINAL_STATES = ("complete", "failed", "cancelled")
    
    def __init__(
        self,
        repo_id: str,
        revision: str,
        filename: str,
        size: Optional[int] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        # Unique job ID for this specific download attempt
        self.job_id = str(uuid.uuid4())[:8]
        self.repo_id = repo_id
        self.revision = revision
        self.filename = filename
        self.size = size
        self._state = "idle"
        self.bytes_downloaded = 0
        self.local_path: Optional[str] = None
        self.error: Optional[str] = None
        self.error_kind: Optional[str] = None
        self._cancelled = False
        self._mutex = QMutex()
    
    @property
    def state(self) -> str:
        return self._state
    
    @state.setter
    def state(self, value: str) -> None:
        if value != self._state:
            self._state = value
            self.state_changed.emit(value)
    
    def is_active(self) -> bool:
        """Check if job is in an active (non-terminal) state."""
        return self._state not in self.TERMINAL_STATES
    
    def is_cancelled(self) -> bool:
        return self._cancelled
    
    def mark_cancelled(self) -> None:
        """Mark this job as cancelled (for ignoring late events)."""
        self._cancelled = True


class DownloadTracker(QObject):
    """Tracks all download jobs for the Downloads tab.
    
    Job identity is based on (repo_id, revision, filename). Retry creates
    a fresh job with a new job_id but same target artifact.
    """
    
    job_added = Signal(DownloadJob)
    job_removed = Signal(str)  # Job ID
    active_count_changed = Signal(int)
    
    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._jobs: dict[str, DownloadJob] = {}
        self._mutex = QMutex()
        self._active_count = 0
        self._max_active = 1  # Allow one active download at a time
    
    def add_job(
        self,
        repo_id: str,
        revision: str,
        filename: str,
        size: Optional[int] = None,
    ) -> DownloadJob:
        """Add a new download job.
        
        Returns existing job if one exists for the same artifact,
        otherwise creates a new one with a unique job_id.
        """
        job_id = f"{repo_id}:{revision}:{filename}"
        
        self._mutex.lock()
        if job_id in self._jobs:
            existing = self._jobs[job_id]
            self._mutex.unlock()
            return existing
        
        job = DownloadJob(repo_id, revision, filename, size)
        self._jobs[job_id] = job
        self._active_count += 1
        self._mutex.unlock()
        
        job.state_changed.connect(self._on_job_state_changed)
        self.job_added.emit(job)
        self.active_count_changed.emit(self._active_count)
        return job
    
    def create_retry_job(
        self,
        repo_id: str,
        revision: str,
        filename: str,
        size: Optional[int] = None,
    ) -> DownloadJob:
        """Create a fresh job for retrying a failed/cancelled download.
        
        Always creates a new job with a unique job_id, even if one exists.
        Use this when user clicks retry on a failed job.
        """
        job_id = f"{repo_id}:{revision}:{filename}"
        
        # Remove existing job if present
        self._mutex.lock()
        if job_id in self._jobs:
            old_job = self._jobs[job_id]
            if old_job.state not in ("complete",):
                # Don't count terminal jobs in active count
                self._active_count -= 1
            del self._jobs[job_id]
        self._mutex.unlock()
        
        # Create new job with fresh job_id
        job = DownloadJob(repo_id, revision, filename, size)
        
        self._mutex.lock()
        self._jobs[job_id] = job
        self._active_count += 1
        self._mutex.unlock()
        
        job.state_changed.connect(self._on_job_state_changed)
        self.job_added.emit(job)
        self.active_count_changed.emit(self._active_count)
        return job
    
    def get_job(self, repo_id: str, revision: str, filename: str) -> Optional[DownloadJob]:
        """Get an existing job by its identity."""
        job_id = f"{repo_id}:{revision}:{filename}"
        self._mutex.lock()
        job = self._jobs.get(job_id)
        self._mutex.unlock()
        return job
    
    def get_jobs(self) -> list[DownloadJob]:
        """Get all jobs currently tracked."""
        self._mutex.lock()
        jobs = list(self._jobs.values())
        self._mutex.unlock()
        return jobs
    
    def remove_job(self, job: DownloadJob) -> None:
        """Remove a completed/cancelled job."""
        job_id = f"{job.repo_id}:{job.revision}:{job.filename}"
        
        self._mutex.lock()
        if job_id in self._jobs:
            del self._jobs[job_id]
            if job.is_active():
                self._active_count -= 1
        self._mutex.unlock()
        
        self.job_removed.emit(job_id)
        self.active_count_changed.emit(self._active_count)
    
    def _on_job_state_changed(self, state: str) -> None:
        """Handle job state changes."""
        if state in ("downloading", "starting"):
            pass  # Already counted in add_job
        elif state in ("cancelled", "failed", "complete"):
            if self._active_count > 0:
                self._active_count -= 1
        self.active_count_changed.emit(self._active_count)
    
    def get_all_jobs(self) -> list[DownloadJob]:
        """Get all jobs."""
        self._mutex.lock()
        jobs = list(self._jobs.values())
        self._mutex.unlock()
        return jobs
    
    def get_active_jobs(self) -> list[DownloadJob]:
        """Get only active (non-terminal) jobs."""
        self._mutex.lock()
        jobs = [j for j in self._jobs.values() if j.is_active()]
        self._mutex.unlock()
        return jobs
    
    def get_active_count(self) -> int:
        """Get the number of active jobs."""
        return self._active_count
