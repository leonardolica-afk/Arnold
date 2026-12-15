"""A stand-in for arnold/voice/worker.py: same JSON-lines protocol, no models.

"speak" returns a short tone (24 kHz int16) whose length grows with the text, "transcribe"
returns a fixed sentence (or FAKE_VOICE_TRANSCRIPT). FAKE_VOICE_MODE=fail_speak makes every
speak request fail; FAKE_VOICE_MODE=no_tts loads recognition only.
"""
import base64
import json
import math
import os
import struct
import sys


def emit(payload):
    sys.stdout.write(json.dumps(payload, ensure_ascii=True) + "\n")
    sys.stdout.flush()


def tone(seconds, freq=220.0, db=-18.0):
    n = int(24000 * seconds)
    amp = 32767 * 10 ** (db / 20) * math.sqrt(2)
    return struct.pack(f"<{n}h", *(int(amp * math.sin(2 * math.pi * freq * i / 24000)) for i in range(n)))


def main():
    mode = os.environ.get("FAKE_VOICE_MODE", "")
    for line in sys.stdin:
        try:
            cmd = json.loads(line)
        except ValueError:
            emit({"event": "error", "message": "invalid JSON"})
            continue
        kind = cmd.get("cmd")
        if kind == "load":
            emit({"event": "ready", "stt": bool(cmd.get("whisper_dir")), "tts": mode != "no_tts" and bool(
                cmd.get("kokoro_dir")), "voices": ["am_michael", "pm_alex"], "load_s": 0.01, "threads": 1,
                "errors": []})
        elif kind == "speak":
            if mode == "fail_speak":
                emit({"event": "error", "id": cmd.get("id", ""), "kind": "speak", "message": "fake failure"})
                continue
            seconds = min(1.0, 0.05 + 0.01 * len(cmd.get("text", "")))
            emit({"event": "audio", "id": cmd["id"], "sr": 24000,
                  "pcm": base64.b64encode(tone(seconds)).decode("ascii"), "duration_s": seconds, "elapsed_s": 0.0})
        elif kind == "transcribe":
            text = os.environ.get("FAKE_VOICE_TRANSCRIPT", "hello from the fake worker")
            emit({"event": "transcript", "id": cmd["id"], "text": text, "language": "en", "duration_s": 1.0,
                  "elapsed_s": 0.0})
        elif kind == "shutdown":
            break


if __name__ == "__main__":
    main()
