"""SpeechDirector: one conversation across text and voice.

Speaking
    While a reply streams, complete sentences are sent to the voice worker and played in
    order as one utterance (one ``playback_id``). ``heard_until(message_id)`` says how much
    of the reply has been *heard*, which the chat uses to raise streamed text from 50 % to
    full opacity in step with the voice. Stop, a new turn or an error invalidates the
    utterance at once (pending synthesis is cancelled, queued audio discarded).

Reading
    ``read`` says any other text the same way (a note, or a piece of it). Only the next few sentences are made ahead, so a
    long text begins as soon as a short one and a stop wastes nothing.

Listening
    The mic records one utterance (MicRecorder), the worker transcribes it, and exactly one
    user message is sent (a repeated final callback for the same recording is ignored). If
    recognition is unavailable or fails, typing still works and the error is shown.

The director never invents playback: without a ready speech model nothing is "spoken",
the eye does not pretend to talk and the text is shown at full opacity.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Iterable, Iterator, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from . import models as M
from .segmenter import Chunk, SpeechSegmenter, looks_portuguese, speakable

log = logging.getLogger(__name__)


@dataclass
class Utterance:
    message_id: str
    playback_id: int
    voice: str = ""
    lang: str = ""
    segmenter: SpeechSegmenter = field(default_factory=SpeechSegmenter)
    pending: dict = field(default_factory=dict)     # request id -> Chunk (synthesis not back yet)
    order: list = field(default_factory=list)       # request ids in speaking order
    ready: dict = field(default_factory=dict)       # request id -> pcm (arrived out of order)
    next_index: int = 0                             # next request (in order) to hand to the player
    generation_done: bool = False
    started: bool = False
    finished: bool = False
    text_len: int = 0
    paused: bool = False                            # nothing to say yet: the rest is still being thought or written
    opener_said: int = 0                            # the Conversational Cortex's lines spoken (or skipped)
    source: Optional[Iterator[Chunk]] = None        # a text that is read: what is still to be said
    begun: int = 0                                  # ... its chunks that were heard (or are being heard)
    failed: int = 0                                 # ... those in a row that could not be made
    reply_begun: bool = False                       # the reply's first words arrived: no more Cortex lines


# Silence this long inside an unfinished utterance is a pause (shorter gaps are ordinary breaths between sentences)
PAUSE_GRACE_MS = 350
AHEAD = 4                       # sentences of a text that is read, made before their turn


class SpeechDirector(QObject):
    speech_started = Signal(int, bool)       # playback id, levels available
    speech_paused = Signal(int)              # playback id: all of it so far is heard, more is still being written
    speech_resumed = Signal(int)             # playback id: the next words are heard
    speech_finished = Signal(int)            # playback id
    listening_changed = Signal(bool)
    transcribing_changed = Signal(bool)
    voice_error = Signal(str)                # readable, actionable message
    heard_changed = Signal(str)              # message id whose highlight moved

    def __init__(self, services, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.voice = services.voice
        self.chat = services.chat
        self.config = services.config
        self.player = self.voice.player
        self.utterance: Optional[Utterance] = None
        self._done_messages: set[str] = set()       # voiced messages whose audio finished
        self._transcribe_id = ""
        self._handled_transcripts: set[str] = set()
        self._queued_text = ""
        # How a transcript becomes a turn; the UI replaces it so spoken follow-ups get the same
        # visual context as typed ones (arnold.ui.visual_controller).
        self.submit = lambda text, via: self.chat.send(text, via=via)
        self.chat.busy_changed.connect(self._on_busy)
        self.chat.message_added.connect(self._on_message_added)
        self.chat.message_updated.connect(self._on_message_updated)
        self.chat.reply_restarted.connect(self._on_reply_restarted)
        self.chat.conversation_changed.connect(self.stop_speaking)
        self.voice.audio_ready.connect(self._on_audio)
        self.voice.request_failed.connect(self._on_failed)
        self.voice.transcript_ready.connect(self._on_transcript)
        self.player.started.connect(self._on_player_started)
        self.player.drained.connect(self._on_player_drained)
        self.player.chunk_started.connect(self._on_chunk_started)
        self._pause_timer = QTimer(self)
        self._pause_timer.setSingleShot(True)
        self._pause_timer.setInterval(PAUSE_GRACE_MS)
        self._pause_timer.timeout.connect(self._pause)
        rec = self.voice.recorder
        rec.finished.connect(self._on_recording)
        rec.cancelled.connect(lambda: self.listening_changed.emit(False))
        rec.failed.connect(self._on_record_failed)

    # -- speaking ----------------------------------------------------------------------------
    @property
    def speaking(self) -> bool:
        """Words are being heard (not: an utterance waits for the model to write more)."""
        u = self.utterance
        return u is not None and u.started and not u.finished and not u.paused

    @property
    def active(self) -> bool:
        """An utterance is open (audio playing, queued, or still being written)."""
        return self.utterance is not None and not self.utterance.finished

    def _choose_voice(self, text: str) -> tuple[str, str]:
        configured = self.config.get("voice.voice", M.DEFAULT_VOICE)
        if configured not in M.VOICES:
            configured = M.DEFAULT_VOICE
        if self.config.get("voice.auto_language", True) and looks_portuguese(text):
            pt = self.config.get("voice.voice_pt", M.PORTUGUESE_VOICE)
            return (pt if pt in M.VOICES else M.PORTUGUESE_VOICE), "pt-br"
        return configured, M.VOICES[configured][1]

    def _on_message_added(self, message: dict) -> None:
        if message.get("role") != "assistant" or message.get("status") != "streaming":
            return
        self.stop_speaking()                        # a new reply interrupts the old voice
        if not self.voice.output_enabled:
            return
        self.utterance = Utterance(message["id"], self.player.begin())

    def _on_message_updated(self, message_id: str) -> None:
        u = self.utterance
        if u is None or u.finished or u.message_id != message_id:
            return
        message = self.chat.conversation.find(message_id)
        if message is None:
            return
        status = message.get("status")
        content = message.get("content", "")
        u.text_len = len(content)
        if status in ("stopped", "error"):
            self.stop_speaking()
            return
        final = status != "streaming"
        opener = str(message.get("opener") or "")
        lines = [str(x) for x in (message.get("opener_lines") or ([opener] if opener else []))]
        if not content.strip() and len(lines) > u.opener_said:
            # The Cortex's lines go first, each its own chunk (start = end = 0: the reply's highlight stays put)
            for line in lines[u.opener_said:]:
                if not u.voice:
                    u.voice, u.lang = self._choose_voice(line)
                    u.segmenter.lang = u.lang
                req = self.voice.speak(speakable(line, u.lang), u.voice, u.lang,
                                       float(self.config.get("voice.speed", 1.0)))
                if req:
                    u.pending[req] = Chunk(-1, 0, 0, line)
                    u.order.append(req)
            u.opener_said = len(lines)
        if content.strip() and not u.reply_begun:
            # The reply has begun: a late Cortex line is not spoken, and one not yet heard is dropped (the line
            # being heard ends first; cutting it would sound broken)
            u.reply_begun = True
            u.opener_said = len(lines)
            late = [rid for rid in u.order[u.next_index:] if rid in u.pending and u.pending[rid].index == -1]
            for rid in late:
                u.order.remove(rid)
                u.pending.pop(rid, None)
                u.ready.pop(rid, None)
            if late:
                self.voice.drop(late)
        if not u.voice and (content.strip() or final):
            u.voice, u.lang = self._choose_voice(content)
            u.segmenter.lang = u.lang
        for chunk in u.segmenter.feed(content, final=final):
            req = self.voice.speak(chunk.text, u.voice, u.lang, float(self.config.get("voice.speed", 1.0)))
            if not req:
                self.voice_error.emit("Speech synthesis is not available right now; showing text only.")
                self.stop_speaking()
                return
            u.pending[req] = chunk
            u.order.append(req)
        if final:
            u.generation_done = True
            self._maybe_finish()

    def _on_reply_restarted(self, message_id: str) -> None:
        """The reply being said broke off and another model answers instead: what is left of it is cut, and the
        new reply is spoken from its first word (the segmenter's place in the old text would skip as much)."""
        u = self.utterance
        if u is None or u.message_id != message_id:
            return
        self.stop_speaking()
        if self.voice.output_enabled:
            self._done_messages.discard(message_id)
            self.utterance = Utterance(message_id, self.player.begin())

    def _on_audio(self, req: str, pcm: bytes) -> None:
        u = self.utterance
        if u is None or u.finished or req not in u.pending:
            return                                  # stale: an interrupted utterance
        u.failed = 0
        u.ready[req] = pcm
        self._flush_ready(u)

    def _flush_ready(self, u: Utterance) -> None:
        """Hand synthesized chunks to the player strictly in speaking order."""
        while u.next_index < len(u.order) and u.order[u.next_index] in u.ready:
            rid = u.order[u.next_index]
            if u.pending[rid].index == -1 and self.player.busy:
                break                               # a Cortex line waits for the one being heard (or is dropped)
            chunk = u.pending.pop(rid)
            self.player.enqueue(rid, u.message_id, chunk.start, chunk.end, u.ready.pop(rid), u.playback_id)
            u.next_index += 1

    def _on_failed(self, req: str, message: str) -> None:
        u = self.utterance
        if u is not None and req in u.pending:
            log.warning("speech chunk failed: %s", message)
            u.pending.pop(req, None)
            if req in u.order:                      # skip it, keep the rest of the utterance
                idx = u.order.index(req)
                u.order.pop(idx)
                if idx < u.next_index:
                    u.next_index -= 1
            self._flush_ready(u)
            u.failed += 1
            if u.source is not None and u.failed >= AHEAD:
                self.voice_error.emit("The voice could not say this text.")
                self.stop_speaking()
                return
            self._ahead(u)
            self._maybe_finish()
        elif req and req == self._transcribe_id:
            self._transcribe_id = ""
            self.transcribing_changed.emit(False)
            self.voice_error.emit(f"Speech recognition failed: {message}")

    def _on_player_started(self, playback_id: int) -> None:
        u = self.utterance
        if u is None or u.finished or playback_id != u.playback_id or u.started:
            return
        u.started = True
        self.speech_started.emit(playback_id, True)

    def _on_player_drained(self, playback_id: int) -> None:
        u = self.utterance
        if u is not None and not u.finished and playback_id == u.playback_id:
            self._flush_ready(u)                    # a Cortex line held while the one before it was heard
            if u.started and not u.generation_done and not self.player.busy:
                self._pause_timer.start()
        self._maybe_finish()

    def _pause(self) -> None:
        """The first take is said and the big model still thinks: Arnold is not speaking, it is at work. Without
        this the eye stayed in its speaking pose, silent and dim, until the whole reply had been heard."""
        u = self.utterance
        if u is None or u.finished or u.paused or not u.started or u.generation_done or self.player.busy:
            return
        u.paused = True
        self.speech_paused.emit(u.playback_id)

    def _on_chunk_started(self, _key: str) -> None:
        self._pause_timer.stop()
        u = self.utterance
        if u is not None and u.paused and not u.finished:
            u.paused = False
            self.speech_resumed.emit(u.playback_id)
        if u is not None and not u.finished and u.source is not None:
            u.begun += 1
            self._ahead(u)

    def _maybe_finish(self) -> None:
        u = self.utterance
        if u is None or u.finished:
            return
        if u.generation_done and not u.pending and not u.ready and not self.player.playing:
            if u.order and not u.started:
                return                              # audio queued but not audible yet
            self._finish(u)

    def _finish(self, u: Utterance) -> None:
        self._pause_timer.stop()
        u.finished, u.paused = True, False
        self._done_messages.add(u.message_id)
        self.heard_changed.emit(u.message_id)
        if u.started:
            self.speech_finished.emit(u.playback_id)

    def stop_speaking(self) -> None:
        """Explicit stop / interruption: silence now, discard pending audio and levels."""
        u = self.utterance
        if u is None or u.finished:
            return
        self.voice.cancel_speech()
        self.player.stop()
        u.pending.clear()
        u.ready.clear()
        self._finish(u)

    def replay(self, message_id: str) -> bool:
        """Speak a finished reply again from its start (the chat's "Repeat")."""
        message = self.chat.conversation.find(message_id)
        if message is None or message.get("role") != "assistant" or not message.get("content", "").strip() \
                or message.get("status") in ("streaming", "error"):
            return False
        self.stop_speaking()
        if not self.voice.output_enabled:
            self.voice_error.emit("The voice is off or not ready (Settings → Voice).")
            return False
        self._done_messages.discard(message_id)
        self.utterance = Utterance(message_id, self.player.begin())
        self._on_message_updated(message_id)
        return True

    # -- reading a text --------------------------------------------------------------------------
    def read(self, key: str, pieces: Iterable[tuple[int, str]]) -> bool:
        """Read a text aloud: ``pieces`` are (where it begins, its words), taken one by one. ``heard_until(key)`` says how far it is."""
        self.stop_speaking()
        if not self.voice.output_enabled:
            self.voice_error.emit("The voice is off or not ready (Settings \u2192 Voice).")
            return False
        u = Utterance(key, self.player.begin())
        u.source = self._chunks(u, pieces)
        self.utterance = u
        self._ahead(u)
        if not u.order and not u.finished:
            u.finished = True
        return bool(u.order)

    def _chunks(self, u: Utterance, pieces: Iterable[tuple[int, str]]) -> Iterator[Chunk]:
        for start, words in pieces:
            voice, lang = self._choose_voice(words)          # (a note can change its language halfway)
            u.voice, u.lang = voice, lang
            for c in SpeechSegmenter(lang).feed(words, final=True):
                yield Chunk(c.index, start + c.start, start + c.end, c.text)

    def _ahead(self, u: Utterance) -> None:
        while u.source is not None and not u.generation_done and len(u.order) - u.begun < AHEAD:
            chunk = next(u.source, None)
            if chunk is None:
                u.generation_done = True
                break
            req = self.voice.speak(chunk.text, u.voice, u.lang, float(self.config.get("voice.speed", 1.0)))
            if not req:
                self.voice_error.emit("Speech synthesis is not available right now.")
                self.stop_speaking()
                return
            u.pending[req] = chunk
            u.order.append(req)

    @property
    def reading(self) -> str:
        """The key of the text that is being read aloud, or ""."""
        u = self.utterance
        return u.message_id if u is not None and not u.finished and u.source is not None else ""

    def said(self) -> Optional[tuple[int, int]]:
        """Where the sentence of a read text stands that is being heard."""
        return self.player.span() if self.reading else None

    def heard_until(self, message_id: str) -> Optional[int]:
        """How much of a voiced reply has been heard (raw offset); None = show it all."""
        u = self.utterance
        if u is None or u.message_id != message_id or u.finished:
            return None
        return self.player.heard_until(message_id)

    def level_at(self, t: float) -> Optional[float]:
        if not self.speaking:
            return None
        return self.player.level_at(t)

    # -- listening ---------------------------------------------------------------------------
    @property
    def listening(self) -> bool:
        return self.voice.recorder.active

    def toggle_listening(self) -> None:
        if self.listening:
            self.voice.recorder.stop()
            return
        if not self.config.get("voice.input", True):
            self.voice_error.emit("Voice input is off (Settings → Voice).")
            return
        if self.voice.state != "ready" or not self.voice.stt:
            self.voice_error.emit(f"Speech recognition is not ready: {self.voice.describe()}.")
            return
        self.stop_speaking()                        # barge-in: the user talks, Arnold listens
        if self.voice.recorder.start():
            self.listening_changed.emit(True)

    def cancel_listening(self) -> None:
        self.voice.recorder.cancel()

    def _on_record_failed(self, message: str) -> None:
        self.listening_changed.emit(False)
        self.voice_error.emit(message)

    def _on_recording(self, pcm: bytes) -> None:
        self.listening_changed.emit(False)
        req = self.voice.transcribe(pcm, self.config.get("voice.stt_language", ""))
        if not req:
            self.voice_error.emit("Speech recognition is not available right now.")
            return
        self._transcribe_id = req
        self.transcribing_changed.emit(True)

    def _on_transcript(self, req: str, event: dict) -> None:
        if req != self._transcribe_id or req in self._handled_transcripts:
            return                                  # stale or repeated final callback
        self._handled_transcripts.add(req)
        self._transcribe_id = ""
        self.transcribing_changed.emit(False)
        text = (event.get("text") or "").strip()
        if not text:
            self.voice_error.emit("I didn't catch anything. Try again a little closer to the mic.")
            return
        if self.chat.busy:                          # talking over a reply replaces it
            self._queued_text = text
            self.chat.stop()
            return
        self.submit(text, "voice")

    def _on_busy(self, busy: bool) -> None:
        if not busy and self._queued_text:
            text, self._queued_text = self._queued_text, ""
            self.submit(text, "voice")
