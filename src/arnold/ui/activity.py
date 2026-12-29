"""Activity adapter: the one place where application state becomes visual intent.

ARNOLD_UI.md section 08. Inputs are real events only (runtime readiness, an accepted turn,
the first content after reasoning, the first audible voice frame, drained audio, recording,
stop/cancel/failure); outputs are the eye's events, the header's truthful status line and
the stop/mic controls. It never invents a backend state, never times a response and never
keeps a second transcript.

Priority: stop/cancel > playback > generation > listening > idle.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QObject, QTimer

from ..models.registry import display_name
from . import at_work, mdlite, motion, theme
from .animated import reduced_motion, set_reduced_motion, system_prefers_reduced_motion


class ActivityAdapter(QObject):
    def __init__(self, services, stage, header, chat_pane, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.stage = stage
        self.eye = stage.eye
        self.header = header
        self.chat_pane = chat_pane
        self.director = services.speech
        self.transcribing = False
        self.greet_on_ready = False
        self._greeted = False
        self._turn_message = ""
        self._error = ""
        self.offer_visual = None             # set by the window: VisualController.offer_reply
        self.eye.level_at = self.director.level_at
        self.eye.muted = bool(services.config.get("voice.muted", False))
        self._apply_reduced_motion()

        chat = services.chat
        chat.busy_changed.connect(self._on_busy)
        if hasattr(chat, "searching"):
            chat.searching.connect(lambda _q: self._update_status())
        chat.phase.connect(lambda: self._eye(lambda now: self.eye.on_phase(now)))
        chat.message_added.connect(self._on_message_added)
        self.drawing = False
        chat.visual_busy.connect(self._on_drawing)
        d = self.director
        d.speech_started.connect(self._on_speech_started)
        d.speech_finished.connect(self._on_speech_finished)
        d.speech_paused.connect(self._on_speech_finished)       # nothing more to say yet: back to work
        d.speech_resumed.connect(lambda pid: self._on_speech_started(pid, True))
        d.listening_changed.connect(self._on_listening)
        d.transcribing_changed.connect(self._on_transcribing)
        d.voice_error.connect(self._on_voice_error)
        services.runtime.state_changed.connect(lambda _s: self._refresh())
        services.voice.state_changed.connect(lambda _s: self._refresh())
        services.config.subscribe(self._on_config)
        header.mic.clicked.connect(self.toggle_listening)
        header.stop.clicked.connect(self.stop_all)
        chat_pane.mic_requested.connect(self.toggle_listening)
        chat_pane.repeat_requested.connect(self.director.replay)
        self._seconds = QTimer(self)            # "Thinking · 14 s": only while a turn runs
        self._seconds.setInterval(1000)
        self._seconds.timeout.connect(self._update_status)
        self._usable_timer = QTimer(self)
        self._usable_timer.setSingleShot(True)
        self._usable_timer.timeout.connect(self._refresh)
        self._usable_timer.start(260)      # the hollow shell is seen first, then the point is revealed
        self._refresh()

    # -- helpers ------------------------------------------------------------------------------
    def _eye(self, fn) -> None:
        fn(motion.clock())
        self.stage.kick()

    def _apply_reduced_motion(self) -> None:
        pref = self.s.config.get("ui.reduced_motion", "system")
        value = system_prefers_reduced_motion() if pref == "system" else pref == "on"
        set_reduced_motion(value)
        self.eye.set_reduced_motion(motion.clock(), value)
        self.stage.kick()

    def _on_config(self, key: str) -> None:
        if key == "ui.reduced_motion":
            self._apply_reduced_motion()
        elif key == "voice.muted":
            self.eye.muted = bool(self.s.config.get("voice.muted", False))
        if key.startswith("reasoning.") or key.startswith("voice."):
            self._refresh()

    def _loading(self) -> bool:
        return self.s.config.get("reasoning.mode") == "local" and self.s.runtime.state in ("starting", "loading")

    def _awake(self) -> bool:
        """A reasoning backend can answer now (the eye is "off" otherwise: no light, no motion)."""
        mode = self.s.config.get("reasoning.mode", "disabled")
        if mode == "local":
            return self.s.runtime.state == "ready"
        if mode == "api":
            return bool(self.s.config.active_api_profile())
        return False

    # -- readiness and the greeting -------------------------------------------------------------
    def _refresh(self) -> None:
        awake = self._awake()
        if awake != self.eye.awake:
            self._eye(lambda now: self.eye.set_awake(now, awake))
        if not self._usable_timer.isActive() and not self._loading() and not self.eye.usable:
            self._eye(lambda now: self.eye.on_usable(now))
            if self.greet_on_ready and not self._greeted:
                self._greeted = True
                self.s.greet_when_ready()
        self._update_status()

    def request_greeting(self) -> None:
        """The application was opened by the user: Arnold speaks first once it is usable."""
        self.greet_on_ready = True
        if self.eye.usable and not self._greeted:
            self._greeted = True
            self.s.greet_when_ready()

    # -- turns ----------------------------------------------------------------------------------------
    def _on_message_added(self, message: dict) -> None:
        if message.get("role") == "assistant" and message.get("status") == "streaming":
            self._turn_message = message["id"]

    def _on_busy(self, busy: bool) -> None:
        now = motion.clock()
        if busy:
            self._seconds.start()
            self._error = ""
            self.eye.on_turn(now, self._turn_message or str(now))
        else:
            self._seconds.stop()
            message = self.s.chat.conversation.find(self._turn_message) if self._turn_message else None
            status = (message or {}).get("status", "ok")
            if status in ("stopped", "error"):
                self.eye.on_stop(now)
                if status == "error":
                    self._error = "The request failed"
            else:
                self.eye.on_generation_done(now)
                if message is not None:
                    self._maybe_show_diagram(message)
        self.stage.kick()
        self._update_status()

    def _maybe_show_diagram(self, message: dict) -> None:
        """A finished reply that still carries an older ```diagram block: offered like an automatic
        visual (the window's ``VisualController.offer_reply`` decides; nothing without it)."""
        if self.offer_visual is not None and mdlite.extract_diagrams(message.get("content", "")):
            self.offer_visual(message)

    def _on_speech_started(self, _playback_id: int, has_levels: bool) -> None:
        self._eye(lambda now: self.eye.on_speech_start(now, has_levels))
        self._update_status()

    def _on_speech_finished(self, _playback_id: int) -> None:
        self._eye(lambda now: self.eye.on_speech_end(now))
        self._update_status()

    def _on_listening(self, on: bool) -> None:
        self._eye(lambda now: self.eye.on_listening(now, on))
        self.header.mic.active_tint = theme.FOCUS if on else None
        self.header.mic.update()
        self.chat_pane.btn_mic.active_tint = theme.FOCUS if on else None
        self.chat_pane.btn_mic.update()
        self._update_status()

    def _on_transcribing(self, on: bool) -> None:
        self.transcribing = on
        self._update_status()

    def _on_voice_error(self, message: str) -> None:
        self._error = message
        self._update_status()
        QTimer.singleShot(6000, self.header, self._clear_error_if(message))   # dies with the header

    def _clear_error_if(self, message: str):
        def clear() -> None:
            if self._error == message:
                self._error = ""
                self._update_status()
        return clear

    def _on_drawing(self, busy: bool) -> None:
        self.drawing = busy
        self._update_status()

    # -- controls --------------------------------------------------------------------------------------
    def toggle_listening(self) -> None:
        self.director.toggle_listening()

    def stop_all(self) -> None:
        """Stop is immediate: generation, voice and recording, whatever is running."""
        self.s.chat.stop()
        self.director.stop_speaking()
        if self.director.listening:
            self.director.cancel_listening()
        self._eye(lambda now: self.eye.on_stop(now))
        self._update_status()

    @property
    def stoppable(self) -> bool:
        return bool(self.s.chat.busy or self.director.active or self.director.listening or self.drawing)

    # -- the header's truthful status -----------------------------------------------------------------
    def status_text(self) -> tuple[str, str, str]:
        """(status, colour, activity) from real state only."""
        s = self.s
        mode = s.config.get("reasoning.mode", "disabled")
        rt = s.runtime
        if mode == "local":
            entry = s.registry.get(s.config.get("reasoning.local.model_key", ""))
            name = display_name(rt.model) if rt.model else (display_name(entry) if entry else "no model")
            if rt.state == "ready":
                status, color = f"Ready · {name}", theme.CONNECTED
            elif rt.state in ("starting", "loading"):
                status, color = f"Loading {name}", theme.WARN
            elif rt.state == "failed":
                status, color = "Model failed to load", theme.ERROR_TEXT
            else:
                status, color = f"{name} not loaded", theme.FAINT
        elif mode == "api":
            profile = s.config.active_api_profile()
            status, color = (f"Ready · API {profile['name']}", theme.CONNECTED) if profile else \
                ("No API profile", theme.ERROR_TEXT)
        else:
            status, color = "Reasoning off", theme.FAINT
        if self.director.listening:
            activity = "Listening"
        elif self.transcribing:
            activity = "Transcribing"
        elif self.director.speaking:
            activity = "Speaking"
        elif s.chat.busy:
            activity = at_work.line(*s.chat.doing())
        elif self.drawing:
            activity = at_work.line("drawing", 0.0, s.chat.visual_work()[1])
        else:
            activity = self._error
        return status, color, activity

    def model_shown(self) -> tuple[Optional[dict], str]:
        """(the library entry the bubble shows, the words it shows without one)."""
        mode = self.s.config.get("reasoning.mode", "disabled")
        if mode == "local":
            rt = self.s.runtime
            return rt.model or self.s.registry.get(self.s.config.get("reasoning.local.model_key", "")), "No model"
        profile = self.s.config.active_api_profile() if mode == "api" else None
        return None, str(profile["name"]) if profile else ""

    def _update_status(self) -> None:
        status, color, activity = self.status_text()
        model, name = self.model_shown()
        self.header.status_button.set_status(status, color, model, name)
        self.header.activity.setText(activity)
        style = f"color: {theme.ERROR_TEXT if activity and activity == self._error else theme.MUTED}; font-size: 12px;"
        if self.header.activity.styleSheet() != style:
            self.header.activity.setStyleSheet(style)
        stoppable = self.stoppable
        self.header.stop.setVisible(stoppable)
        self.header.mic.setVisible(not stoppable or self.director.listening)
        if not self.stage.graphic_visible:            # a visual describes itself (Stage)
            told = activity.split(" \u00b7 ")[0] or status      # without the seconds: a reader would say each one
            if self.stage.accessibleDescription() != told:
                self.stage.setAccessibleDescription(told)


def describe_reduced_motion() -> str:
    return "on" if reduced_motion() else "off"
