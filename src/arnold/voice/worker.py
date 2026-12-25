"""Arnold's voice worker: speech recognition and synthesis in an isolated process.

Runs inside ``runtimes/venv-voice`` (``python -I worker.py``) and talks JSON lines over
stdin/stdout. It imports nothing from Arnold. Models are loaded only from the local,
verified files given in ``load`` (no network: HF_HUB_OFFLINE is set by the parent).

    -> {"cmd": "load", "whisper_dir": str, "kokoro_dir": str, "threads": int}
    <- {"event": "ready", "stt": bool, "tts": bool, "voices": [...], "load_s": float}
    -> {"cmd": "speak", "id": str, "text": str, "voice": str, "speed": float, "lang": str}
    <- {"event": "audio", "id": str, "sr": 24000, "pcm": base64 int16 mono, "duration_s", "elapsed_s"}
    -> {"cmd": "transcribe", "id": str, "pcm": base64 int16 16 kHz mono, "language": "" | "en" | "pt" ...}
    <- {"event": "transcript", "id": str, "text": str, "language": str, "duration_s", "elapsed_s"}
    -> {"cmd": "cancel_speech"}            drop every queued synthesis request
    -> {"cmd": "drop", "ids": [str]}       drop these queued synthesis requests
    -> {"cmd": "shutdown"}
    <- {"event": "error", "id"?: str, "message": str}

Synthesis and recognition each have their own thread, so a long sentence never delays a
transcription and stdin is always read promptly (cancellation takes effect at once).
"""
from __future__ import annotations

import base64
import json
import os
import queue
import sys
import threading
import time
from pathlib import Path

_out_lock = threading.Lock()


def emit(payload: dict) -> None:
    line = json.dumps(payload, ensure_ascii=True)
    with _out_lock:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


def ascii_espeak_data() -> str | None:
    """espeak-ng cannot open a data folder whose path has non-ASCII characters ("Área de Trabalho"):
    it then falls back to the path it was built with and exits the whole process. phonemizer resolves
    8.3 short names back to the long path, so the only fix is a copy in an ASCII-only folder (18 MB,
    once). None: use the packaged folder as it is."""
    import shutil

    import espeakng_loader

    src = Path(espeakng_loader.get_data_path())
    if str(src).isascii():
        return None
    for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("PROGRAMDATA", ""), os.environ.get("TEMP", "")):
        if not base or not base.isascii():
            continue
        dst = Path(base) / "Arnold" / "espeak-ng-data"
        try:
            if not (dst / "phontab").is_file():
                tmp = dst.with_name("espeak-ng-data.partial")
                shutil.rmtree(tmp, ignore_errors=True)
                shutil.copytree(src, tmp)
                shutil.rmtree(dst, ignore_errors=True)
                tmp.rename(dst)
            return str(dst)
        except OSError:
            continue
    raise RuntimeError("espeak-ng needs its data in a folder whose path has only ASCII characters, "
                       "and no such folder could be written")


class Voice:
    def __init__(self) -> None:
        self.whisper = None
        self.kokoro_sess = None
        self.tokenizer = None
        self.voices: dict = {}
        self.input_types: dict = {}
        self.speech_gen = 0                 # bumped by cancel_speech; older requests are dropped
        self.dropped: set = set()           # request ids dropped one by one (drop)
        self.tts_queue: queue.Queue = queue.Queue()
        self.stt_queue: queue.Queue = queue.Queue()

    # -- loading -----------------------------------------------------------------------
    def load(self, cmd: dict) -> None:
        t0 = time.perf_counter()
        threads = int(cmd.get("threads") or 0) or max(2, min(8, (os.cpu_count() or 4) // 2))
        stt = tts = False
        errors = []
        whisper_dir = cmd.get("whisper_dir") or ""
        if whisper_dir and Path(whisper_dir, "model.bin").is_file():
            try:
                from faster_whisper import WhisperModel

                self.whisper = WhisperModel(whisper_dir, device="cpu", compute_type="int8", cpu_threads=threads,
                                            local_files_only=True)
                stt = True
            except Exception as exc:  # noqa: BLE001 - reported to the parent
                errors.append(f"speech recognition: {exc}")
        kokoro_dir = cmd.get("kokoro_dir") or ""
        model = Path(kokoro_dir, "onnx", "model.onnx")
        if kokoro_dir and model.is_file():
            try:
                import numpy as np
                import onnxruntime as rt
                from kokoro_onnx.tokenizer import Tokenizer

                opts = rt.SessionOptions()
                opts.intra_op_num_threads = threads
                opts.inter_op_num_threads = 1
                self.kokoro_sess = rt.InferenceSession(str(model), opts, providers=["CPUExecutionProvider"])
                self.input_types = {i.name: i.type for i in self.kokoro_sess.get_inputs()}
                from kokoro_onnx.config import EspeakConfig

                self.tokenizer = Tokenizer(EspeakConfig(data_path=ascii_espeak_data()))
                for path in sorted(Path(kokoro_dir, "voices").glob("*.bin")):
                    self.voices[path.stem] = np.fromfile(path, dtype=np.float32).reshape(-1, 1, 256)
                tts = bool(self.voices)
                if tts:   # warm-up so the first real sentence is not slow
                    self._synthesize("Ready.", next(iter(self.voices)), 1.0, "en-us")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"speech synthesis: {exc}")
        emit({"event": "ready", "stt": stt, "tts": tts, "voices": sorted(self.voices),
              "load_s": round(time.perf_counter() - t0, 2), "threads": threads, "errors": errors,
              "pid": os.getpid()})

    # -- synthesis ------------------------------------------------------------------------
    def _synthesize(self, text: str, voice: str, speed: float, lang: str):
        import numpy as np

        style_bank = self.voices.get(voice) if voice in self.voices else next(iter(self.voices.values()))
        phonemes = self.tokenizer.phonemize(text, lang)
        pieces = []
        # Kokoro's context is 510 tokens; split long phoneme strings at punctuation
        chunks, current = [], ""
        for part in _split_keep(phonemes):
            if len(current) + len(part) > 480 and current:
                chunks.append(current)
                current = part
            else:
                current += part
        if current.strip():
            chunks.append(current)
        for chunk in chunks:
            tokens = self.tokenizer.tokenize(chunk)[:508]
            if not tokens:
                continue
            style = style_bank[min(len(tokens), len(style_bank) - 1)]
            ids = np.array([[0, *tokens, 0]], dtype=np.int64)
            speed_type = np.int32 if "int" in self.input_types.get("speed", "") else np.float32
            inputs = {"input_ids" if "input_ids" in self.input_types else "tokens": ids,
                      "style": np.asarray(style, dtype=np.float32),
                      "speed": np.array([speed], dtype=speed_type)}
            pieces.append(self.kokoro_sess.run(None, inputs)[0].reshape(-1))
        if not pieces:
            return np.zeros(0, dtype=np.float32)
        audio = np.concatenate(pieces).astype(np.float32)
        return _trim(audio)

    def drop(self, ids: list) -> None:
        self.dropped.update(str(i) for i in ids)

    def wanted(self, gen: int, req: str) -> bool:
        """Is a synthesis request still wanted (not cancelled with all the others, nor dropped by itself)?"""
        return gen == self.speech_gen and req not in self.dropped

    def tts_loop(self) -> None:
        import numpy as np

        while True:
            item = self.tts_queue.get()
            if item is None:
                return
            gen, cmd = item
            req = cmd.get("id", "")
            if not self.wanted(gen, req):
                self.dropped.discard(req)
                continue
            try:
                t0 = time.perf_counter()
                speed = min(2.0, max(0.5, float(cmd.get("speed") or 1.0)))
                audio = self._synthesize(str(cmd.get("text", "")), str(cmd.get("voice", "")), speed,
                                         str(cmd.get("lang") or "en-us"))
                if not self.wanted(gen, req):
                    self.dropped.discard(req)
                    continue
                pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
                emit({"event": "audio", "id": req, "sr": 24000, "pcm": base64.b64encode(pcm).decode("ascii"),
                      "duration_s": round(len(audio) / 24000.0, 3), "elapsed_s": round(time.perf_counter() - t0, 3)})
            except Exception as exc:  # noqa: BLE001
                emit({"event": "error", "id": req, "kind": "speak", "message": str(exc)[:300]})

    # -- recognition ------------------------------------------------------------------------
    def stt_loop(self) -> None:
        import numpy as np

        while True:
            cmd = self.stt_queue.get()
            if cmd is None:
                return
            req = cmd.get("id", "")
            try:
                t0 = time.perf_counter()
                raw = base64.b64decode(cmd.get("pcm", ""))
                audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
                language = (cmd.get("language") or "").strip() or None
                segments, info = self.whisper.transcribe(audio, language=language, beam_size=1, vad_filter=False,
                                                         condition_on_previous_text=False, without_timestamps=True)
                text = " ".join(s.text.strip() for s in segments).strip()
                emit({"event": "transcript", "id": req, "text": text, "language": info.language,
                      "probability": round(float(info.language_probability), 3),
                      "duration_s": round(len(audio) / 16000.0, 3), "elapsed_s": round(time.perf_counter() - t0, 3)})
            except Exception as exc:  # noqa: BLE001
                emit({"event": "error", "id": req, "kind": "transcribe", "message": str(exc)[:300]})


def _split_keep(phonemes: str) -> list[str]:
    out, current = [], ""
    for ch in phonemes:
        current += ch
        if ch in ".,!?;:":
            out.append(current)
            current = ""
    if current:
        out.append(current)
    return out


def _trim(audio, threshold: float = 0.004, pad: int = 1200):
    """Trim leading/trailing near-silence (keeps a short natural pad)."""
    import numpy as np

    idx = np.flatnonzero(np.abs(audio) > threshold)
    if idx.size == 0:
        return audio[:0]
    start = max(0, int(idx[0]) - pad)
    end = min(len(audio), int(idx[-1]) + pad)
    return audio[start:end]


def main() -> int:
    voice = Voice()
    workers = []
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            cmd = json.loads(line)
        except ValueError:
            emit({"event": "error", "message": "invalid JSON"})
            continue
        kind = cmd.get("cmd")
        if kind == "load":
            voice.load(cmd)
            if voice.kokoro_sess is not None:
                t = threading.Thread(target=voice.tts_loop, daemon=True)
                t.start()
                workers.append(t)
            if voice.whisper is not None:
                t = threading.Thread(target=voice.stt_loop, daemon=True)
                t.start()
                workers.append(t)
        elif kind == "speak":
            if voice.kokoro_sess is None:
                emit({"event": "error", "id": cmd.get("id", ""), "kind": "speak",
                      "message": "Speech synthesis is not loaded."})
            else:
                voice.tts_queue.put((voice.speech_gen, cmd))
        elif kind == "cancel_speech":
            voice.speech_gen += 1
        elif kind == "drop":
            voice.drop(cmd.get("ids") or [])
        elif kind == "transcribe":
            if voice.whisper is None:
                emit({"event": "error", "id": cmd.get("id", ""), "kind": "transcribe",
                      "message": "Speech recognition is not loaded."})
            else:
                voice.stt_queue.put(cmd)
        elif kind == "shutdown":
            break
    voice.tts_queue.put(None)
    voice.stt_queue.put(None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
