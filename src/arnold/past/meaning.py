"""Finds what means the same in other words, or in the other language: "which wood for the hull?" and "larch for the planks".

A small search model (EmbeddingGemma 2, 310 MB) turns a text into numbers, near each other when the meanings are. It runs on the processor
in a third ``llama-server``, so it takes nothing from the big model's graphics card (``memory.meaning_device`` = gpu puts it there). The numbers of everything the owner said, of the
facts and of the passages of the notes stand in ``arnold.db`` beside what they belong to and go with it (triggers in ``core/memory.py``); a text
that changed is read again. They are made in the background while no reply is written. Without the model, words alone are used, as before.

Another search model of the library can be chosen. Each has a scale of its own (the tested one puts a question and its answer at 0.80 and two
strangers at 0.64, another at 0.43 and 0.09), and the bars here were set for the tested one. So another one is first asked about sentences
whose answer is known (``CHECK``), and its numbers are brought to the scale of the tested one.

``near`` is asked during a turn. It waits ``WAIT_S`` at most: a computer under load answers from the words, never late.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import logging
import math
import time
import re
import statistics
from array import array
from pathlib import Path
from typing import Callable, Iterable, NamedTuple, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from ..core import learn, meant
from ..core.background import run_in_background
from ..decision.runtime import free_vram_mb
from ..models import compat
from ..models.runtime import LOOPBACK_HOST, LlamaServer, resolve_server
from . import search

log = logging.getLogger(__name__)

REPO, FILE = "ggml-org/embeddinggemma-2-GGUF", "embeddinggemma-2-Q8_0.gguf"
REVISION = "6ea3e3a309d12a4779cfda98b8c19800d2d5da71"
SIZE = 309_855_456
SHA256 = "2188ac1deca4b77dffefd603c2776a9d76d9d74ec01841392982ebb840b09135"
ARCHITECTURES = ("gemma-embedding2", "gemma-embedding")
ALIAS = "arnold-meaning"
DIM = 256                                      # of 768: the model is made so that the first numbers say most
WAIT_S = 0.45                                  # a turn waits this long at most
SLOW_S = 60.0                                  # a batch in the background may take this long
BATCH, LONGEST = 12, 1200                      # texts at once, letters of each
BAR_OWN, BAR_FIRST, BAR = 0.70, 0.73, 0.78     # how near something must be
BESIDE, BESIDE_OWN = 0.06, 0.09                # the next ones: how near to the first; further down where the owner asks about themself
REPEATS = 0.9                                  # two texts this near each other say the same: one of them is enough
LOOK_MS, PAUSE_MS = 4_000, 60
SAID, ASKED, REPLIED, FACT, NOTE = "said", "asked", "replied", "fact", "note"      # what a text is: what the owner told, asked, ...
_ASKED, _TEXT = "task: search result | query: {}", "title: none | text: {}"      # the words the model was trained with



class Way(NamedTuple):
    """How one family wants to be asked, as its makers write."""
    asked: str
    text: str
    dims: Optional[int]                        # the first numbers that are enough; None = all of them
    extra: tuple = ()                          # for the server


_WAYS = ((re.compile(r"gemma-embedding|embeddinggemma", re.I), Way(_ASKED, _TEXT, DIM, ("--pooling", "mean"))),
         (re.compile(r"qwen3-embed", re.I), Way("Instruct: Given a question, find what was said about it\nQuery:{}", "{}", DIM)),
         (re.compile(r"nomic-embed", re.I), Way("search_query: {}", "search_document: {}", DIM)),
         (re.compile(r"(?<![a-z])e5(?![a-z])", re.I), Way("query: {}", "passage: {}", None)),
         (re.compile(r"arctic-embed", re.I), Way("query: {}", "{}", None)),
         (re.compile(r"bge-(?:small|base|large)-en", re.I), Way("Represent this sentence for searching relevant passages: {}", "{}", None)))
PLAIN = Way("{}", "{}", None)
SHORTER = 600                                  # letters of a text for a model whose limit is not known
CARD_MB, ROOM_MB = 250, 250                    # on the graphics card: what it takes beside its file (190 to 260 MB, measured), and what has to stay free then

# questions and what was told, none of it anybody's: a model that is not known has to bring them together
CHECK = (("which wood is the hull made of?", "For the planks I decided on larch, because oak was too heavy."), ("what are my pets called?", "We have two cats, Pixel and Byte."),
         ("when do I see the dentist?", "My appointment for the teeth is on the ninth of March."), ("what colour did I choose for the kitchen?", "I will paint the walls where we cook in a pale green."),
         ("where does my sister live?", "Clara moved to Lisbon last summer, she is my older sister."), ("which instrument am I learning?", "I started cello lessons a few months ago."),
         ("what can I not eat?", "Walnuts make my throat swell."), ("how do I get to work?", "I take the tram to the office every morning."),
         ("qual \u00e9 o nome do meu barco?", "Batizei o veleiro de Aurora."), ("o que o m\u00e9dico me receitou?", "A doutora me passou um rem\u00e9dio para a press\u00e3o."),
         ("what did I plant behind the house?", "Plantei tr\u00eas limoeiros no quintal."), ("quando come\u00e7am as minhas f\u00e9rias?", "My holidays begin in the second week of July."))
STRANGERS, SPREAD = 0.637, 0.038               # how near the tested model puts a question to what answers another one (measured 2026-12-31)
ENOUGH = len(CHECK) // 3                       # fewer brought together, and it cannot be used


def tested(entry: Optional[dict]) -> bool:
    return str((entry or {}).get("architecture") or "") == ARCHITECTURES[0] or Path(str((entry or {}).get("path") or "")).name == FILE


def way_of(entry: dict) -> Way:
    name = f"{entry.get('architecture') or ''} {entry.get('filename') or Path(str(entry.get('path') or '')).name}"
    return next((w for known, w in _WAYS if known.search(name)), PLAIN)


def measure(ask_for: Callable[[list[str]], list[array]], way: Way) -> tuple[float, float, int]:
    """(how near this model puts two strangers, how much that varies, how many of the known pairs it brought together)."""
    questions, told = ask_for([way.asked.format(q) for q, _t in CHECK]), ask_for([way.text.format(t) for _q, t in CHECK])
    rows = [[math.sumprod(q, t) for t in told] for q in questions]
    others = [x for i, row in enumerate(rows) for j, x in enumerate(row) if i != j]
    return statistics.mean(others), statistics.pstdev(others), sum(row[i] == max(row) and row.count(row[i]) == 1 for i, row in enumerate(rows))


def on_scale(near: float, strangers: float, spread: float) -> float:
    return min(1.0, STRANGERS + SPREAD * (near - strangers) / spread)


class Near(NamedTuple):
    kind: str
    ref: str                                   # the event, the memory, or "path#section" of a note
    score: float


def mark(text: str) -> str:
    return hashlib.blake2b(text.encode("utf-8"), digest_size=8).hexdigest()


def shorten(numbers: Iterable[float], dims: Optional[int] = DIM) -> array:
    """The first ``dims`` numbers, made one long again: then the product of two is how near they are."""
    first = list(numbers)[:dims]
    size = math.sqrt(math.sumprod(first, first)) or 1.0
    return array("f", (x / size for x in first))


def ask(port: int, key: str, texts: list[str], wait_s: float, dims: Optional[int] = DIM) -> list[array]:
    """The server on this computer, asked directly: no proxy and no redirect can come in between."""
    link = http.client.HTTPConnection(LOOPBACK_HOST, port, timeout=wait_s)
    try:
        link.request("POST", "/v1/embeddings", json.dumps({"model": ALIAS, "input": texts}), {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
        answer = link.getresponse()
        body = answer.read()
        if answer.status != 200:
            raise OSError(f"HTTP {answer.status}: {body[:200]!r}")
        rows = sorted(json.loads(body)["data"], key=lambda r: r["index"])
        if len(rows) != len(texts):
            raise OSError("not every text was answered")
        return [shorten(r["embedding"], dims) for r in rows]
    finally:
        link.close()


def choose_model(entries: list[dict], configured: str = "") -> Optional[dict]:
    """The search model: the one chosen (a file or its key in the library), else the first downloaded one of the family."""
    if configured and Path(configured).is_file():
        return {"key": configured, "path": configured, "filename": Path(configured).name}
    there = [e for e in entries if not e.get("missing")]
    return next((e for e in there if configured and e.get("key") == configured), None) or \
        next((e for a in ARCHITECTURES for e in there if e.get("architecture") == a), None)


def heard(kind: str, text: str) -> list[tuple[str, str]]:
    """What stands in one message, each with what it is. "The short one." answers something and says nothing by itself. A question is not something the owner told: "what's my boat called?" would be the
    nearest thing to itself the next day, and its answer "you have not told me"."""
    words = lambda t: " ".join(t.split())[:LONGEST]  # noqa: E731
    if kind != "chat.user":
        return [(REPLIED, words(text))] if len(text.split()) >= 3 else []
    told, asked = search.told_in(text), " ".join(p for p in meant.parts(learn._own_words(text)) if meant.asks(p))
    return [(k, words(t)) for k, t in ((SAID, told if len(search.subject(told)) >= 2 else ""), (ASKED, asked)) if len(t.split()) >= 2]


def bar(text: str) -> float:
    """How near something must be to be put beside a message. There is no number that parts right from wrong: right finds had 0.71 to
    0.87, wrong ones up to 0.76 (``scripts/meaning_trial.py``). So a question about the owner gets the nearest few and the big model
    judges them; where the owner is only spoken of the bar is higher, and highest for a question about the world."""
    return BAR_OWN if meant.about_owner(text) else BAR_FIRST if meant.first_person(text) else BAR


class Meaning(QObject):
    changed = Signal()                         # its state, or how much is read
    KINDS = (SAID, ASKED, REPLIED)

    def __init__(self, services, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.s = services
        self.server = LlamaServer(self)
        self.server.state_changed.connect(self._on_state)
        self.server.stopped.connect(self._on_stopped)
        self.free_vram = free_vram_mb
        self.entry: Optional[dict] = None      # the model that runs, or ran last
        self.device_note = ""
        self.own_check: Optional[tuple[int, int]] = None      # of the known sentences, how many a model that is not tested brought together
        self._way, self._scale = way_of({"filename": FILE}), None
        self._checked, self._trouble, self._again = True, "", False
        self._run = 0                          # one more with every start: what the last model read is not kept under the next
        self.no_model = False
        self.waiting = 0                       # texts that are not read yet
        self._working = False
        self._todo: list[tuple[tuple[str, str], str]] = []
        self._up_to = 0                        # the events until here were looked at since the start
        self._stamp = -1
        self._known: Optional[dict[str, tuple[list[str], list[array]]]] = None
        self._last: tuple[str, Optional[array]] = ("", None)      # one message is looked up in several places
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.work)

    # -- the model ------------------------------------------------------------------------------------------------------------
    def wanted(self) -> bool:
        return bool(self.s.config.get("memory.recall", True) and self.s.config.get("memory.meaning", True))

    def model(self) -> Optional[dict]:
        return choose_model(self.s.registry.entries(), str(self.s.config.get("memory.meaning_model", "") or ""))

    def start(self) -> bool:
        """Load it, when it is here and wanted. Threads: half of what the small model may have; it works in the background."""
        if not self.wanted() or self.server.state in ("starting", "loading", "ready"):
            return False
        entry = self.model()
        self.no_model, self._trouble, self.own_check = entry is None, "", None
        if entry is None:
            self.changed.emit()
            return False
        self.entry, self._way, self._scale, self._checked = dict(entry), way_of(entry), None, tested(entry)
        self.s.memory.meanings_by(f"{entry.get('filename') or Path(entry['path']).name} {self._way.dims or 'all'}")
        self._todo, self._up_to, self._working, self._last = [], 0, False, ("", None)
        self._run += 1
        layers, self.device_note = self._place(entry)
        exe = resolve_server(str(self.s.config.get("reasoning.local.runtime_path", "") or ""))
        extra = ["--embeddings", *self._way.extra, "--batch-size", "1024", "--ubatch-size", "1024", "--threads", "4", "--poll", "0"]
        ok = self.server.start(entry, exe, ctx_size=1024, gpu_layers=layers, alias=ALIAS, cpu_only=layers == 0, extra=extra)
        log.info("search by meaning: %s, %s", "loading" if ok else self.server.error, self.device_note)
        return ok

    def _place(self, entry: dict) -> tuple[int, str]:
        """(layers on the graphics card, where that is). The processor is the rule. The card is taken when it was chosen and has room:
        a full one would spill into the slow shared memory and hold up the big model."""
        if self.s.config.get("memory.meaning_device", "cpu") != "gpu":
            return 0, "Processor"
        free, need = self.free_vram(), int(entry.get("size") or SIZE) // 2 ** 20 + CARD_MB
        if free is None:
            return 0, "Processor (how full the graphics card is, is not known)"
        return (-1, f"Graphics card ({need / 1000:.1f} GB less for the big model)") if free >= need + ROOM_MB else (0, f"Processor (the graphics card has only {free} MB free)")

    def follow(self, key: str) -> None:
        """A setting was changed."""
        if not self.wanted():
            self.stop()
        elif key in ("memory.meaning_model", "memory.meaning_device"):
            self.restart()
        else:
            self.start()
        self.changed.emit()

    def restart(self) -> None:
        if self.server.state in ("starting", "loading", "ready"):
            self._again = True
            self._timer.stop()
            self.server.stop()
        else:
            self.start()

    def _on_stopped(self) -> None:
        if self._again:
            self._again = False
            self.start()

    def fetch(self) -> tuple:
        """Queue the download of the tested model. Only ever from a click."""
        return self.s.downloads.request(REPO, REVISION, FILE, SIZE, SHA256, "apache-2.0")

    def stop(self) -> None:
        self._again = False
        self._timer.stop()
        self.server.stop()

    @property
    def state(self) -> str:
        """off | no_model | starting | loading | checking | ready | failed | stopped"""
        if not self.wanted():
            return "off"
        if self._trouble:
            return "failed"
        if self.server.is_ready() and not self._checked:
            return "checking"
        return "no_model" if self.no_model and self.server.state == "stopped" else self.server.state

    @property
    def error(self) -> str:
        return self._trouble or self.server.error

    def shutdown(self) -> None:
        self._again = False
        self._timer.stop()
        self.server.shutdown()

    def ready(self) -> bool:
        return self.wanted() and self._checked and self.server.is_ready()

    def _on_state(self, state: str) -> None:
        if state == "ready":
            if self._checked:
                self._timer.start(PAUSE_MS)
            else:
                self._measure()
        self.changed.emit()

    def _ask(self, texts: list[str], wait_s: float) -> list[array]:
        more = {} if self._way.dims == DIM else {"dims": self._way.dims}
        return ask(self.server.port, self.server.api_key, texts, wait_s, **more)

    # -- a model that nobody has measured ---------------------------------------------------------------------------------------
    def _measure(self) -> None:
        run, way = self._run, self._way

        def done(found: tuple) -> None:
            if run != self._run:
                return
            strangers, spread, hits = found
            self.own_check = (hits, len(CHECK))
            log.info("the search model was measured: strangers %.3f, spread %.3f, %d of %d brought together", strangers, spread, hits, len(CHECK))
            if hits < ENOUGH or spread <= 0:
                failed(f"it cannot tell texts apart ({hits} of {len(CHECK)} known sentences found)")
                return
            self._scale, self._checked = (strangers, spread), True
            self._timer.start(PAUSE_MS)
            self.changed.emit()

        def failed(why) -> None:
            if run == self._run:
                log.warning("the search model is not used: %s", why)
                self._trouble = f"This model is not used: {why}"[:200]
                self.server.stop()
                self.changed.emit()

        run_in_background(lambda: measure(lambda texts: self._ask(texts, SLOW_S), way), done, failed)

    def _like(self, near: float) -> float:
        """How near, on the scale the bars were set for: as many spreads above two strangers as the tested model would say."""
        return near if self._scale is None else on_scale(near, *self._scale)

    # -- asked in a turn ------------------------------------------------------------------------------------------------------
    def vector(self, text: str) -> Optional[array]:
        text = " ".join(learn._own_words(text or "").split())[:LONGEST]
        if not text or not self.ready():
            return None
        if self._last[0] != text:
            began = time.perf_counter()
            try:
                self._last = (text, self._ask([self._way.asked.format(text[:self._longest()])], WAIT_S)[0])
            except (OSError, ValueError, KeyError, http.client.HTTPException) as exc:
                log.info("the meaning was not ready after %.2f s (%s); words alone", time.perf_counter() - began, type(exc).__name__)
                self._last = (text, None)      # not tried twice in one turn
        return self._last[1]

    def _longest(self) -> int:
        return LONGEST if self._scale is None else SHORTER

    def near(self, text: str, kinds: Iterable[str], most: int = 8, least: float = 0.0) -> list[Near]:
        """What is nearest to a message, the best first."""
        kinds = tuple(kinds)
        v = self.vector(text)
        if v is None:
            return []
        known, v = self._all(), list(v)
        found = [(Near(kind, ref, self._like(math.sumprod(v, w))), w) for kind in kinds for ref, w in zip(*known.get(kind, ((), ())))]
        out: list[tuple[Near, array]] = []
        for n, w in sorted((x for x in found if x[0].score >= least), key=lambda x: -x[0].score):
            if len(out) == most:
                break
            if not any(self._like(math.sumprod(w, o)) >= REPEATS for _n, o in out):      # three sayings about the guitar left no room for the cello
                out.append((n, w))
        return [n for n, _w in out]

    def about(self, text: str, kinds: Iterable[str], most: int = 3, least: float = 0.0) -> list[Near]:
        """What belongs to a message although its words stand nowhere. A message that asks nothing gets nothing: of 40 where nothing
        should come up, ten had something beside them before that was looked at (``scripts/meaning_trial.py``)."""
        if not least and not (meant.open_question(text) and (meant.about_owner(text) or search.subject(text))):
            return []
        found = self.near(text, kinds, 12, least or bar(text))
        beside = BESIDE_OWN if meant.about_owner(text) else BESIDE
        return [n for n in found if n.score >= found[0].score - beside][:most]

    def _all(self) -> dict[str, tuple[list[str], list[array]]]:
        if self._known is None or self._stamp != self.s.memory.meaning_changes:
            self._stamp, self._known = self.s.memory.meaning_changes, {}
            for kind, ref, blob in self.s.memory.meanings():
                refs, vectors = self._known.setdefault(kind, ([], []))
                refs.append(ref)
                vectors.append(array("f", blob))
        return self._known

    # -- in the background ----------------------------------------------------------------------------------------------------
    def soon(self) -> None:
        """Something was said, learned or written."""
        if self.server.is_ready() and not self._timer.isActive() and not self._working:
            self._timer.start(LOOK_MS)

    def _collect(self) -> None:
        """What is not read yet: the next events, and the facts and passages that are new or were changed."""
        store = self.s.memory
        rows = store.said_since(self._up_to)
        kept = store.meaning_marks(self.KINDS) if rows else {}
        for ident, kind, question, text in rows:
            self._up_to = ident
            for key, words in ((((k, str(question)), w) for k, w in heard(kind, text)) if question else ()):
                if kept.get(key) != mark(words):
                    self._todo.append((key, words))
        texts = {(FACT, str(m["id"])): m["text"] for m in store.memories(("accepted",), 1000) if m["kind"] == "semantic"}
        vault = getattr(self.s, "knowledge", None)
        here = vault is not None and vault.ready and vault.index is not None
        if here:
            with vault.index.lock:
                texts.update({(NOTE, f"{n.path}#{i}"): f"{n.name}. {x.heading}. {x.text}" for n in vault.index.notes.values() if not n.kept for i, x in enumerate(n.sections) if len(x.text.split()) >= 3})
        kept = store.meaning_marks((FACT, NOTE))
        gone = [k for k in kept if k not in texts and (k[0] == FACT or here or not self.s.config.get("knowledge.path", ""))]
        if gone:
            store.drop_meanings(gone)
        for key, words in texts.items():
            words = " ".join(words.split())[:LONGEST]
            if words and kept.get(key) != mark(words):
                self._todo.append((key, words))

    def work(self) -> None:
        """Read what is new, a few texts at a time, and never beside a reply."""
        if self._working or not self.ready():
            return
        if self.s.chat.busy:
            self._timer.start(LOOK_MS)
            return
        if not self._todo:
            before = self._up_to
            self._collect()
            if not self._todo and self._up_to != before:       # (many old events that are read already)
                self._timer.start(PAUSE_MS)
        self.waiting = len(self._todo)
        self.changed.emit()
        if not self._todo:
            return
        self._working = True
        batch, self._todo = self._todo[:BATCH], self._todo[BATCH:]
        run, texts = self._run, [self._way.text.format(t[:self._longest()]) for _k, t in batch]
        run_in_background(lambda: self._ask(texts, SLOW_S), lambda found: self._read(run, batch, found), lambda why: self._failed(run, batch, why))

    def _read(self, run: int, batch: list, found: list) -> None:
        if run != self._run:                   # (another model was loaded meanwhile)
            return
        self._working = False
        try:
            self.s.memory.keep_meanings([(*k, mark(t), v.tobytes()) for (k, t), v in zip(batch, found)])
        except Exception:  # noqa: BLE001 - the brain was closed meanwhile
            log.exception("the meanings could not be kept")
            return
        self._timer.start(PAUSE_MS)

    def _failed(self, run: int, batch: list, why: str) -> None:
        if run != self._run:
            return
        self._working, self._todo = False, batch + self._todo
        log.warning("reading for the search by meaning failed: %s", why)
        self._timer.start(int(SLOW_S * 1000))
