"""Speaker output with a presentation clock (QtMultimedia; a fake output for tests).

Chunks of int16 PCM are appended to one continuous stream. The position the listener hears
is ``processed - latency`` (QAudioSink.processedUSecs minus the device buffer and a small
tunable output latency), so the light and the text highlight follow audio that has actually
reached playback, never a queued or future syllable (ARNOLD_UI.md section 09).

A ``playback_id`` identifies one utterance; ``stop()`` invalidates it at once and discards
pending audio and levels, so a late chunk can never resurrect the old speaker.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from . import levels as L

log = logging.getLogger(__name__)

SAMPLE_RATE = 24000
BYTES_PER_SAMPLE = 2
# Audio queued in the device ahead of the listener. The player is fed from the GUI thread, and
# dragging a window border on Windows blocks that thread for hundreds of milliseconds (a modal size
# loop that re-lays out and repaints on every step). With 120 ms here the voice ran dry and stopped
# mid-word whenever the window was resized (measured: a 600 ms stall gave ~490 ms of silence and
# shifted the rest of the speech late). The device keeps playing what it holds while the GUI thread
# is busy, ``processedUSecs`` still follows what is actually played (measured with 1.5 s: the clock
# advanced 0.60 s during a 0.60 s stall), and ``stop()`` drops the whole buffer at once, so a large
# buffer costs no latency on Stop.
DEVICE_BUFFER_S = 1.5


@dataclass
class Queued:
    key: str
    message_id: str
    start: int          # raw text span of this chunk in its message
    end: int
    rms: list = field(default_factory=list)
    s0: int = 0         # stream sample positions
    s1: int = 0


class FakeOutput:
    """Deterministic output for tests: consumes samples in real (or injected) time."""

    available = True

    def __init__(self, clock=time.monotonic, buffer_samples: int = 2400) -> None:
        self.clock = clock
        self.buffer_samples = buffer_samples
        self.reset()

    def reset(self) -> None:
        self._written = 0
        self._consumed = 0
        self._t: Optional[float] = None

    def _advance(self) -> None:
        now = self.clock()
        if self._t is None:
            self._t = now
        avail = self._written - self._consumed
        step = int((now - self._t) * SAMPLE_RATE)
        if step > 0:
            if avail >= step:
                self._consumed += step
                self._t += step / SAMPLE_RATE
            else:                                    # drained: idle, the clock does not accumulate
                self._consumed += avail
                self._t = now

    def free_bytes(self) -> int:
        self._advance()
        return max(0, self.buffer_samples - (self._written - self._consumed)) * BYTES_PER_SAMPLE

    def write(self, data: bytes) -> int:
        self._advance()
        if self._t is None:
            self._t = self.clock()
        self._written += len(data) // BYTES_PER_SAMPLE
        return len(data)

    def processed_samples(self) -> int:
        self._advance()
        return self._consumed

    def latency_samples(self) -> int:
        return 0

    def close(self) -> None:
        self.reset()


class QtOutput:
    """QAudioSink in push mode on the default output device."""

    def __init__(self) -> None:
        self._device = None          # resolved lazily: QtMultimedia is only touched when audio is used
        self._format = None
        self._available: Optional[bool] = None
        self._sink = None
        self._io = None
        self._base = 0               # processed samples of previous sink sessions

    @property
    def available(self) -> bool:
        if self._available is None:
            try:
                from PySide6.QtMultimedia import QAudioFormat, QMediaDevices

                self._device = QMediaDevices.defaultAudioOutput()
                fmt = QAudioFormat()
                fmt.setSampleRate(SAMPLE_RATE)
                fmt.setChannelCount(1)
                fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
                self._format = fmt
                self._available = not self._device.isNull()
                if self._available and not self._device.isFormatSupported(fmt):
                    log.info("output device does not report 24 kHz mono int16; relying on the backend to convert")
            except Exception as exc:  # noqa: BLE001
                log.warning("no audio output: %s", exc)
                self._available = False
        return bool(self._available)

    def _ensure(self) -> None:
        if self._sink is not None or not self.available:
            return
        from PySide6.QtMultimedia import QAudioSink

        self._sink = QAudioSink(self._device, self._format)
        self._sink.setBufferSize(int(SAMPLE_RATE * DEVICE_BUFFER_S) * BYTES_PER_SAMPLE)
        self._io = self._sink.start()

    def free_bytes(self) -> int:
        self._ensure()
        return int(self._sink.bytesFree()) if self._sink is not None else 0

    def write(self, data: bytes) -> int:
        self._ensure()
        if self._io is None:
            return 0
        written = self._io.write(data)
        return int(written) if written and written > 0 else 0

    def processed_samples(self) -> int:
        if self._sink is None:
            return self._base
        return self._base + int(self._sink.processedUSecs() * SAMPLE_RATE / 1_000_000)

    def latency_samples(self) -> int:
        # processedUSecs counts audio handed to the device; what remains is the device's own
        # latency, covered by the tunable ``voice.output_latency_ms``.
        return 0

    def reset(self) -> None:
        """Stop immediately (drops whatever the device still buffers)."""
        if self._sink is not None:
            self._base = 0
            self._sink.reset()
            self._sink.stop()
            self._sink.deleteLater()
            self._sink = None
            self._io = None

    def close(self) -> None:
        self.reset()


STALL_S = 0.6                    # device clock frozen this long with nothing left to feed: drained
STALL_SLACK = int(SAMPLE_RATE * 0.25)   # ...if it stopped within this many samples of the end


class AudioPlayer(QObject):
    started = Signal(int)            # playback id: the first sample became audible
    drained = Signal(int)            # everything queued has been heard
    chunk_started = Signal(str)      # key of the chunk now being heard

    def __init__(self, output=None, parent: Optional[QObject] = None, latency_ms: float = 60.0) -> None:
        super().__init__(parent)
        self.output = output if output is not None else QtOutput()
        self.latency_ms = latency_ms
        self.gain = 1.0
        self.muted = False
        self.playback_id = 0
        self._chunks: list[Queued] = []
        self._pending = bytearray()       # not yet accepted by the device
        self._written = 0                 # samples appended to the stream (this session)
        self._started = False
        self._drained_sent = True
        self._current_key = ""
        self._last_processed = -1
        self._last_progress = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(10)
        self._timer.timeout.connect(self._tick)

    @property
    def available(self) -> bool:
        return bool(getattr(self.output, "available", False))

    # -- control ---------------------------------------------------------------------------
    def begin(self) -> int:
        """Start a new utterance (stops the old one)."""
        self.stop()
        self.playback_id += 1
        return self.playback_id

    def enqueue(self, key: str, message_id: str, start: int, end: int, pcm: bytes, playback_id: int) -> bool:
        if playback_id != self.playback_id or not pcm:
            return False                    # stale: belongs to an interrupted utterance
        gain = 0.0 if self.muted else self.gain
        pcm = L.apply_gain(pcm, gain)
        chunk = Queued(key, message_id, start, end, L.rms_windows(pcm, SAMPLE_RATE, 30.0))
        chunk.s0 = self._written
        chunk.s1 = self._written + len(pcm) // BYTES_PER_SAMPLE
        self._written = chunk.s1
        self._chunks.append(chunk)
        self._pending.extend(pcm)
        self._drained_sent = False
        self._feed()
        if not self._timer.isActive():
            self._timer.start()
        return True

    def stop(self) -> None:
        """Immediate stop; pending audio and levels are discarded, the id is invalidated."""
        self._timer.stop()
        try:
            self.output.reset()
        except Exception:  # noqa: BLE001
            log.exception("audio reset failed")
        self._chunks.clear()
        self._pending.clear()
        self._written = 0
        self._started = False
        self._drained_sent = True
        self._current_key = ""
        self.playback_id += 1

    def shutdown(self) -> None:
        self.stop()
        try:
            self.output.close()
        except Exception:  # noqa: BLE001
            pass

    # -- clock -------------------------------------------------------------------------------
    def heard_samples(self) -> float:
        now = time.monotonic()
        processed = self.output.processed_samples()
        if processed != self._last_processed:
            self._last_processed, self._last_progress = processed, now
        lat = self.output.latency_samples() + self.latency_ms * SAMPLE_RATE / 1000.0
        if not self._pending and processed >= self._written:
            # the device took everything: the tail drains through the output latency in real time
            lat = max(0.0, lat - (now - self._last_progress) * SAMPLE_RATE)
        return max(0.0, processed - lat)

    def chunk_at(self, pos: float) -> Optional[Queued]:
        for chunk in self._chunks:
            if chunk.s0 <= pos < chunk.s1:
                return chunk
        return None

    def level_at_position(self, pos: float) -> Optional[float]:
        chunk = self.chunk_at(pos)
        if chunk is None or not chunk.rms:
            return None
        idx = int((pos - chunk.s0) / (SAMPLE_RATE * 0.030))
        return chunk.rms[min(idx, len(chunk.rms) - 1)]

    def level_at(self, t: float, now: Optional[float] = None) -> Optional[float]:
        """RMS heard at monotonic time ``t`` (<= now). None: silence gap or nothing playing."""
        if not self._chunks:
            return None
        now = time.monotonic() if now is None else now
        pos = self.heard_samples() - max(0.0, now - t) * SAMPLE_RATE
        return self.level_at_position(pos)

    def progress(self) -> Optional[tuple[str, int, int, float]]:
        """(message_id, start, end, fraction heard) of the chunk being heard, or None."""
        pos = self.heard_samples()
        chunk = self.chunk_at(pos)
        if chunk is None:
            return None
        return chunk.message_id, chunk.start, chunk.end, (pos - chunk.s0) / max(1, chunk.s1 - chunk.s0)

    def heard_until(self, message_id: str) -> int:
        """Raw text offset of ``message_id`` that has been fully or partly heard."""
        pos = self.heard_samples()
        best = 0
        for chunk in self._chunks:
            if chunk.message_id != message_id:
                continue
            if pos >= chunk.s1:
                best = max(best, chunk.end)
            elif pos > chunk.s0:
                f = (pos - chunk.s0) / max(1, chunk.s1 - chunk.s0)
                best = max(best, chunk.start + int(f * (chunk.end - chunk.start)))
        return best

    def span(self) -> Optional[tuple[int, int]]:
        """(start, end) in the raw text of the chunk being heard; of the last one heard in a gap."""
        pos = self.heard_samples()
        return next(((c.start, c.end) for c in reversed(self._chunks) if pos > c.s0), None)

    @property
    def playing(self) -> bool:
        return self._started and not self._drained_sent

    @property
    def busy(self) -> bool:
        """Audio is queued that has not all been heard yet (audible or about to be)."""
        return not self._drained_sent

    # -- feeding ----------------------------------------------------------------------------
    def _feed(self) -> None:
        if not self._pending:
            return
        free = self.output.free_bytes()
        if free <= 0:
            return
        n = min(free - (free % BYTES_PER_SAMPLE), len(self._pending))
        if n <= 0:
            return
        written = self.output.write(bytes(self._pending[:n]))
        if written > 0:
            del self._pending[:written]

    def _tick(self) -> None:
        self._feed()
        pos = self.heard_samples()
        pid = self.playback_id
        if not self._started and self._chunks and pos >= self._chunks[0].s0 and self.output.processed_samples() > 0:
            self._started = True
            self.started.emit(pid)
            if pid != self.playback_id:
                return
        chunk = self.chunk_at(pos)
        if chunk is not None and chunk.key != self._current_key:
            self._current_key = chunk.key
            self.chunk_started.emit(chunk.key)
        # Drained: everything was heard, or the device took it all and its clock has stopped
        # (some drivers stop processedUSecs a few samples short of the end; without this the
        # utterance, and the header's "Speaking", never finished).
        stalled = (not self._pending and self.output.processed_samples() >= self._written - STALL_SLACK
                   and time.monotonic() - self._last_progress > STALL_S)
        if self._started and not self._pending and (pos >= self._written or stalled) and not self._drained_sent:
            self._drained_sent = True
            self._timer.stop()
            self.drained.emit(pid)
