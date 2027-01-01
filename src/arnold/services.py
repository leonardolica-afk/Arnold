"""Composition root: builds every long-lived service exactly once.

Pages receive this object and talk to services; services never import UI.
Ownership:
    config / credentials / brain      core settings, secrets, identity
    conversations / tasks / chat      chat state and the Chat<->Browser bridge
    registry / downloads / hub        model library, download pipeline, discovery
    runtime                           local llama-server (System 2, local)
    browser                           browser worker (automation)
    decision                          Laya decision server (System 1)
    cortex                            Conversational Cortex: a small fast chat model beside the runtime
    voice / speech                    voice worker (Whisper + Kokoro), speaker, mic; speech director
"""
from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from .core import about
from .core.background import run_in_background
from .core.config import ConfigStore, migrate_legacy_qsettings
from .core.conversations import ConversationStore
from .core.credentials import CredentialStore
from .core.effort import ThinkingEffort
from .core.governor import CORE, CORTEX, Governor
from .core.hardware import HardwareInfo, probe
from .core.identity import Brain
from .core.memory import MemoryStore
from .core.monitor import Sampler
from .core.projects import ProjectStore
from .core.vault import Vault
from .core.notices import ERROR, INFO, SUCCESS, TARGETS, WARNING, NoticeCenter, watch_network
from .core.paths import data_dir, data_dir_is_default
from .core.tasks import TaskStore
from .models import compat
from .models.downloads import DownloadManager
from .models.hub_client import HubClient
from .models.registry import ModelRegistry, scan_hf_cache
from .models.runtime import LlamaServer, resolve_server
from .record.library import Library
from .knowledge.gate import INFERRED, TOLD
from .knowledge.service import Knowledge

log = logging.getLogger(__name__)


class Services(QObject):
    hardware_changed = Signal()
    library_scan_finished = Signal(int)   # number of newly registered files
    local_model_changed = Signal()
    web_search_changed = Signal(bool)    # the header switch (session only: off at every start)

    def __init__(self, parent: Optional[QObject] = None, credentials: Optional[CredentialStore] = None) -> None:
        super().__init__(parent)
        self.config = ConfigStore()
        self.web_search = False                    # off at every start; never saved
        self.notices = NoticeCenter(self)         # the header bell (session only)
        self.credentials = credentials or CredentialStore()
        self.brain = Brain()
        self.conversations = ConversationStore()
        self.projects = ProjectStore()             # folders for conversations
        self.vault = Vault()                       # encrypted personal details (locked at start)
        self.tasks = TaskStore(parent=self)
        self.memory = MemoryStore(max_bytes=self._brain_cap())   # .Brain/arnold.db: event log + memories
        try:
            self.memory.note_version(about.VERSION)   # the brain remembers each version Arnold has run as
        except Exception:  # noqa: BLE001 - a store that cannot write still opens
            log.exception("could not note the version")
        self.record = Library(data_dir() / "record.db")          # Arnold Updates: its own development (opened when first asked)
        self.knowledge = Knowledge(self.config, self)            # the owner's vault of Markdown notes (opened by start())
        self.tasks.changed.connect(self._record_task)
        self.registry = ModelRegistry(parent=self)
        self.downloads = DownloadManager(self.registry, cache_dir=self.config.get("downloads.cache_dir", ""),
                                         verify_sha256=bool(self.config.get("downloads.verify_sha256", True)),
                                         parent=self)
        self.hub = HubClient(self)
        from .models.recommender import Recommender
        self.recommender = Recommender(self, self)    # three local models for this hardware
        from .models.recommender import Showcase
        self.showcase = Showcase(self, self)          # Recommended for this PC, by category
        from .voice.install import VoiceInstaller

        self.voice_installer = VoiceInstaller(self.config, self)   # Voice Engine models from Models
        self.runtime = LlamaServer(self)
        self.governor = Governor(self.config, parent=self)      # how much of the computer the models may take
        self.effort = ThinkingEffort(self.config, lambda: self.config.measured_speed(self.runtime.model_key), self)   # how long a model may think
        self.monitor = Sampler(parent=self)                     # looks at the hardware while somebody watches
        self.hardware: Optional[HardwareInfo] = None
        self._pending_load: Optional[str] = None
        self._shut_down = False
        self.runtime.stopped.connect(self._on_runtime_stopped)
        from .cortex.runtime import CortexRuntime

        self.cortex = CortexRuntime(self.config, self.registry, parent=self,     # before the chat: it routes turns
                                    governor=self.governor)
        self.cortex.follow(self.runtime)          # after the reasoning model loads; off the GPU while one loads
        self._govern(self.runtime, CORE)
        self._govern(self.cortex.server, CORTEX)
        from .past.meaning import Meaning

        self.meaning = Meaning(self, self)        # finds what means the same (a small search model on the processor)
        self.config.subscribe(self._on_config_changed)
        from .chat import ChatSession  # after the stores exist

        from .voice.service import VoiceService

        self.voice = VoiceService(self.config, self)      # speech in/out (local worker process)
        self.chat = ChatSession(self, self)
        from .models.bench import QuickBench
        self.bench = QuickBench(self, self)               # "Benchmark model": user-triggered quick check
        from .core.selfwatch import SelfTest, SelfWatch
        self.selfwatch = SelfWatch(self, self)            # every reply measured, judged and kept; problems told at once
        self.selftest = SelfTest(self, self)              # the same small requests on order, to compare
        self.chat.about_performance = self.selfwatch.command
        from .core.placer import Placer
        self.placer = Placer(self, self)                  # puts the big model back on the card when nobody waits
        self.placer.settled.connect(self.chat.model_is_back)
        from .knowledge.own import OwnNotes
        self.own_notes = OwnNotes(self.config, self.memory, self.knowledge, self)      # what it knows, as notes of its own in the vault
        from .past.keeper import Keeper
        self.keeper = Keeper(self, self)                  # goes over finished chats while nobody is there
        from .browser.controller import BrowserController
        from .decision.runtime import DecisionRuntime
        from .voice.director import SpeechDirector

        self.decision = DecisionRuntime(self.config, self)
        self.browser = BrowserController(self, self)
        self.speech = SpeechDirector(self, self)          # one conversation across text and voice
        from .core.turn_route import RouteWatcher

        self.route = RouteWatcher(self.chat, self.speech, parent=self)   # each turn's route (the Overview draws it)
        from .core.mind import MindWatcher

        self.mind = MindWatcher(self.chat, self.speech, self.model_said, parent=self)  # how each reply came about (Home draws it)
        from .core.evidence import Evidence

        self.evidence = Evidence(self, self)              # ... and what is kept of it on the disk, for mending Arnold
        self._greet_pending = False
        self._greet_timer = QTimer(self)
        self._greet_timer.setSingleShot(True)
        self._greet_timer.timeout.connect(lambda: self._try_greet(force=True))
        self.runtime.state_changed.connect(lambda _s: self._try_greet())
        self.voice.state_changed.connect(lambda _s: self._try_greet())
        self._notified_jobs: set[str] = set()
        self._wire_notices()

    # -- notifications -------------------------------------------------------------------
    def _wire_notices(self) -> None:
        n = self.notices
        self.runtime.ready.connect(lambda: n.post(SUCCESS, "model", f"Model ready: {self._model_name()}"))
        self.runtime.failed.connect(lambda msg: n.post(ERROR, "model", "The local model stopped", msg,
                                                       target=TARGETS["model"]))
        self.downloads.job_changed.connect(self._notice_download)
        self.speech.voice_error.connect(lambda msg: n.post(WARNING, "voice", "Voice problem", msg,
                                                           target=TARGETS["voice"]))
        self.voice.request_failed.connect(lambda _rid, msg: n.post(WARNING, "voice", "A voice request failed", msg,
                                                                   target=TARGETS["voice"]))
        self.voice.state_changed.connect(
            lambda state: n.post(ERROR, "voice", "The voice engine is off or not ready", self.voice.describe(),
                                 target=TARGETS["voice_models"]) if state == "failed" else None)
        self.tasks.changed.connect(self._notice_task)
        self.chat.message_added.connect(self._notice_chat)
        self.chat.memory_learned.connect(self._notice_memory)
        self.keeper.kept.connect(self._notice_kept)
        self.own_notes.took.connect(self._notice_own)
        self.keeper.lasting.connect(lambda fact, chat: self._suggest_notes([fact], INFERRED, chat))
        self.chat.busy_changed.connect(lambda busy: None if busy else self.meaning.soon())
        self.knowledge.changed.connect(lambda _changes: self.meaning.soon())
        self.chat.desk.finished.connect(self._notice_visual)
        self.chat.desk.gave_up.connect(lambda _c, _m, reason: n.post(WARNING, "visual", "A visual could not be made", reason))
        self.decision.state_changed.connect(
            lambda state: n.post(ERROR, "decision", "Decision model failed", self.decision.error,
                                 target=TARGETS["decision"])
            if state == "failed" else None)

    def start_network_watch(self) -> bool:
        return watch_network(self.notices)

    def _model_name(self) -> str:
        from .models.registry import display_name
        return display_name(self.runtime.model) if self.runtime.model else "local model"

    def _notice_download(self, job_id: str) -> None:
        from .models.downloads import CANCELLED, COMPLETED, FAILED
        job = self.downloads.job(job_id)
        if job is None or job.state not in (COMPLETED, FAILED, CANCELLED):
            return
        mark = f"{job_id}:{job.state}:{job.attempts}"
        if mark in self._notified_jobs:
            return
        self._notified_jobs.add(mark)
        if job.state == COMPLETED:
            self.meaning.start()                  # (if this was its model)
            self.notices.post(SUCCESS, "download", f"Download finished: {job.filename}", job.repo_id)
        elif job.state == FAILED:
            self.notices.post(ERROR, "download", f"Download failed: {job.filename}", job.error or job.detail,
                              target=TARGETS["download"])
        else:
            self.notices.post(INFO, "download", f"Download cancelled: {job.filename}")

    def _notice_task(self, task_id: str) -> None:
        task = self.tasks.get(task_id)
        if task and task.get("status") == "failed" and task_id not in self._notified_jobs:
            self._notified_jobs.add(task_id)
            self.notices.post(ERROR, "browser", "Browser task failed",
                              f"{task.get('goal', '')[:120]}\n{task.get('error', '')}".strip(),
                              target=TARGETS["browser"])

    def _notice_memory(self, changes: list) -> None:
        """ "Memory updated": what a message taught Arnold (core.learn), one notice per message."""
        words = {"added": "Remembered", "replaced": "Rule updated", "forgot": "Forgot"}
        lines = [f"{'Corrected' if c.get('old') else words.get(c['action'], 'Remembered')}: {c['text']}" for c in changes]
        self.notices.post(SUCCESS, "memory", "Memory updated", "\n".join(lines)[:600], target=TARGETS["memory"])
        facts = [c["text"] for c in changes if c.get("action") in ("added", "replaced") and c.get("kind") == "semantic"]
        self._suggest_notes(facts, TOLD, self.chat.conversation.id)

    def _notice_kept(self, facts: int, chats: int) -> None:
        if facts:
            self.notices.post(INFO, "memory", "Arnold went over your chats", f"{facts} new {'memory' if facts == 1 else 'memories'} from what you said in {chats} {'chat' if chats == 1 else 'chats'}. "
                              "Look at them on the Memory page; Forget takes one back.", target=TARGETS["memory"])

    def _notice_own(self, added: int, changed: int, gone: int) -> None:
        """The owner changed something in Arnold's notes: what became of it, so that nothing is forgotten unseen."""
        words = [f"{n} {what}" for n, what in ((added, "learned"), (changed, "changed"), (gone, "forgotten")) if n]
        self.notices.post(INFO, "memory", "Arnold read its notes", f"You changed them, so its memory followed: {', '.join(words)}.", target=TARGETS["memory"])

    def _suggest_notes(self, facts: list, how: str, source: str) -> None:
        self.knowledge.consider_later(facts, how, source, lambda n: self.notices.post(
            INFO, "knowledge", "A suggestion for your notes" if n == 1 else f"{n} suggestions for your notes",
            "Arnold learned something your notes do not say. It writes nothing until you accept it.", target=TARGETS["knowledge"]))

    def _notice_chat(self, message: dict) -> None:
        if message.get("role") == "notice" and message.get("status") == "error":
            self.notices.post(WARNING, "chat", "Arnold could not answer", message.get("content", ""),
                              target=TARGETS["reasoning"])

    def _notice_visual(self, conversation_id: str, message_id: str, visual_id: str, title: str, asked: bool) -> None:
        """Something made in the background is ready: the bell opens it, in whichever conversation it is."""
        self.notices.post(SUCCESS, "visual", f"Ready: {title}" if title else "A visual is ready", "You asked for it." if asked else
                          "Arnold prepared it while nobody was waiting.",
                          target={"page": "home", "visual": [conversation_id, message_id, visual_id], "asked": asked, "action": "Open it"})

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
        self.knowledge.start()
        run_in_background(probe, self._on_hardware, lambda err: log.warning("hardware probe failed: %s", err))
        if data_dir_is_default():             # (a test's stand-in server lists no devices)
            self.governor.learn(resolve_server(self.config.get("reasoning.local.runtime_path", "")))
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
        if self.config.get("cortex.enabled", True) and self.runtime.state not in ("starting", "loading"):
            self.cortex.start()           # else once the reasoning model is loaded (CortexRuntime.follow)
        self.meaning.start()
        self.keeper.start()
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
            here, ident = self.chat.conversation, task.get("conversation_id", "")
            conv = here if ident == here.id else self.conversations.load(ident) if ident else None
            if conv is not None and conv.private:
                return                            # off the record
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

    def _brain_cap(self) -> int:
        """The brain's cap in bytes, from Settings (at least 1 GB; 10 GB by default)."""
        try:
            gb = float(self.config.get("memory.brain_max_gb", 10))
        except (TypeError, ValueError):
            gb = 10.0
        return int(max(1.0, gb) * 1024 ** 3)

    def _on_config_changed(self, key: str) -> None:
        if key == "memory.brain_max_gb":
            self.memory.max_bytes = self._brain_cap()
            self.memory.fit()                     # a lower cap forgets at once
        if key in ("memory.meaning", "memory.meaning_model", "memory.meaning_device", "memory.recall"):
            self.meaning.follow(key)
        if key == "cortex.enabled":
            if self.config.get("cortex.enabled", True):
                self.cortex.start()
            else:
                self.cortex.stop()
        elif key in ("cortex.model", "cortex.device", "cortex.threads", "cortex.ctx_size"):
            self.cortex.restart()
        if key.startswith("downloads."):
            self.downloads.cache_dir = self.config.get("downloads.cache_dir", "")
            self.downloads.verify_sha256 = bool(self.config.get("downloads.verify_sha256", True))

    # -- the performance dial ---------------------------------------------------
    def _govern(self, server: LlamaServer, role: str) -> None:
        """Keep a model's process inside the dial's limits for as long as it runs."""
        held = {"pid": 0}

        def follow(state: str) -> None:
            if state in ("starting", "loading", "ready"):
                if server.pid and (server.pid != held["pid"] or state == "ready"):   # its GPU limit needs a loaded model
                    held["pid"] = server.pid
                    self.governor.adopt(server.pid, role)
            elif state in ("stopped", "failed"):
                self.governor.release(held["pid"])
                held["pid"] = 0

        server.state_changed.connect(follow)

    def process_owners(self) -> list[tuple[int, str, str]]:
        """(process id, part, name) of every helper Arnold started, for the hardware panel."""
        from .models.registry import display_name

        def pid(thing) -> int:
            proc = getattr(thing, "_proc", None)
            return int(getattr(proc, "pid", 0) or 0) if proc is not None else 0

        return [(self.runtime.pid, "core", display_name(self.runtime.model) if self.runtime.model else "Big model"),
                (self.cortex.server.pid, "cortex",
                 display_name(self.cortex.model) if self.cortex.model else "Small model"),
                (pid(self.voice), "voice", "Voice"), (pid(self.decision), "decision", "Laya"),
                (pid(self.browser), "browser", "Browser")]

    def model_said(self, who: str) -> str:
        """The name of the model that is being asked ("core" or the Cortex), short enough for a label."""
        import re

        from .models.registry import display_name

        profile = self.config.active_api_profile() if who == "core" and self.config.get("reasoning.mode") == "api" else None
        model = self.cortex.model if who != "core" else self.runtime.model
        name = str((profile or {}).get("model") or "") if profile else display_name(model) if model else ""
        name = re.sub(r"[-_.](?:i\d[-_.])?(?:I?Q\d\w*|B?F(?:16|32)|imatrix)\b.*$", "", name.rsplit("/", 1)[-1], flags=re.I)
        return " ".join(re.sub(r"[-_]+", " ", name).split())[:28]

    # -- local model ------------------------------------------------------------
    def load_local_model(self, key: str) -> tuple[bool, str]:
        entry = self.registry.get(key)
        if entry is None:
            return False, "That model is not in the library."
        if entry.get("missing"):
            return False, "The model file is missing on disk."
        if not compat.runs_alone(entry):            # llama-server would only end with "code 1"
            return False, "That is a search model; it cannot talk. It has its own part in the Overview." if compat.searches(entry) else compat.assess(str(entry.get("architecture")), None)[1]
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
        layers, threads = int(loc.get("gpu_layers", -1)), int(loc.get("threads", 0))
        ok = self.runtime.start(entry, exe, ctx_size=int(loc.get("ctx_size", 8192)), gpu_layers=layers, threads=threads,
                                extra=self.governor.server_args(CORE, exe or "", layers, threads))
        self.local_model_changed.emit()
        return ok, ("Loading…" if ok else self.runtime.error)

    def unload_local_model(self) -> None:
        self._pending_load = None
        self.runtime.stop()

    def reload_local_model(self) -> None:
        """Load the running model again: how much of it goes on the graphics card is worked out from what is free now."""
        if self.runtime.model_key:
            self._pending_load = self.runtime.model_key
            self.runtime.stop()

    def card_is_overfull(self) -> bool:
        """Is the graphics card so full that Windows moves memory in and out all the time? (blocking: not on the GUI thread)"""
        from .core import governor, monitor

        reader = monitor.Reader()
        try:
            shot = reader.read()
        finally:
            reader.close()
        spilled = sum(p.shared_mb for p in shot.procs if p.pid == self.runtime.pid)
        return shot.gpu is not None and governor.overfull(shot.gpu.free_mb, spilled)

    def _on_runtime_stopped(self) -> None:
        if self._pending_load:                  # the next model, once the last one's graphics memory is really free
            self.governor.when_settled(self._load_pending)
        self.local_model_changed.emit()

    def _load_pending(self) -> None:
        key, self._pending_load = self._pending_load, None
        entry = self.registry.get(key) if key else None
        if entry is not None and not self._shut_down and self.runtime.state in ("stopped", "failed"):
            self._start_runtime(entry)

    # -- shutdown ---------------------------------------------------------------
    def set_web_search(self, on: bool) -> None:
        """The header switch: may local and API models look things up on the web this session?"""
        on = bool(on)
        if on != self.web_search:
            self.web_search = on
            self.web_search_changed.emit(on)

    def shutdown(self) -> None:
        """Stop every owned child process. Idempotent (window close and app exit both call it)."""
        if self._shut_down:
            return
        self._shut_down = True
        log.info("shutting down services")
        self._greet_pending = False
        self._greet_timer.stop()
        self.selftest.stop()
        self.placer.stop()
        self.keeper.stop()
        self.chat.stop()
        self.chat.desk.studio.drop()
        self.voice.shutdown()
        self.browser.shutdown()
        self.decision.shutdown()
        self.cortex.shutdown()
        self.meaning.shutdown()
        self.downloads.shutdown()
        self.hub.shutdown()
        self._pending_load = None
        self.evidence.close()
        self.monitor.shutdown()
        self.vault.lock()
        self.runtime.shutdown()
        self.record.close()
        self.own_notes.stop()
        self.knowledge.stop()
        self.memory.close()
