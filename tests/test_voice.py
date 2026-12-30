"""Voice: segmentation, levels, the playback clock, the worker protocol and the speech director.

The worker is tests/fakes/fake_voice_worker.py (same JSON-lines protocol as the real one, no
models), the speaker is the clock-driven FakeOutput (ARNOLD_AUDIO_OUTPUT=fake in conftest).
Nothing here is real speech: the real round trip is scripts-level and user-triggered.
"""
from __future__ import annotations

import math
import struct
import sys
from types import SimpleNamespace

import pytest

from arnold.voice import levels as L
from arnold.voice.segmenter import SpeechSegmenter, looks_portuguese, speakable
from helpers import FAKES, FakeRuntime, pump, wait_until


# -- segmentation ----------------------------------------------------------------------------------
def stream(text: str, step: int = 3) -> list:
    seg = SpeechSegmenter()
    chunks = []
    for i in range(step, len(text) + step, step):
        chunks += seg.feed(text[:i], final=i >= len(text))
    return chunks


def test_streamed_sentences_become_ordered_chunks_with_raw_spans():
    text = "Sure. I checked the logs, e.g. the start-up ones. Nothing broke!\nNext line here."
    chunks = stream(text)
    assert [c.index for c in chunks] == list(range(len(chunks)))
    assert chunks[0].text == "Sure."                          # the first sentence goes out at once
    # no split on the abbreviation (raw span), and the voice says the words, not the letters "e g"
    assert any("e.g. the start-up ones." in text[c.start:c.end] for c in chunks)
    assert any("for example the start-up ones." in c.text for c in chunks)
    for c in chunks:
        assert speakable(text[c.start:c.end]) == c.text
    assert chunks[-1].end == len(text)
    covered = " ".join(text[c.start:c.end] for c in chunks)
    assert covered.split() == text.split()                    # every word spoken once (bare newlines are not)


def test_fences_and_markdown_are_not_read_aloud():
    text = "Here is the map:\n```diagram\n{\"title\": \"x\"}\n```\nIt has **four** parts."
    said = [c.text for c in stream(text, 5)]
    assert said == ["Here is the map:", "It has four parts."]


def test_a_sentence_is_held_until_its_end_is_certain():
    seg = SpeechSegmenter()
    assert seg.feed("Hello there") == []
    assert [c.text for c in seg.feed("Hello there. How")] == ["Hello there."]
    assert [c.text for c in seg.feed("Hello there. How are you?", final=True)] == ["How are you?"]


@pytest.mark.parametrize("lang, raw, said", [
    # markdown and symbols are never read as characters
    ("en", "**Bold** and *italic* and `code` and ~~strike~~.", "Bold and italic and code and strike."),
    ("en", "# Title\n## Sub\nText here.", "Title. Sub. Text here."),
    ("en", "Steps:\n1. Boil water\n2. Add salt", "Steps: Boil water. Add salt"),
    ("en", "Input -> Process -> Output", "Input to Process to Output"),
    ("en", "A => B, C <- D, E <-> F", "A, so B, C from D, E and F"),
    ("en", "Great job! \U0001F389\U0001F680 Keep going.", "Great job! Keep going."),
    ("en", "See [the docs](https://example.com) or https://foo.bar/baz.", "See the docs or link"),
    ("en", "| Country | GDP |\n|---|---|\n| Brazil | 2.1 |\n| Mexico | 1.8 |", "Country, GDP. Brazil, 2.1. Mexico, 1.8."),
    ("en", "> A quote here.\n---\nAfter rule.", "A quote here. After rule."),
    ("en", "Note[1] and footnote[^2].", "Note and footnote."),
    ("en", "• First\n• Second\n✓ Done", "First. Second. Done"),
    # numbers, units, money and math are said as words
    ("en", "Growth was ~5% (2020-2021) vs. 3% before.", "Growth was about 5 percent, 2020 to 2021, versus 3 percent before."),
    ("en", "It is 3 x 4 = 12 and 10 / 2 = 5.", "It is 3 times 4 equals 12 and 10 over 2 equals 5."),
    ("en", "Temperature: 25 °C, or 77°F; the angle is 90°.",
     "Temperature: 25 degrees Celsius, or 77 degrees Fahrenheit; the angle is 90 degrees."),
    ("en", "Speed: 120 km/h; area 9.8 km²; mass 70kg.",
     "Speed: 120 kilometers per hour; area 9.8 square kilometers; mass 70 kilograms."),
    ("en", "The cost is $1.5B and €200 per month.", "The cost is 1.5 billion dollars and 200 euros per month."),
    ("en", "It costs $5. Then $1,200,000 more.", "It costs 5 dollars. Then 1,200,000 dollars more."),
    ("en", "Use $x^2 + y^2 = z^2$ and \\frac{a}{b}.", "Use x squared plus y squared equals z squared and a over b."),
    ("en", "Item #3 is ≥ 10 and ≤ 20, ≠ 15, ± 2.",
     "Item number 3 is at least 10 and at most 20, is not 15, plus or minus 2."),
    ("en", "The value is −5 and 5 - 3 = 2.", "The value is minus 5 and 5 minus 3 equals 2."),
    ("en", "The O(n log n) algorithm.", "The O of n log n algorithm."),
    ("en", "Rock & roll.", "Rock and roll."),
    ("en", "He said \"hello\" and 'goodbye'. It's fine.", "He said hello and goodbye. It's fine."),
    # Portuguese voice: the same symbols in Portuguese words
    ("pt", "A temperatura é 25 °C e a velocidade 80 km/h, ex.: 10–20%.",
     "A temperatura é 25 graus Celsius e a velocidade 80 quilômetros por hora, por exemplo 10 a 20 por cento."),
    ("pt", "Custa R$ 5 mil, cerca de ~30% a mais; Brasil → Argentina.",
     "Custa 5 mil reais, cerca de 30 por cento a mais; Brasil para Argentina."),
])
def test_the_voice_says_words_not_symbols(lang, raw, said):
    assert speakable(raw, lang) == said


def test_the_segmenter_speaks_symbols_in_the_voice_language():
    seg = SpeechSegmenter("pt-br")
    chunks = seg.feed("A taxa subiu ~5% em 2023 → 2024.", final=True)
    assert [c.text for c in chunks] == ["A taxa subiu cerca de 5 por cento em 2023 para 2024."]


def test_language_hint():
    assert looks_portuguese("Bom dia, eu sou o Arnold e estou pronto para isso.")
    assert not looks_portuguese("Good morning, I am Arnold and this is ready.")


# -- levels --------------------------------------------------------------------------------------------
def tone(db: float, seconds: float = 0.5, rate: int = 24000, channels: int = 1, invert_right: bool = False):
    amp = 32767 * 10 ** (db / 20) * math.sqrt(2)
    out = []
    for i in range(int(rate * seconds)):
        v = int(amp * math.sin(2 * math.pi * 220 * i / rate))
        out.append(v)
        if channels == 2:
            out.append(-v if invert_right else v)
    return struct.pack(f"<{len(out)}h", *out)


@pytest.mark.parametrize("db", [-36.0, -24.0, -12.0])
def test_rms_windows_measure_dbfs(db):
    windows = L.rms_windows(tone(db), 24000, 30.0)
    assert len(windows) == 17                                 # 16 full 30 ms windows + the remainder
    full = windows[:16]
    assert L.dbfs(sum(full) / len(full)) == pytest.approx(db, abs=0.3)


def test_opposite_phase_stereo_is_not_silence():
    windows = L.rms_windows(tone(-24.0, channels=2, invert_right=True), 24000, 30.0, channels=2)
    assert L.dbfs(windows[3]) == pytest.approx(-24.0, abs=0.3)


def test_gain_and_mute():
    pcm = tone(-12.0)
    assert L.apply_gain(pcm, 0.0) == bytes(len(pcm))
    half = L.rms_windows(L.apply_gain(pcm, 0.5), 24000, 30.0)
    assert L.dbfs(half[2]) == pytest.approx(-18.0, abs=0.3)


# -- the playback clock ------------------------------------------------------------------------------------
def test_player_reports_what_was_heard_and_rejects_stale_audio(qapp):
    from arnold.voice.playback import AudioPlayer, FakeOutput

    player = AudioPlayer(FakeOutput(), latency_ms=0.0)
    started, drained = [], []
    player.started.connect(started.append)
    player.drained.connect(drained.append)
    pid = player.begin()
    assert player.enqueue("a", "m1", 0, 10, tone(-24.0, 0.3), pid)
    assert player.enqueue("b", "m1", 10, 30, tone(-24.0, 0.3), pid)
    assert not player.enqueue("c", "m1", 30, 40, tone(-24.0, 0.3), pid - 1)   # stale id
    assert wait_until(qapp, lambda: started == [pid], 2)
    pump(qapp, 0.15)
    heard = player.heard_until("m1")
    assert 0 < heard < 10
    level = player.level_at(__import__("time").monotonic())
    assert level is not None and L.dbfs(level) == pytest.approx(-24.0, abs=0.5)
    assert wait_until(qapp, lambda: drained == [pid], 3)
    assert player.heard_until("m1") == 30
    player.stop()
    assert player.level_at(__import__("time").monotonic()) is None
    assert not player.enqueue("late", "m1", 0, 1, tone(-24.0, 0.1), pid)     # nothing resurrects it


def test_a_busy_gui_thread_does_not_interrupt_the_voice(qapp):
    # Resizing the window blocks the GUI thread that feeds the speaker (Windows' modal size loop
    # repaints on every step): the voice stopped mid-word with a 120 ms device buffer.
    from arnold.voice.playback import DEVICE_BUFFER_S, SAMPLE_RATE, AudioPlayer, FakeOutput

    assert DEVICE_BUFFER_S >= 1.0
    now = {"t": 100.0}
    player = AudioPlayer(FakeOutput(clock=lambda: now["t"], buffer_samples=int(SAMPLE_RATE * DEVICE_BUFFER_S)),
                         latency_ms=0.0)
    pid = player.begin()
    assert player.enqueue("a", "m1", 0, 40, tone(-24.0, 2.0), pid)      # 2 s of speech
    player._timer.stop()                                                 # GUI thread blocked: nothing is fed
    now["t"] += 0.8
    assert player.heard_samples() / SAMPLE_RATE == pytest.approx(0.8, abs=0.02)   # it played on, on time
    player.stop()


def test_speech_finishes_when_the_device_clock_stops_short_of_the_end(qapp, monkeypatch):
    # Some drivers stop processedUSecs a few samples before the end: the utterance never
    # drained and the header said "Speaking" forever.
    from arnold.voice import playback as P

    now = {"t": 100.0}
    monkeypatch.setattr(P.time, "monotonic", lambda: now["t"])

    class Short(P.FakeOutput):
        def processed_samples(self):
            return max(0, super().processed_samples() - 120)

    player = P.AudioPlayer(Short(clock=lambda: now["t"], buffer_samples=P.SAMPLE_RATE * 3), latency_ms=0.0)
    drained = []
    player.drained.connect(drained.append)
    pid = player.begin()
    assert player.enqueue("a", "m1", 0, 10, tone(-24.0, 1.0), pid)
    player._timer.stop()
    for _ in range(200):                      # 2 s of 10 ms ticks
        now["t"] += 0.01
        player._tick()
    assert drained == [pid] and not player.playing


# -- the worker protocol ---------------------------------------------------------------------------------------
@pytest.fixture
def fake_worker(monkeypatch):
    from arnold.voice import models as VM
    from arnold.voice import service as S

    monkeypatch.setattr(S, "worker_argv", lambda: (sys.executable, ["-I", str(FAKES / "fake_voice_worker.py")]))
    monkeypatch.setattr(VM, "installed", lambda _model: True)
    return S


def test_voice_service_reports_missing_runtime_honestly(qapp):
    from arnold.core.config import ConfigStore
    from arnold.voice.service import VoiceService

    voice = VoiceService(ConfigStore())
    assert voice.state == "not_installed" and "setup_runtimes.py --voice" in voice.describe()
    ok, message = voice.start()
    assert not ok and voice.speak("hi", "am_michael", "en-us") == "" and not voice.output_enabled
    voice.shutdown()


def test_voice_service_round_trip_with_the_fake_worker(qapp, fake_worker):
    from arnold.core.config import ConfigStore

    voice = fake_worker.VoiceService(ConfigStore())
    audio, texts = [], []
    voice.audio_ready.connect(lambda req, pcm: audio.append((req, len(pcm))))
    voice.transcript_ready.connect(lambda req, event: texts.append((req, event["text"])))
    ok, _ = voice.start()
    assert ok and wait_until(qapp, lambda: voice.state == "ready", 15)
    assert voice.tts and voice.stt and voice.output_enabled
    req = voice.speak("Hello there.", "am_michael", "en-us")
    assert wait_until(qapp, lambda: audio, 10) and audio[0][0] == req and audio[0][1] > 0
    treq = voice.transcribe(tone(-20.0, 0.5, rate=16000), "")
    assert wait_until(qapp, lambda: texts, 10) and texts[0] == (treq, "hello from the fake worker")
    voice.shutdown()


@pytest.mark.parametrize("turned_on", ["voice.input", "voice.output"])
def test_a_voice_switch_turned_on_while_the_worker_runs_loads_its_model(qapp, fake_worker, turned_on):
    from arnold.core.config import ConfigStore

    other = "voice.output" if turned_on == "voice.input" else "voice.input"
    config = ConfigStore()
    config.set(turned_on, False)
    config.set(other, True)
    voice = fake_worker.VoiceService(config)
    assert voice.start()[0] and wait_until(qapp, lambda: voice.state == "ready", 15)
    assert (voice.stt, voice.tts) == ((False, True) if turned_on == "voice.input" else (True, False))
    config.set(turned_on, True)                      # the Settings / Overview switch
    assert wait_until(qapp, lambda: voice.state == "ready" and voice.stt and voice.tts, 15), voice.describe()
    config.set(turned_on, False)                     # and off again: that model is dropped
    assert wait_until(qapp, lambda: voice.state == "ready" and (voice.stt, voice.tts) == (
        (False, True) if turned_on == "voice.input" else (True, False)), 15), voice.describe()
    voice.shutdown()


# -- one conversation across voice and text ------------------------------------------------------------------------
@pytest.fixture
def talk(qapp, fake_worker, fake_openai, keyring_backend):
    from arnold.chat import ChatSession
    from arnold.core import tasks as T
    from arnold.core.config import ConfigStore
    from arnold.core.conversations import ConversationStore
    from arnold.core.credentials import CredentialStore
    from arnold.core.identity import Brain
    from arnold.voice.director import SpeechDirector

    cfg = ConfigStore()
    cfg.set("reasoning.mode", "local")
    s = SimpleNamespace(config=cfg, credentials=CredentialStore(backend=keyring_backend), brain=Brain(),
                        conversations=ConversationStore(), tasks=T.TaskStore(),
                        runtime=FakeRuntime(fake_openai.url, ready=True))
    s.voice = fake_worker.VoiceService(cfg)
    s.chat = ChatSession(s)
    s.speech = SpeechDirector(s)
    s.voice.start()
    assert wait_until(qapp, lambda: s.voice.state == "ready", 15)
    events = []
    s.speech.speech_started.connect(lambda pid, levels: events.append(("start", pid)))
    s.speech.speech_finished.connect(lambda pid: events.append(("end", pid)))
    yield SimpleNamespace(s=s, server=fake_openai, events=events)
    s.voice.shutdown()


def test_a_reply_is_spoken_in_order_and_the_highlight_follows_playback(qapp, talk):
    s = talk.s
    talk.server.reply = "Sure thing. This is the second sentence of the answer. And here is a third one."
    heard = []
    assert s.chat.send("talk to me")
    reply_id = s.chat.conversation.messages[-1]["id"]
    assert wait_until(qapp, lambda: talk.events[:1] and talk.events[0][0] == "start", 15)
    while ("end", talk.events[0][1]) not in talk.events:
        value = s.speech.heard_until(reply_id)
        if value is not None:
            heard.append(value)
        pump(qapp, 0.02)
        assert len(heard) < 2000
    assert heard and heard == sorted(heard)                  # the highlight only moves forward
    assert 0 <= heard[0] < len(talk.server.reply)
    assert s.speech.heard_until(reply_id) is None             # finished: the whole text at full opacity
    roles = [m["role"] for m in s.chat.conversation.messages]
    assert roles == ["user", "assistant"]


def test_repeat_speaks_a_finished_reply_again_from_the_start(qapp, talk):
    s = talk.s
    talk.server.reply = "First sentence of the reply. A second one follows here."
    assert s.chat.send("talk to me")
    reply_id = s.chat.conversation.messages[-1]["id"]
    assert wait_until(qapp, lambda: ("end", talk.events[0][1]) in talk.events if talk.events else False, 20)
    assert s.speech.heard_until(reply_id) is None
    first = len(talk.events)
    assert s.speech.replay(reply_id)
    assert wait_until(qapp, lambda: len(talk.events) >= first + 1 and talk.events[first][0] == "start", 15)
    assert s.speech.heard_until(reply_id) is not None and s.speech.heard_until(reply_id) < 20   # from the start
    assert wait_until(qapp, lambda: talk.events[-1][0] == "end" and len(talk.events) == first + 2, 20)
    user_id = s.chat.conversation.messages[0]["id"]
    assert not s.speech.replay(user_id) and not s.speech.replay("missing")


def test_a_spoken_request_is_sent_exactly_once(qapp, talk):
    s = talk.s
    transcripts = []
    s.voice.transcript_ready.connect(lambda req, event: transcripts.append((req, event)))
    s.speech._on_recording(tone(-20.0, 0.5, rate=16000))      # what the mic recorder hands over
    assert wait_until(qapp, lambda: transcripts, 10)
    req, event = transcripts[0]
    s.voice.transcript_ready.emit(req, event)                 # a repeated final callback
    assert wait_until(qapp, lambda: not s.chat.busy and len(s.chat.conversation.messages) == 2, 15)
    users = [m for m in s.chat.conversation.messages if m["role"] == "user"]
    assert len(users) == 1 and users[0]["content"] == "hello from the fake worker" and users[0]["via"] == "voice"


def test_stop_silences_at_once_and_late_audio_is_ignored(qapp, talk):
    s = talk.s
    talk.server.reply = "One sentence here. " * 12
    assert s.chat.send("go")
    assert wait_until(qapp, lambda: talk.events[:1], 15)
    s.speech.stop_speaking()
    assert ("end", talk.events[0][1]) in talk.events and not s.speech.speaking
    s.speech._on_audio("s999", tone(-12.0, 0.2))             # a late chunk after Stop
    assert not s.voice.player._chunks and s.speech.level_at(__import__("time").monotonic()) is None


def test_failed_synthesis_never_pretends_to_speak(qapp, talk, monkeypatch):
    s = talk.s
    s.voice.shutdown()
    monkeypatch.setenv("FAKE_VOICE_MODE", "fail_speak")
    s.voice._proc = None
    s.voice.state = ""
    s.voice.start()
    assert wait_until(qapp, lambda: s.voice.state == "ready", 15)
    assert s.chat.send("hi")
    reply = s.chat.conversation.messages[-1]
    assert wait_until(qapp, lambda: not s.chat.busy, 15)
    pump(qapp, 0.5)
    assert not any(kind == "start" for kind, _ in talk.events)
    assert s.speech.heard_until(reply["id"]) is None          # text shown in full, nothing "spoken"
