"""VoiceService: owns the voice worker process, the speaker and the microphone.

States (``state``)
    not_installed   runtimes/venv-voice is missing (scripts/setup_runtimes.py --voice)
    no_models       the pinned voice models are not on disk (same command)
    off             voice is disabled in Settings
    starting        the worker is loading the models
    ready           speech synthesis and/or recognition available (see ``tts``/``stt``)
    failed          see ``error``

Nothing is faked: when a part is unavailable the state says so and callers get an error.
The models run on the CPU in the worker; audio I/O is in this process so the eye can follow
the audio that actually reaches the speaker.
"""
from __future__ import annotations

import base64
import itertools
import logging
import os
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from ..core.childproc import JsonLineProcess
from ..core.paths import venv_python
from ..core.qtlife import retire
from . import models as M
from .capture import MicRecorder
from .playback import AudioPlayer, FakeOutput

log = logging.getLogger(__name__)

WORKER = Path(__file__).resolve().parent / "worker.py"
START_TIMEOUT_MS = 90_000


def worker_argv() -> tuple[str, list[str]]:
    """Program and arguments of the worker (tests replace this with a fake worker)."""
    return str(venv_python("venv-voice")), ["-I", str(WORKER)]


class VoiceService(QObject):
    state_changed = Signal(str)
    audio_ready = Signal(str, bytes)          # request id, int16 mono 24 kHz
    transcript_ready = Signal(str, dict)      # request id, {"text", "language", ...}
    request_failed = Signal(str, str)         # request id, message

    def __init__(self, config, parent: Optional[QObject] = None, output=None, recorder=None) -> None:
        super().__init__(parent)
        self.config = config
        self.state = ""
        self.error = ""
        self.info: dict = {}
        self.tts = False
        self.stt = False
        self._proc: Optional[JsonLineProcess] = None
        self._ids = itertools.count(1)
        self._log: list[str] = []
        if output is None and os.environ.get("ARNOLD_AUDIO_OUTPUT") == "fake":
            output = FakeOutput()          # silent, clock-driven (test-suite and headless captures)
        self.player = AudioPlayer(output, self, latency_ms=60.0)
        self.recorder = recorder if recorder is not None else MicRecorder(self)
        self._restart = False
        self._loaded: Optional[tuple[bool, bool]] = None   # (hearing, speech) asked of the running worker
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_timeout)
        self._apply_audio_settings()
        config.subscribe(self._on_config)
        self.refresh()

    # -- facts -------------------------------------------------------------------------------
    def installed(self) -> bool:
        program, _ = worker_argv()
        return Path(program).is_file()

    def stt_dir(self) -> Path:
        """The speech-recognition model folder: one chosen in Models (Voice Engine) or the pinned one."""
        chosen = str(self.config.get("voice.stt_dir", "") or "")
        if chosen and Path(chosen, "model.bin").is_file():
            return Path(chosen)
        return M.model_dir(M.WHISPER)

    def tts_dir(self) -> Path:
        chosen = str(self.config.get("voice.tts_dir", "") or "")
        if chosen and Path(chosen, "onnx", "model.onnx").is_file():
            return Path(chosen)
        return M.model_dir(M.KOKORO)

    def models_present(self) -> bool:
        chosen = (Path(str(self.config.get("voice.stt_dir", "") or "."), "model.bin").is_file() or
                  Path(str(self.config.get("voice.tts_dir", "") or "."), "onnx", "model.onnx").is_file())
        return chosen or M.installed(M.WHISPER) or M.installed(M.KOKORO)

    def enabled(self) -> bool:
        return bool(self.config.get("voice.output")) or bool(self.config.get("voice.input"))

    @property
    def output_enabled(self) -> bool:
        return bool(self.config.get("voice.output")) and self.tts and self.state == "ready"

    def describe(self) -> str:
        return {"not_installed": "Voice runtime not installed (scripts/setup_runtimes.py --voice)",
                "no_models": "Voice models not downloaded (Models → Discover → Voice Engine)",
                "off": "Voice off", "starting": "Voice starting…",
                "ready": "Voice ready" + ("" if self.tts and self.stt else
                                          " (speech only)" if self.tts else " (listening only)"),
                "failed": f"Voice failed: {self.error}"}.get(self.state, self.state)

    def log_text(self) -> str:
        return "\n".join(self._log[-200:])

    def _set_state(self, state: str, error: str = "") -> None:
        self.error = error
        if state != self.state or error:
            self.state = state
            self.state_changed.emit(state)

    def refresh(self) -> None:
        if self.state in ("starting", "ready"):
            return
        if not self.installed():
            self._set_state("not_installed")
        elif not self.models_present():
            self._set_state("no_models")
        elif not self.enabled():
            self._set_state("off")
        elif self.state != "failed":
            self._set_state("off" if self._proc is None else self.state)

    def _on_config(self, key: str) -> None:
        if key.startswith("voice."):
            self._apply_audio_settings()
            if key in ("voice.stt_dir", "voice.tts_dir"):
                self.restart()
            elif key in ("voice.output", "voice.input"):
                if self.enabled() and self._proc is None:
                    self.start()
                elif not self.enabled():
                    self.stop()
                elif self._loaded is not None and self._loaded != self._wanted():
                    # measured (0.21): with speech running, ticking "Listen with the microphone" left the
                    # worker without Whisper ("Voice ready (speech only)") until Arnold was restarted
                    self.restart()

    def _apply_audio_settings(self) -> None:
        self.player.gain = max(0.0, min(1.5, float(self.config.get("voice.volume", 1.0))))
        self.player.muted = bool(self.config.get("voice.muted", False))

    # -- lifecycle ---------------------------------------------------------------------------
    def restart(self) -> None:
        """New model folders: stop the worker and start it again once it has exited (voice on)."""
        if self._proc is not None:
            self._restart = True
            self.stop()
            return
        self.state = ""
        self.refresh()
        if self.enabled():
            self.start()

    def start(self) -> tuple[bool, str]:
        if self._proc is not None:
            return True, "Already running."
        self.state = ""
        self.refresh()
        if self.state in ("not_installed", "no_models"):
            return False, self.describe()
        if not self.enabled():
            return False, "Voice is off."
        program, args = worker_argv()
        proc = JsonLineProcess(program, args, extra_env={"HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1"},
                               parent=self)
        self._proc = proc
        proc.event.connect(self._on_event)
        proc.text.connect(self._append_log)
        proc.exited.connect(self._on_exit)
        proc.started.connect(lambda _pid: self._send_load())
        self._set_state("starting")
        self._timer.start(START_TIMEOUT_MS)
        proc.start()
        return True, "Starting voice…"

    def _wanted(self) -> tuple[bool, bool]:
        return bool(self.config.get("voice.input")), bool(self.config.get("voice.output"))

    def _send_load(self) -> None:
        if self._proc is None:
            return
        self._loaded = self._wanted()
        self._proc.write({"cmd": "load",
                          "whisper_dir": str(self.stt_dir()) if self.config.get("voice.input") else "",
                          "kokoro_dir": str(self.tts_dir()) if self.config.get("voice.output") else "",
                          "threads": int(self.config.get("voice.threads", 0))})

    def _append_log(self, line: str) -> None:
        self._log.append(line)
        del self._log[:-400]

    def _on_timeout(self) -> None:
        if self.state == "starting" and self._proc is not None:
            self.error = "The voice models did not load in time."
            self._proc.kill()

    def _on_event(self, event: dict) -> None:
        kind = event.get("event")
        if kind == "ready":
            self._timer.stop()
            self.tts, self.stt = bool(event.get("tts")), bool(event.get("stt"))
            self.info = {k: event.get(k) for k in ("load_s", "threads", "voices", "errors", "pid")}
            for problem in event.get("errors") or []:
                self._append_log(f"load problem: {problem}")
            if self.tts or self.stt:
                self._set_state("ready")
            else:
                self._set_state("failed", "; ".join(event.get("errors") or ["no model could be loaded"]))
        elif kind == "audio":
            try:
                pcm = base64.b64decode(event.get("pcm", ""))
            except ValueError:
                self.request_failed.emit(event.get("id", ""), "invalid audio from the voice worker")
                return
            self.info["last_tts"] = {"duration_s": event.get("duration_s"), "elapsed_s": event.get("elapsed_s")}
            self.audio_ready.emit(str(event.get("id", "")), pcm)
        elif kind == "transcript":
            self.info["last_stt"] = {"duration_s": event.get("duration_s"), "elapsed_s": event.get("elapsed_s")}
            self.transcript_ready.emit(str(event.get("id", "")), event)
        elif kind == "error":
            message = str(event.get("message", "voice error"))
            self._append_log(f"error: {message}")
            if event.get("id"):
                self.request_failed.emit(str(event["id"]), message)

    def _on_exit(self, code: int, tail: str) -> None:
        self._timer.stop()
        proc, self._proc = self._proc, None
        self._loaded = None
        if proc is not None:
            retire(proc)
        self.tts = self.stt = False
        if self.state == "stopping" or not self.enabled():
            self.state = ""
            self.refresh()
            if self._restart and self.enabled():
                self._restart = False
                self.start()
            return
        detail = self.error or (tail.strip().splitlines()[-1] if tail.strip() else f"exit code {code}")
        self._set_state("failed", detail)

    def stop(self) -> None:
        self.player.stop()
        if self._proc is None:
            self.state = ""
            self.refresh()
            return
        self.state = "stopping"
        self._proc.write({"cmd": "shutdown"})
        self._proc.close_stdin()
        proc = self._proc
        QTimer.singleShot(3000, lambda: proc.kill() if self._proc is proc else None)

    def shutdown(self) -> None:
        self.recorder.cancel()
        self.player.shutdown()
        if self._proc is not None:
            self.state = "stopping"
            self._proc.write({"cmd": "shutdown"})
            self._proc.close_stdin()
            if not self._proc.wait(3000):
                self._proc.kill()
                self._proc.wait(3000)

    # -- requests ----------------------------------------------------------------------------
    def speak(self, text: str, voice: str, lang: str, speed: float = 1.0) -> str:
        if self._proc is None or not self.tts or self.state != "ready":
            return ""
        req = f"s{next(self._ids)}"
        self._proc.write({"cmd": "speak", "id": req, "text": text, "voice": voice, "lang": lang,
                          "speed": speed})
        return req

    def cancel_speech(self) -> None:
        if self._proc is not None:
            self._proc.write({"cmd": "cancel_speech"})

    def drop(self, ids: list[str]) -> None:
        """Drop these synthesis requests if not begun (a Cortex line not to be said once the reply began)."""
        if self._proc is not None and ids:
            self._proc.write({"cmd": "drop", "ids": list(ids)})

    def transcribe(self, pcm: bytes, language: str = "") -> str:
        if self._proc is None or not self.stt or self.state != "ready":
            return ""
        req = f"t{next(self._ids)}"
        self._proc.write({"cmd": "transcribe", "id": req, "pcm": base64.b64encode(pcm).decode("ascii"),
                          "language": language})
        return req
