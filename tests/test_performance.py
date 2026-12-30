"""Arnold's own performance: what to expect, the score, the causes, the log, the notice, the answer and the tests."""
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
from helpers import pump, wait_until
from PySide6.QtCore import QObject, Signal
from test_monitor_panel import window  # noqa: F401 - the window fixture

from arnold.core import performance as P
from arnold.core.performance import Log, Sample
from arnold.visual.spec import checked_proposal

GPU = "NVIDIA GeForce RTX 4070 Ti"
MODEL = {"key": "m", "filename": "Qwen3.8-27B-IQ2.gguf", "quant": "IQ2", "size": 7.8e9, "parameters": 27e9, "n_layers": 64, "context_length": 32768}
SLOW = Sample(key="m", tok_s=2.7, first_word_s=76.0, thought_s=46.0, limit_s=45, layers_on=13, layers=65, target=42.0, expected=3.0, vram_used_mb=9000, vram_total_mb=12282, vram_others_mb=6500, spilled_mb=100)


def ids(issues):
    return [i.id for i in issues]


# -- what to expect ---------------------------------------------------------------------------------------------------
def test_less_of_the_model_on_the_card_is_expected_to_be_slower():
    whole, part = P.expected([], MODEL, GPU, 1.0), P.expected([], MODEL, GPU, 0.2)
    assert 30 < whole < 50 and 3 < part < 6
    seen = [replace(SLOW, tok_s=x, layers_on=13) for x in (2.6, 2.7, 2.9)]
    assert P.expected(seen, MODEL, GPU, 0.2) == 2.7 and P.expected(seen, MODEL, GPU, 1.0) == whole      # measured there, calculated elsewhere


def test_the_target_is_the_best_that_was_ever_measured():
    assert P.target([], MODEL, GPU, 11000, 8192, bench=42.0) == 42.0
    assert P.target([replace(SLOW)], MODEL, GPU, 11000, 8192) > 30              # one slow reply does not become the goal
    assert P.best_seen([replace(SLOW, tok_s=x) for x in (10, 11, 12, 13, 90)], "m") == 13


def test_the_score_falls_with_slowness_and_waiting():
    good, bad = replace(SLOW, tok_s=42, first_word_s=1.5), SLOW
    assert P.score(good) == 100 and P.score(bad) < 10 and P.score(Sample()) is None
    assert P.score(good) > P.score(replace(good, first_word_s=10)) > P.score(replace(good, first_word_s=30, tok_s=20))


# -- what is wrong ----------------------------------------------------------------------------------------------------
def test_a_model_off_the_card_is_named_with_its_cause_and_its_cure():
    other = P.diagnose(SLOW, fits_now=0.2)
    assert ids(other) == ["placement", "thinking"] and "13 of the model's 65" in other[0].text and "6.3 GB" in other[0].text and not other[0].action
    room = P.diagnose(SLOW, fits_now=0.95)
    assert ids(room)[0] == "room" and room[0].action == "reload" and "42 tokens" in room[0].said() and "42 tokens por segundo" in room[0].said(True)


def test_a_few_missing_layers_count_when_the_speed_shows_it():
    few = replace(SLOW, layers_on=48, layers=53, tok_s=13.0, target=32.0, expected=13.0, vram_others_mb=2500)
    assert ids(P.diagnose(few, fits_now=0.95))[0] == "placement" and ids(P.diagnose(few, fits_now=1.0))[0] == "room"
    assert "placement" not in ids(P.diagnose(replace(few, tok_s=28.0)))                   # it costs nothing one can feel
    assert "placement" not in ids(P.diagnose(replace(few, tok_s=None)))                   # and before the first reply nobody knows
    assert P.missing_mb(48, 53, 9600.0) == 1000.0 and P.missing_mb(0, 53, 100.0) == float("inf")


@pytest.mark.parametrize("change, found", [
    ({}, []), ({"tok_s": 12.0}, ["slower"]), ({"hot": True}, ["hot"]), ({"ram": 0.97}, ["memory"]), ({"spilled_mb": 900, "vram_used_mb": 12100}, ["overfull"]),
    ({"thought_s": 147.0, "first_word_s": 157.0}, ["overrun"]), ({"first_word_s": 46.0, "thought_s": 40.0}, ["thinking"]), ({"first_word_s": 40.0, "thought_s": 3.0}, [])])
def test_each_cause_is_found_alone_and_a_healthy_reply_has_none(change, found):
    healthy = Sample(key="m", tok_s=40, first_word_s=3, limit_s=45, layers_on=65, layers=65, target=42, expected=41, vram_used_mb=9000, vram_total_mb=12282, ram=0.5, gpu_temp_c=70)
    assert ids(P.diagnose(replace(healthy, **change))) == found


# -- the log ----------------------------------------------------------------------------------------------------------
def test_the_log_survives_a_restart_and_a_broken_line(tmp_path, monkeypatch):
    log = Log(tmp_path / "p.jsonl")
    log.add(replace(SLOW, issues=("placement",)))
    with log.path.open("a", encoding="utf-8") as f:
        f.write('{"tok_s": \n[]\n{"unknown": 1, "tok_s": 5}\n')
    again = Log(log.path).samples
    assert again[0] == replace(SLOW, issues=("placement",)) and [s.tok_s for s in again] == [2.7, 5]
    monkeypatch.setattr(P, "KEEP", 4)
    for _ in range(9):
        log.add(SLOW)
    assert len(Log(log.path).samples) == 4 and len(log.path.read_text(encoding="utf-8").splitlines()) == 4


# -- being asked ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, what", [
    ("how is your performance?", "tell"), ("Why are you so slow today?", "tell"), ("How fast are you running?", "tell"), ("how many tokens per second do you write?", "tell"), ("por que você está tão lento?", "tell"),
    ("como está o seu desempenho?", "tell"), ("run a performance test", "test"), ("test yourself", "test"), ("faça um teste de velocidade", "test"),
    ("how fast is light?", ""), ("tell me about your performance at the theatre", ""), ("what is the performance of this car?", ""), ("what do you think of the company's performance?", ""), ("write a test for my function", ""), ("hello", "")])
def test_only_a_question_about_himself_is_answered_from_the_log(text, what):
    assert P.wants(text) == what


def test_the_answer_says_only_what_was_measured():
    assert "not measured" in P.words([])
    rows = [replace(SLOW, at=1.7e9 + 600 * i, score=6, name="Qwen3.8 27B IQ2") for i in range(5)] + [replace(SLOW, at=1.7e9 + 9000, tok_s=40.0, first_word_s=3.0, score=93, name="Qwen3.8 27B IQ2")]
    en, pt = P.words(rows, now=P.diagnose(SLOW, 0.95)), P.words([*rows[:-1], replace(rows[-1], first_word_s=3.5)], True)
    assert "93 of 100" in en and "better than usual (6)" in en and "Load" not in en and "- Only 13" in en
    assert "93 de 100" in pt and "3,5 segundos" in pt
    board = checked_proposal(P.visual([*rows, replace(rows[0], name="Other 4B", key="o")]))
    assert [p["kind"] for p in board["panels"]] == ["plot", "plot", "compare"] and P.visual(rows[:1]) is None
    assert checked_proposal(P.visual(rows, True))["title"] == "Meu desempenho"


# -- in the window ----------------------------------------------------------------------------------------------------
@pytest.fixture
def loaded(window, monkeypatch):
    """The window's services with a model that sits badly on the card."""
    s = window.s
    monkeypatch.setattr(s.runtime, "model", MODEL)
    monkeypatch.setattr(type(s.runtime), "model_key", property(lambda _r: "m"), raising=False)
    s.runtime.load_info, s.runtime.n_ctx = {"gpu_layers": "13/65"}, 8192
    s.hardware = SimpleNamespace(best_gpu=SimpleNamespace(name=GPU, vram_total_mb=12282), ram_total_mb=98000, ram_available_mb=50000, gpus=[])
    s.config.set("models.bench", [{"key": "m", "tok_s": 42.0}])
    return s


def reply(s, **more):
    s.chat.allowed_s = 45.0
    m = s.chat.conversation.add("assistant", "x", status="ok", **{"endpoint_kind": "local", "tokens_per_s": 2.7, "first_token_s": 2.0, "thought_s": 44.0, "route": {"first_word_s": 52.0}, **more})
    s.chat.busy_changed.emit(True)
    s.chat.busy_changed.emit(False)
    return m


def test_a_reply_is_measured_kept_and_a_problem_told_once(qapp, window, loaded):
    s, before = loaded, len(window.s.notices.items())
    reply(s)
    last = s.selfwatch.log.samples[-1]
    assert (last.tok_s, last.first_word_s, last.layers_on, last.target) == (2.7, 52.0, 13, 42.0) and last.score < 15 and "placement" in last.issues
    told = s.notices.items()[0]
    assert told.source == "performance" and "13 of the model's 65" in told.detail
    reply(s)
    assert len(s.notices.items()) == before + 1 and len(s.selfwatch.log.samples) == 2           # measured again, not told again
    text = s.selfwatch.log.path.read_text(encoding="utf-8")
    assert "content" not in text and set(json.loads(text.splitlines()[0])) <= P._FIELDS
    assert window.open_target(told.target) and window.monitor.is_open
    pump(qapp, 0.05)
    assert window.monitor.replies.minimumSizeHint().width() <= 330
    assert "of 100" in window.monitor.replies.mark.text() and "2.7 tokens a second" in window.monitor.replies.line.text()


def test_replies_of_the_small_model_and_of_an_api_are_not_scored(window, loaded):
    reply(loaded, by="cortex")
    reply(loaded, endpoint_kind="api")
    assert loaded.selfwatch.log.samples == []


def test_a_bad_place_is_told_when_the_model_comes_up(window, loaded):
    loaded.runtime.ready.emit()
    assert [n.source for n in loaded.notices.items()].count("performance") == 1 and ids(loaded.selfwatch.issues) == ["placement"]
    assert loaded.selfwatch.log.samples == []                                               # nothing was written yet


def test_asked_in_the_chat_he_answers_from_the_log_without_a_model(window, loaded):
    reply(loaded)
    reply(loaded, tokens_per_s=10.0)
    assert loaded.chat.send("why are you so slow?") is True and not loaded.chat.busy
    said = loaded.chat.conversation.messages[-1]
    assert "tokens a second" in said["content"] and said["visual"]["spec"]["title"] == "My performance"


# -- the test on order ------------------------------------------------------------------------------------------------
class Client(QObject):
    sent: list = []

    def send(self, _endpoint, messages, **kw):
        class Request(QObject):
            finished = Signal(dict)

            def cancel(self):
                pass
        r = Request(self)
        Client.sent.append(kw["max_tokens"])
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, r, lambda: r.finished.emit({"ok": True, "text": "x", "first_token_s": 0.4, "timings": {"predicted_per_second": 20.0, "prompt_per_second": 900.0}}))
        return r


@pytest.fixture
def test_bed(loaded, monkeypatch):
    Client.sent = []
    monkeypatch.setattr(loaded.runtime, "is_ready", lambda: True)
    monkeypatch.setattr("arnold.llm.endpoints.resolve", lambda *a: SimpleNamespace(kind="local"))
    loaded.selftest._make = Client
    return loaded


def test_a_test_measures_and_is_kept_as_one(qapp, window, test_bed):
    s, done = test_bed, []
    s.selftest.finished.connect(done.append)
    assert s.selftest.start() == (True, "") and s.selftest.start()[0] is False
    assert wait_until(qapp, lambda: done, 5) and done[0]["ok"] and Client.sent == [96, 8, 96]
    last = s.selfwatch.log.samples[-1]
    assert (last.source, last.tok_s, last.prompt_tok_s, last.first_token_s) == ("test", 20.0, 900.0, 0.4)
    assert "Writes 20 and reads 900" in window.monitor.replies.state.text() and window.monitor.replies.btn_test.text() == "Test now"


def test_comparing_levels_puts_the_dial_back(qapp, window, test_bed, monkeypatch):
    s, done, loads = test_bed, [], []

    def reload():
        loads.append(s.governor.level.id)
        s.runtime.ready.emit()
    monkeypatch.setattr(s, "reload_local_model", reload)
    s.governor.set_index(2)
    s.selftest.finished.connect(done.append)
    assert s.selftest.start(levels=True)[0]
    assert wait_until(qapp, lambda: done, 15) and done[0]["ok"]
    assert [r.level for r in done[0]["rows"]] == ["light", "balanced", "strong", "full"] == loads[:4]
    assert loads[-1] == "balanced" and s.governor.level.id == "balanced" and "Fastest" in window.monitor.replies.state.text()


def test_a_question_ends_the_test_and_restores_the_dial(qapp, window, test_bed, monkeypatch):
    s, done = test_bed, []
    monkeypatch.setattr(s, "reload_local_model", lambda: None)
    s.governor.set_index(2)
    s.selftest.finished.connect(done.append)
    s.selftest.start(levels=True)
    assert s.governor.level.id == "light"
    s.chat.busy_changed.emit(True)
    assert done and not done[0]["ok"] and s.governor.level.id == "balanced" and not s.selftest.running
    s.chat.busy_changed.emit(False)
