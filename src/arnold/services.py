"""Composition root: builds every long-lived service exactly once.

Pages receive this object and talk to services; services never import UI.
Ownership:
    config / credentials / brain      core settings, secrets, identity
    conversations / tasks / chat      chat state and the Chat<->Browser bridge
    registry / downloads / hub        model library, download pipeline, discovery
    runtime                           local llama-server (System 2, local)
    browser                           browser worker (automation)
    decision                          Laya decision server (System 1)
    voice / speech                    voice worker (Whisper + Kokoro), speaker, mic; speech director
"""
from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from .core.background import run_in_background
from .core.config import ConfigStore, migrate_legacy_qsettings
from .core.conversations import ConversationStore
from .core.credentials import CredentialStore
from .core.hardware import HardwareInfo, probe
from .core.identity import Brain
from .core.memory import MemoryStore
from .core.paths import data_dir_is_default
from .core.tasks import TaskStore
from .models.downloads import DownloadManager
from .models.hub_client import HubClient
from .models.registry import ModelRegistry, scan_hf_cache
from .models.runtime import LlamaServer, resolve_server

log = logging.getLogger(__name__)


class Services(QObject):
    hardware_changed = Signal()
    library_scan_finished = Signal(int)   # number of newly registered files
    local_model_changed = Signal()

    def __init__(self, parent: Optional[QObject] = None, credentials: Optional[CredentialStore] = None) -> None:
        super().__init__(parent)
        self.config = ConfigStore()
        self.credentials = credentials or CredentialStore()
        self.brain = Brain()
        self.conversations = ConversationStore()
        self.tasks = TaskStore(parent=self)
        self.memory = MemoryStore()        # .Brain/arnold.db: append-only event log + reviewed memories
        self.tasks.changed.connect(self._record_task)
        self.registry = ModelRegistry(parent=self)
        self.downloads = DownloadManager(self.registry, cache_dir=self.config.get("downloads.cache_dir", ""),
                                         verify_sha256=bool(self.config.get("downloads.verify_sha256", True)),
                                         parent=self)
        self.hub = HubClient(self)
        self.runtime = LlamaServer(self)
        self.hardware: Optional[HardwareInfo] = None
        self._pending_load: Optional[str] = None
        self._shut_down = False
        self.runtime.stopped.connect(self._on_runtime_stopped)
        self.config.subscribe(self._on_config_changed)
        from .chat import ChatSession  # after the stores exist

        from .voice.service import VoiceService

        self.voice = VoiceService(self.config, self)      # speech in/out (local worker process)
        self.chat = ChatSession(self, self)
        from .browser.controller import BrowserController
        from .decision.runtime import DecisionRuntime
        from .voice.director import SpeechDirector

        self.decision = DecisionRuntime(self.config, self)
        self.browser = BrowserController(self, self)
        self.speech = SpeechDirector(self, self)          # one conversation across text and voice
        self._greet_pending = False
        self._greet_timer = QTimer(self)
        self._greet_timer.setSingleShot(True)
        self._greet_timer.timeout.connect(lambda: self._try_greet(force=True))
        self.runtime.state_changed.connect(lambda _s: self._try_greet())
        self.voice.state_changed.connect(lambda _s: self._try_greet())

    # -- startup --------------------------------------------------------------
    def start(self, scan_cache: bool = True, migrate_legacy: Optional[bool] = None) -> list[str]:
        if migrate_legacy is None:
            migrate_legacy = data_dir_is_default()
        notes = migrate_legacy_qsettings(self.config, self.credentials) if migrate_legacy else []
        try:
            result = self.memory.import_existing(self.conversations, self.tasks)
            if not result["skipped"]:
                notes.append(f"Memory: imported {result['events']} events from {result['conversations']} conversations")
        except Exception:  # noqa: BLE001 - the app works without the import; it is retried next start
            log.exception("memory import failed")
        run_in_background(probe, self._on_hardware, lambda err: log.warning("hardware probe failed: %s", err))
        if scan_cache:
            self.rescan_library()
        if self.config.get("decision.enabled") and self.config.get("decision.autostart"):
            self.decision.start()
        if self.voice.enabled():
            self.voice.start()            # reports not_installed / no_models honestly when absent
        if self.config.get("general.autoload_model") and self.config.get("reasoning.mode") == "local":
            key = self.config.get("reasoning.local.model_key", "")
            entry = self.registry.get(key) if key else None
            if entry is not None and not entry.get("missing"):
                ok, message = self.load_local_model(key)
                notes.append(f"Loading the last local model: {message}" if ok else f"Model not loaded: {message}")
        return notes

    # -- greeting ----------------------------------------------------------------------
    def greet_when_ready(self) -> None:
        """Called once the window is usable: greet as soon as the model (and voice) can."""
        if not self.config.get("general.greet_on_start") or self._shut_down:
            return
        self._greet_pending = True
        self._greet_timer.start(15_000)       # never wait forever for a slow model or voice
        self._try_greet()

    def _try_greet(self, force: bool = False) -> None:
        if not self._greet_pending or self._shut_down:
            return
        if not force:
            if self.config.get("reasoning.mode") == "local" and self.runtime.state in ("starting", "loading"):
                return
            if self.voice.state == "starting":
                return
        self._greet_pending = False
        self._greet_timer.stop()
        self.chat.greet()

    def _record_task(self, task_id: str) -> None:
        """Tasks enter the event log when created and once more when final (deduplicated by the store)."""
        task = self.tasks.get(task_id)
        if task is None or self._shut_down:
            return
        try:
            self.memory.record_task(task)
        except Exception:  # noqa: BLE001 - memory problems never break task handling
            log.exception("could not record a task event")

    def _on_hardware(self, info: HardwareInfo) -> None:
        self.hardware = info
        self.hardware_changed.emit()

    def rescan_library(self) -> None:
        cache = self.config.get("downloads.cache_dir", "") or None
        run_in_background(lambda: scan_hf_cache(cache), self._on_scan,
                          lambda err: log.warning("cache scan failed: %s", err))

    def _on_scan(self, found: list) -> None:
        added = 0
        for item in found:
            if self.registry.by_path(item["path"]) or self.registry.find(item["repo_id"], item["revision"],
                                                                          item["filename"]):
                continue
            try:
                self.registry.add(path=item["path"], repo_id=item["repo_id"], revision=item["revision"],
                                  filename=item["filename"], size=item["size"], source="hf-cache",
                                  summary=item["summary"])
                added += 1
            except Exception as exc:  # noqa: BLE001
                log.info("not registering %s: %s", item["path"], exc)
        self.registry.refresh_presence()
        self.library_scan_finished.emit(added)

    def _on_config_changed(self, key: str) -> None:
        if key.startswith("downloads."):
            self.downloads.cache_dir = self.config.get("downloads.cache_dir", "")
            self.downloads.verify_sha256 = bool(self.config.get("downloads.verify_sha256", True))

    # -- local model ------------------------------------------------------------
    def load_local_model(self, key: str) -> tuple[bool, str]:
        entry = self.registry.get(key)
        if entry is None:
            return False, "That model is not in the library."
        if entry.get("missing"):
            return False, "The model file is missing on disk."
        self.config.set("reasoning.local.model_key", key)
        self.config.set("reasoning.mode", "local")
        rt = self.runtime
        if rt.model_key == key and rt.state in ("starting", "loading", "ready"):
            return True, "Already loaded."
        if rt.state in ("starting", "loading", "ready", "stopping"):
            self._pending_load = key
            if rt.state != "stopping":
                rt.stop()
            return True, "Switching models…"
        return self._start_runtime(entry)

    def _start_runtime(self, entry: dict) -> tuple[bool, str]:
        loc = self.config.get("reasoning.local", {})
        exe = resolve_server(loc.get("runtime_path", ""))
        ok = self.runtime.start(entry, exe, ctx_size=int(loc.get("ctx_size", 8192)),
                                gpu_layers=int(loc.get("gpu_layers", -1)), threads=int(loc.get("threads", 0)))
        self.local_model_changed.emit()
        return ok, ("Loading…" if ok else self.runtime.error)

    def unload_local_model(self) -> None:
        self._pending_load = None
        self.runtime.stop()

    def _on_runtime_stopped(self) -> None:
        key, self._pending_load = self._pending_load, None
        if key:
            entry = self.registry.get(key)
            if entry is not None:
                self._start_runtime(entry)
        self.local_model_changed.emit()

    # -- shutdown ---------------------------------------------------------------
    def shutdown(self) -> None:
        """Stop every owned child process. Idempotent (window close and app exit both call it)."""
        if self._shut_down:
            return
        self._shut_down = True
        log.info("shutting down services")
        self._greet_pending = False
        self._greet_timer.stop()
        self.chat.stop()
        self.voice.shutdown()
        self.browser.shutdown()
        self.decision.shutdown()
        self.downloads.shutdown()
        self.hub.shutdown()
        self._pending_load = None
        self.runtime.shutdown()
        self.memory.close()
