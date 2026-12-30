"""The one authoritative model-download pipeline.

``DownloadManager`` owns every download job. A job is identified by the exact
artifact (repository + commit revision + file name), so the same file can
never be downloaded twice at once. Jobs run one at a time in a helper process
(``hub_cli.py download``) that reports structured JSON events; nothing parses
terminal progress bars.

Lifecycle: queued -> running -> verifying -> completed
                         \\-> failed (kind + message) / cancelled
A failed or cancelled job can be retried. Cancelling kills the helper and
removes only the partial temporary file *that job* created; the shared
Hugging Face cache (other files, other revisions) is never touched.

Note on resume: huggingface_hub 2.x downloads into a per-process temporary
file, so a cancelled transfer cannot be resumed by a new process; a retry
starts the transfer again (transient network errors are still retried and
resumed *within* one attempt by the library itself).
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Signal

from ..core.childproc import JsonLineProcess
from ..core.qtlife import retire
from .hub import KIND_CANCELLED, KIND_INTERNAL
from .hub_client import HUB_ENV, helper_argv
from .registry import ModelRegistry, default_hf_cache

log = logging.getLogger(__name__)

QUEUED, RUNNING, VERIFYING, COMPLETED, FAILED, CANCELLED = (
    "queued", "running", "verifying", "completed", "failed", "cancelled")
ACTIVE_STATES = (QUEUED, RUNNING, VERIFYING)


@dataclass
class DownloadJob:
    repo_id: str
    revision: str
    filename: str
    expected_size: Optional[int] = None
    sha256: str = ""
    license: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    state: str = QUEUED
    downloaded: int = 0
    checked: int = 0
    rate: int = 0
    error_kind: str = ""
    error: str = ""
    detail: str = ""
    local_path: str = ""
    model_key: str = ""
    attempts: int = 0
    started_at: float = 0.0
    finished_at: float = 0.0

    @property
    def key(self) -> str:
        return f"{self.repo_id}@{self.revision}:{self.filename}"

    @property
    def active(self) -> bool:
        return self.state in ACTIVE_STATES

    @property
    def fraction(self) -> Optional[float]:
        total = self.expected_size
        if not total:
            return None
        if self.state == VERIFYING:
            return min(1.0, self.checked / total)
        return min(1.0, self.downloaded / total)

    @property
    def eta_seconds(self) -> Optional[float]:
        if self.state != RUNNING or not self.rate or not self.expected_size:
            return None
        return max(0.0, (self.expected_size - self.downloaded) / self.rate)


class DownloadManager(QObject):
    job_added = Signal(str)
    job_changed = Signal(str)
    job_completed = Signal(str, str)   # job id, registry key

    def __init__(self, registry: ModelRegistry, cache_dir: str = "", verify_sha256: bool = True,
                 parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.registry = registry
        self.cache_dir = cache_dir
        self.verify_sha256 = verify_sha256
        self._jobs: dict[str, DownloadJob] = {}
        self._order: list[str] = []
        self._proc: Optional[JsonLineProcess] = None
        self._running_id: Optional[str] = None

    # -- queries -------------------------------------------------------------
    def jobs(self) -> list[DownloadJob]:
        return [self._jobs[i] for i in self._order if i in self._jobs]

    def job(self, job_id: str) -> Optional[DownloadJob]:
        return self._jobs.get(job_id)

    def active_job_for(self, repo_id: str, revision: str, filename: str) -> Optional[DownloadJob]:
        key = f"{repo_id}@{revision}:{filename}"
        return next((j for j in self._jobs.values() if j.key == key and j.active), None)

    def has_active(self) -> bool:
        return any(j.active for j in self._jobs.values())

    # -- commands ------------------------------------------------------------
    def request(self, repo_id: str, revision: str, filename: str, expected_size: Optional[int] = None,
                sha256: str = "", license: str = "") -> tuple[Optional[str], str]:
        """Queue a download. Returns ``(job_id, message)``; never duplicates."""
        if len(revision or "") != 40:
            return None, "Downloads must be pinned to a commit revision; reopen the repository details."
        existing = self.registry.find(repo_id, revision, filename)
        if existing and not existing.get("missing"):
            return None, "This file is already in your library."
        active = self.active_job_for(repo_id, revision, filename)
        if active is not None:
            return active.id, "This file is already downloading."
        for job in self._jobs.values():  # reuse a finished job for the same artifact
            if job.key == f"{repo_id}@{revision}:{filename}":
                self._reset(job)
                self.job_changed.emit(job.id)
                self._pump()
                return job.id, "Download restarted."
        job = DownloadJob(repo_id, revision, filename, expected_size, sha256 or "", license or "")
        self._jobs[job.id] = job
        self._order.append(job.id)
        self.job_added.emit(job.id)
        self._pump()
        return job.id, "Download queued."

    def cancel(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if job is None or not job.active:
            return
        if job.id == self._running_id and self._proc is not None:
            proc = self._proc
            self._proc = None
            self._running_id = None
            window = (job.started_at - 2, time.time())
            # Clean up once the helper has really exited (its file handle is closed then).
            proc.exited.connect(lambda *_a, j=job, w=window: self._cleanup_partial(j, w))
            proc.kill(tree=False)
        self._finish(job, CANCELLED, KIND_CANCELLED, "Cancelled.")
        self._pump()

    def retry(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if job is None or job.active:
            return
        self._reset(job)
        self.job_changed.emit(job.id)
        self._pump()

    def remove(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if job is None or job.active:
            return
        self._jobs.pop(job_id, None)
        self._order = [i for i in self._order if i != job_id]
        self.job_changed.emit(job_id)

    def shutdown(self) -> None:
        for job in list(self._jobs.values()):
            if job.active:
                self.cancel(job.id)

    # -- internals -----------------------------------------------------------
    def _reset(self, job: DownloadJob) -> None:
        job.state = QUEUED
        job.downloaded = job.checked = job.rate = 0
        job.error_kind = job.error = job.detail = ""
        job.finished_at = 0.0

    def _pump(self) -> None:
        if self._proc is not None:
            return
        job = next((self._jobs[i] for i in self._order if i in self._jobs and self._jobs[i].state == QUEUED),
                   None)
        if job is None:
            return
        args = ["download", job.repo_id, job.revision, job.filename]
        if self.cache_dir:
            args += ["--cache-dir", self.cache_dir]
        if job.expected_size:
            args += ["--expect-size", str(job.expected_size)]
        if job.sha256 and self.verify_sha256:
            args += ["--expect-sha256", job.sha256]
        program, argv = helper_argv(*args)
        proc = JsonLineProcess(program, argv, HUB_ENV, parent=self)
        proc.event.connect(lambda payload, j=job, p=proc: self._on_event(j, p, payload))
        proc.exited.connect(lambda code, tail, j=job, p=proc: self._on_exit(j, p, code, tail))
        self._proc = proc
        self._running_id = job.id
        job.state = RUNNING
        job.attempts += 1
        job.started_at = time.time()
        self.job_changed.emit(job.id)
        proc.start()

    def _on_event(self, job: DownloadJob, proc: JsonLineProcess, payload: dict) -> None:
        if proc is not self._proc or not job.active:
            return  # stale event from a cancelled helper
        kind = payload.get("event")
        if kind == "start":
            if payload.get("total") and not job.expected_size:
                job.expected_size = int(payload["total"])
        elif kind == "progress":
            job.downloaded = int(payload.get("downloaded") or 0)
            if payload.get("total"):
                job.expected_size = job.expected_size or int(payload["total"])
            job.rate = int(payload.get("rate") or 0)
        elif kind == "verifying":
            job.state = VERIFYING
            job.downloaded = job.expected_size or job.downloaded
            job.checked = int(payload.get("checked") or 0)
        elif kind == "done":
            job.local_path = payload.get("local_path", "")
            job.downloaded = int(payload.get("size") or job.downloaded)
            try:
                entry = self.registry.add(path=job.local_path, repo_id=job.repo_id, revision=job.revision,
                                          filename=job.filename, size=payload.get("size"),
                                          sha256=payload.get("sha256", ""), verified=bool(payload.get("verified")),
                                          source="download", summary=payload.get("gguf"), license=job.license)
            except Exception as exc:  # noqa: BLE001 - reported to the user
                self._finish(job, FAILED, KIND_INTERNAL, f"Downloaded, but could not be registered: {exc}")
                return
            job.model_key = entry["key"]
            self._finish(job, COMPLETED)
            self.job_completed.emit(job.id, entry["key"])
            return
        elif kind == "error":
            self._finish(job, FAILED, payload.get("kind", KIND_INTERNAL), payload.get("message", "Failed."),
                         payload.get("detail", ""))
            return
        self.job_changed.emit(job.id)

    def _on_exit(self, job: DownloadJob, proc: JsonLineProcess, code: int, tail: str) -> None:
        if proc is self._proc:
            self._proc = None
            self._running_id = None
            # Exited without a final event. Only RUNNING/VERIFYING belong to this attempt: a job that
            # was already retried (QUEUED again) must not be failed by the old helper's exit.
            if job.state in (RUNNING, VERIFYING):
                self._finish(job, FAILED, KIND_INTERNAL, f"The download helper stopped unexpectedly (code {code}).",
                             tail[-800:])
        retire(proc)
        self._pump()

    def _finish(self, job: DownloadJob, state: str, kind: str = "", message: str = "", detail: str = "") -> None:
        job.state = state
        job.error_kind = kind if state != COMPLETED else ""
        job.error = message if state != COMPLETED else ""
        job.detail = detail
        job.rate = 0
        job.finished_at = time.time()
        self.job_changed.emit(job.id)

    def _cleanup_partial(self, job: DownloadJob, window: tuple[float, float]) -> None:
        """Delete the temporary file the cancelled attempt created (only that).

        huggingface_hub names it ``<sha256>.<random>.incomplete``; we delete
        files of that artifact *created* during the cancelled attempt, so a
        newer attempt's file or another program's download is never touched.
        """
        if not job.sha256:
            return
        owner, _, name = job.repo_id.partition("/")
        blobs = Path(self.cache_dir or default_hf_cache()) / f"models--{owner}--{name}" / "blobs"
        start, end = window
        for partial in blobs.glob(f"{job.sha256}.*.incomplete"):
            try:
                st = partial.stat()
                created = getattr(st, "st_birthtime", st.st_ctime)
                if start <= created <= end:
                    partial.unlink()
            except OSError:
                log.info("could not remove partial %s", partial.name)
