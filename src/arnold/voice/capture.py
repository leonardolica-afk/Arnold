"""Microphone capture with an end-of-speech gate (QtMultimedia).

Recording starts only on a user action (the mic button or its shortcut). Audio stays in
memory: it is sent to the local voice worker for transcription and then discarded; raw
audio is never written to disk. An adaptive energy gate ends the utterance after a pause
(``silence_ms``) once speech was heard, so a normal exchange needs one click.

Failures are reported, never hidden: no input device, or Windows refusing access
(Settings -> Privacy & security -> Microphone -> "Let desktop apps access your microphone").
"""
from __future__ import annotations

import logging
import math
import time
from array import array
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

log = logging.getLogger(__name__)

RATE = 16000
DENIED_HINT = ("Arnold could not open the microphone. Check Windows Settings → Privacy & security → "
               "Microphone (\"Let desktop apps access your microphone\") and that an input device is connected.")


class MicRecorder(QObject):
    level = Signal(float)            # 0..1 input level (for the mic control only, never the eye)
    speech_detected = Signal()
    finished = Signal(bytes)         # int16 mono 16 kHz
    cancelled = Signal()
    failed = Signal(str)

    def __init__(self, parent: Optional[QObject] = None, silence_ms: int = 900, max_s: int = 30,
                 no_speech_s: int = 8) -> None:
        super().__init__(parent)
        self.silence_ms = silence_ms
        self.max_s = max_s
        self.no_speech_s = no_speech_s
        self._source = None
        self._io = None
        self._buf = bytearray()
        self._active = False
        self._speech = False
        self._last_voice = 0.0
        self._t0 = 0.0
        self._noise = None
        self._poll = QTimer(self)
        self._poll.setInterval(30)
        self._poll.timeout.connect(self._read)

    @staticmethod
    def available() -> bool:
        try:
            from PySide6.QtMultimedia import QMediaDevices

            return not QMediaDevices.defaultAudioInput().isNull()
        except Exception:  # noqa: BLE001
            return False

    @property
    def active(self) -> bool:
        return self._active

    def start(self) -> bool:
        if self._active:
            return True
        try:
            from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSource, QMediaDevices
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(f"Audio input is not available: {exc}")
            return False
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            self.failed.emit("No microphone was found. Connect one or pick a default input device in Windows.")
            return False
        fmt = QAudioFormat()
        fmt.setSampleRate(RATE)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self._source = QAudioSource(device, fmt, self)
        # Read from the GUI thread every 30 ms: a window resize can block that thread for a second, and
        # with Qt's small default buffer the words spoken meanwhile were lost (see playback.DEVICE_BUFFER_S).
        self._source.setBufferSize(RATE * 2 * 2)
        self._io = self._source.start()
        if self._io is None or self._source.error() != QAudio.Error.NoError:
            self._teardown()
            self.failed.emit(DENIED_HINT)
            return False
        self._buf.clear()
        self._active = True
        self._speech = False
        self._noise = None
        self._t0 = self._last_voice = time.monotonic()
        self._poll.start()
        return True

    def stop(self) -> None:
        """Finish now and hand over what was recorded (the user clicked the mic again)."""
        if not self._active:
            return
        self._read()
        data = bytes(self._buf)
        self._teardown()
        if len(data) < RATE * 2 * 0.25:          # under a quarter second: nothing useful
            self.cancelled.emit()
        else:
            self.finished.emit(data)

    def cancel(self) -> None:
        if self._active:
            self._teardown()
            self.cancelled.emit()

    def _teardown(self) -> None:
        self._poll.stop()
        self._active = False
        if self._source is not None:
            try:
                self._source.stop()
            except Exception:  # noqa: BLE001
                pass
            self._source.deleteLater()
        self._source = None
        self._io = None
        self._buf = bytearray()

    def _read(self) -> None:
        if not self._active or self._io is None:
            return
        try:
            from PySide6.QtMultimedia import QAudio

            if self._source.error() != QAudio.Error.NoError:
                self._teardown()
                self.failed.emit(DENIED_HINT)
                return
        except Exception:  # noqa: BLE001
            pass
        chunk = bytes(self._io.readAll())
        if chunk:
            self._buf.extend(chunk)
            self._gate(chunk)

    def _gate(self, chunk: bytes) -> None:
        samples = array("h")
        samples.frombytes(chunk[: len(chunk) - (len(chunk) % 2)])
        if not samples:
            return
        rms = math.sqrt(sum(s * s for s in samples) / len(samples)) / 32768.0
        db = 20 * math.log10(max(rms, 1e-6))
        now = time.monotonic()
        if self._noise is None:
            self._noise = db
        elif not self._speech:
            self._noise = 0.95 * self._noise + 0.05 * db
        threshold = max(-50.0, min(-28.0, (self._noise or -60.0) + 12.0))
        self.level.emit(max(0.0, min(1.0, (db + 60.0) / 50.0)))
        if db > threshold:
            if not self._speech and now - self._t0 > 0.15:
                self._speech = True
                self.speech_detected.emit()
            self._last_voice = now
        if self._speech and (now - self._last_voice) * 1000 > self.silence_ms:
            self.stop()
        elif now - self._t0 > self.max_s:
            self.stop()
        elif not self._speech and now - self._t0 > self.no_speech_s:
            self.cancel()
