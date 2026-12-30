"""Arnold watches himself: every reply is measured, judged and kept, and a problem is told as soon as it shows.

``SelfWatch`` listens to the chat and to the hardware (looked at only while a reply is being written), hands the numbers
to ``core/performance.py`` and posts a notice for a new problem, once until the model is loaded again. A model that
came up with most of itself off the graphics card is told before the first question.

``SelfTest`` measures on order: the same three small requests every time, so that two tests can be compared; with
``levels`` it loads the model at each position of the dial and measures there. Local model only, started by the user.
"""
from __future__ import annotations

import logging
import time
from statistics import mean
from typing import Callable, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from ..models.names import quant_of, short_name
from . import about, advice, monitor, performance
from .governor import LEVELS
from .notices import WARNING
from .paths import data_dir, data_dir_is_default

log = logging.getLogger(__name__)

DESKTOP_MB = 900                            # what Windows and Arnold's own window hold of the card on a quiet day
TOLD = ("overfull", "room", "placement", "hot", "memory", "slower", "overrun")     # worth a notice; "thinking" only stands in the panel
TITLES = {"overfull": "The graphics card is overfull", "room": "Arnold can be faster: load the model again", "placement": "The model runs mostly on the processor", "hot": "The graphics card is too hot",
          "memory": "The memory is almost full", "slower": "Slower than usual", "overrun": "The model thinks longer than allowed"}


class SelfWatch(QObject):
    measured = Signal(object)               # a new Sample
    changed = Signal()                      # the problems of now are others

    def __init__(self, services, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.log = performance.Log(data_dir() / "performance.jsonl")
        self.issues: list[performance.Issue] = []
        self._shots: list[monitor.Snapshot] = []
        self._since = 0.0
        self._told: set[str] = set()
        self._done = ""                     # the last message that was measured
        services.chat.busy_changed.connect(self._on_busy)
        services.monitor.sampled.connect(self._on_shot)
        services.runtime.ready.connect(self._on_ready)

    # -- watching -------------------------------------------------------------------------------------------------
    def _on_busy(self, busy: bool) -> None:
        if busy and not self._since:
            self._since, self._shots = time.time(), []
            if data_dir_is_default():       # (a test looks at no real hardware)
                self.s.monitor.watch("reply", True)
        elif not busy and self._since:
            self.s.monitor.watch("reply", False)
            self._since = 0.0
            try:
                self._measure()
            except Exception:  # noqa: BLE001 - a measurement never breaks a reply
                log.exception("could not measure the reply")

    def _on_shot(self, shot: monitor.Snapshot) -> None:
        if self._since:
            self._shots.append(shot)
            del self._shots[:-600]

    def _measure(self) -> None:
        m = next((m for m in reversed(self.s.chat.conversation.messages) if m.get("role") == "assistant"), None)
        if m is None or m.get("id") == self._done or m.get("by") == "cortex" or m.get("endpoint_kind") != "local" or m.get("status") not in ("ok", "stopped"):
            return
        self._done = m.get("id", "")
        route = m.get("route") if isinstance(m.get("route"), dict) else {}
        first = route.get("first_word_s")
        if first is None and m.get("first_token_s") is not None:
            first = m["first_token_s"] + (m.get("thought_s") or 0.0)
        if not m.get("tokens_per_s") and first is None:
            return
        row = next((r for r in self.s.config.get("models.speed", []) or [] if r.get("key") == self.s.runtime.model_key), {})
        self.keep(tok_s=m.get("tokens_per_s"), prompt_tok_s=row.get("prompt_tok_s"), first_token_s=m.get("first_token_s"), first_word_s=round(first, 1) if first is not None else None, ahead_s=m.get("read_ahead_s") or None, look_back_ms=m.get("look_back_ms"), look_back_letters=m.get("look_back_letters"), thought_s=m.get("thought_s"),
                  limit_s=round(self.s.chat.allowed_s, 1) or None, elapsed_s=m.get("elapsed_s"))

    def conditions(self) -> dict:
        """How the model is loaded and what the computer was doing, over the last looks at it."""
        rt, shots = self.s.runtime, self._shots or ([self.s.monitor.last] if self.s.monitor.last is not None and self.s.monitor.running else [])
        on, total = advice.layers(rt.load_info)
        out: dict = {"layers_on": on, "layers": total}
        cards = [x.gpu for x in shots if x.gpu is not None] or [g for g in (self._card(),) if g is not None]
        if cards:
            own = [p for p in monitor.parts(shots[-1], self.s.process_owners())] if shots else []
            mine = sum(p.vram_mb for p in own)
            last = cards[-1]
            loads, temps = [g.load for g in cards if g.load is not None], [g.temp_c for g in cards if g.temp_c is not None]
            out.update(vram_used_mb=round(last.used_mb), vram_total_mb=round(last.total_mb), gpu_load=round(mean(loads)) if loads else None, gpu_temp_c=max(temps) if temps else None,
                       hot=any("temperature" in g.slowed_by for g in cards))
            if mine:
                out["vram_others_mb"] = round(max(0.0, last.used_mb - mine))
                out["spilled_mb"] = round(max((p.shared_mb for p in own if p.key == "core"), default=0.0))
        if shots:
            busy = [x.cpu for x in shots if x.cpu is not None]
            out["cpu"] = round(mean(busy)) if busy else None
            if shots[-1].ram_total_mb:
                out["ram"] = round(shots[-1].ram_used_mb / shots[-1].ram_total_mb, 3)
        return out

    def _card(self):
        return self.s.governor.graphics() if data_dir_is_default() else None

    def _judged(self, s: performance.Sample) -> tuple[performance.Sample, list[performance.Issue]]:
        from dataclasses import replace

        rt = self.s.runtime
        model, ctx, past = dict(rt.model or {}), rt.n_ctx or 8192, self.log.samples
        gpu = self.s.hardware.best_gpu if self.s.hardware is not None else None
        name = gpu.name if gpu is not None else ""
        total = s.vram_total_mb or (gpu.vram_total_mb if gpu is not None else 0.0)
        reserve = self.s.governor.level.reserve_mb
        bench = next((r.get("tok_s") for r in self.s.config.get("models.bench", []) or [] if r.get("key") == s.key), None)
        s = replace(s, target=performance.target(past, model, name, total - DESKTOP_MB, ctx, bench), expected=performance.expected(past, model, name, s.share) if s.layers else None)
        fits = None
        if s.vram_used_mb is not None and s.vram_total_mb and s.vram_others_mb is not None:
            fits = performance.fitting_share(model, s.vram_total_mb - s.vram_others_mb - reserve, ctx)
        issues = performance.diagnose(s, fits)
        return replace(s, score=performance.score(s), issues=tuple(i.id for i in issues)), issues

    def keep(self, source: str = "reply", **figures) -> performance.Sample:
        """Judge the figures of a reply or a test, keep them, and speak up about a new problem."""
        rt = self.s.runtime
        model = rt.model or {}
        quant = quant_of(model)
        s, self.issues = self._judged(performance.Sample(at=time.time(), source=source, key=rt.model_key or "", name=" ".join(x for x in (short_name(model.get("filename") or ""), quant) if x), version=about.VERSION,
                                                         level=self.s.governor.level.id, effort=str(self.s.config.get("reasoning.effort", "") or ""), **{**self.conditions(), **figures}))
        self.log.add(s)
        log.info("%s: %s of 100, %s tokens/s (expected %s, at best %s), first word after %s s, %d/%d layers on the card%s", s.source, s.score, s.tok_s, s.expected, s.target, s.first_word_s, s.layers_on, s.layers,
                 "; " + ", ".join(s.issues) if s.issues else "")
        if source == "reply":
            self._tell()
        self.measured.emit(s)
        self.changed.emit()
        return s

    def _on_ready(self) -> None:
        """A model was loaded: what was told about the last one is over, and a bad place is told at once."""
        self._told.clear()
        self._shots = []
        rt = self.s.runtime
        if not rt.model_key or getattr(self.s, "selftest", None) is not None and self.s.selftest.running:
            return
        try:
            _s, issues = self._judged(performance.Sample(key=rt.model_key, **self.conditions()))
        except Exception:  # noqa: BLE001
            log.exception("could not look at how the model was loaded")
            return
        self.issues = [i for i in issues if i.id in ("overfull", "room", "placement")]
        self._tell()
        self.changed.emit()

    def _tell(self) -> None:
        for issue in self.issues:
            if issue.id in TOLD and issue.id not in self._told:
                self._told.add(issue.id)
                self.s.notices.post(WARNING, "performance", TITLES[issue.id], issue.said(), target={"page": "home", "panel": "performance", "action": "Open Performance"})
                return                      # one at a time: the worst

    # -- answering ------------------------------------------------------------------------------------------------
    def command(self, text: str, pt: bool = False) -> Optional[tuple[str, Optional[dict]]]:
        """(the reply, a visual) to a question about its own performance or an order to test it; None for anything else."""
        what = performance.wants(text)
        if what == "test":
            QTimer.singleShot(0, self, self._test_soon)
            return ("Estou me testando agora: três pedidos curtos, cerca de um minuto. O resultado aparece no painel Performance e no sino." if pt else
                    "I am testing myself now: three short requests, about a minute. The result appears in the Performance panel and at the bell."), None
        if what == "tell":
            return performance.words(self.log.samples, pt, self.issues), performance.visual(self.log.samples, pt)
        return None

    def _test_soon(self) -> None:
        ok, why = self.s.selftest.start()
        if not ok:
            self.s.notices.post(WARNING, "performance", "The test did not start", why)


PROMPT = "Describe a walk along a river from its spring to the sea. Write plain sentences and do not stop early."
LONG = "Here is a list of places a river passes: " + ", ".join(f"mill number {i}, a bridge, a village and a quiet field" for i in range(1, 90)) + ". In one word: what flows there?"
REQUESTS = ((PROMPT, 96), (LONG, 8), (PROMPT, 96))


class SelfTest(QObject):
    progress = Signal(str)                  # what it does now
    finished = Signal(dict)                 # {"ok", "error"?, "rows": [Sample]}

    def __init__(self, services, parent: Optional[QObject] = None, client: Optional[Callable] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.running = False
        self._make = client
        self._client = None
        self._request = None
        self._levels: list[int] = []
        self._home: Optional[int] = None    # the dial's own position, put back at the end
        self._waiting = False               # for a model to load
        self._guard = QTimer(self)
        self._guard.setSingleShot(True)
        self._guard.timeout.connect(lambda: self._end("The model did not come back in time."))
        services.runtime.ready.connect(self._loaded)
        services.runtime.failed.connect(lambda why: self._end(f"The model could not be loaded: {why}") if self._waiting else None)
        services.chat.busy_changed.connect(lambda busy: self._end("Stopped: you asked something.") if busy and self.running else None)

    def start(self, levels: bool = False) -> tuple[bool, str]:
        rt = self.s.runtime
        if self.running:
            return False, "The test is already running."
        if not rt.is_ready() or not rt.model_key:
            return False, "Load a local model first: the test measures the model that is running."
        if self.s.chat.busy or self.s.bench.running:
            return False, "Arnold is busy: try again when it has finished."
        self.running, self.rows, self._error = True, [], ""
        self._levels = [i for i, x in enumerate(LEVELS) if x.id != "background"] if levels else []
        self._home = self.s.governor.index if levels else None
        if self._levels:
            self._next_level()
        else:
            self._run()
        return True, ""

    def stop(self) -> None:
        if self.running:
            self._end("Stopped.")

    # -- one measurement ------------------------------------------------------------------------------------------
    def _run(self) -> None:
        from ..llm.client import ChatClient
        from ..llm.endpoints import EndpointUnavailable, resolve

        try:
            self._endpoint = resolve(self.s.config, self.s.credentials, self.s.runtime)
        except EndpointUnavailable as exc:
            self._end(exc.message)
            return
        if self._endpoint.kind != "local":
            self._end("Reasoning is set to an API model; only local models are tested.")
            return
        self._client = self._client or (self._make or ChatClient)(self)
        self._speeds, self._reads, self._firsts, self._i = [], [], [], 0
        self._ask()

    def _ask(self) -> None:
        from ..llm.thinking import no_thinking

        if self._i >= len(REQUESTS):
            self._measured()
            return
        where = f"{self.s.governor.level.name}: " if self._home is not None else ""
        self.progress.emit(f"{where}request {self._i + 1} of {len(REQUESTS)}")
        text, most = REQUESTS[self._i]
        # the number in front keeps the server from reusing what it has read before
        self._request = self._client.send(self._endpoint, [{"role": "user", "content": f"({time.time_ns() % 100000}) {text}"}], stream=True, temperature=0.0, max_tokens=most, extra=no_thinking())
        self._request.finished.connect(lambda result, r=self._request: self._heard(r, result))

    def _heard(self, request, result: dict) -> None:
        if request is not self._request or not self.running:
            return
        self._request = None
        if not result.get("ok"):
            self._end(result.get("error") or "The model did not answer.")
            return
        t = result.get("timings") or {}
        most = REQUESTS[self._i][1]
        if most > 50 and t.get("predicted_per_second"):
            self._speeds.append(float(t["predicted_per_second"]))
            if result.get("first_token_s") is not None:
                self._firsts.append(float(result["first_token_s"]))
        elif most <= 50 and t.get("prompt_per_second"):
            self._reads.append(float(t["prompt_per_second"]))
        self._i += 1
        self._ask()

    def _measured(self) -> None:
        if not self._speeds:
            self._end("The server reported no speed.")
            return
        first = round(mean(self._firsts), 2) if self._firsts else None
        self.rows.append(self.s.selfwatch.keep("test", tok_s=round(mean(self._speeds), 1), prompt_tok_s=round(mean(self._reads), 1) if self._reads else None, first_token_s=first, first_word_s=first))
        if self._levels:
            self._next_level()
        else:
            self._end("")

    # -- from one level to the next -------------------------------------------------------------------------------
    def _next_level(self) -> None:
        index = self._levels.pop(0)
        self.s.governor.set_index(index)
        self.progress.emit(f"{LEVELS[index].name}: loading the model again")
        self._waiting = True
        self._guard.start(180_000)
        self.s.reload_local_model()

    def _loaded(self) -> None:
        if self._waiting and self.running:
            self._waiting = False
            self._guard.stop()
            QTimer.singleShot(800, self, lambda: self._run() if self.running else None)

    def _end(self, error: str) -> None:
        if not self.running:
            return
        self.running = self._waiting = False
        self._guard.stop()
        request, self._request = self._request, None
        if request is not None:
            request.cancel()
        if self._home is not None and self.s.governor.index != self._home:
            self.s.governor.set_index(self._home)
            self.s.reload_local_model()
        self._home, self._levels = None, []
        self.finished.emit({"ok": not error, "error": error, "rows": list(self.rows)})
