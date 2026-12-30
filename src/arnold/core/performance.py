"""What each reply cost, what this computer should manage, and what is wrong when the two do not agree.

Pure functions over ``Sample``: one line per reply or test, in numbers only (never a word of the conversation).

* ``target`` is what the model could write on this computer: its best measured speed, else the calculation from memory
  bandwidth for the share of it that fits the card. ``expected`` is the same for the way it is loaded right now.
* ``score`` (0 to 100) is half speed against the target, half the wait for the first real word.
* ``diagnose`` names a cause only when the numbers show it, the worst first, each with what can be done.

``Log`` keeps the samples (``performance.jsonl`` in the data folder); ``core/selfwatch.py`` fills it.
"""
from __future__ import annotations

import json
import logging
import math
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from statistics import median
from typing import Iterable, Optional

from .governor import overfull

log = logging.getLogger(__name__)

KEEP = 3000                                 # samples kept
QUICK_S, SLOW_S = 2.0, 60.0                 # a first word that earns the full mark, and one that earns nothing
PARTLY = 0.85                               # less of the model on the card than this costs speed one can feel
SPARE_MB = 200.0                            # to say "all of it fits": room for the error of the estimate
WEAK = 0.6                                  # below this share of what is expected something is wrong
WAIT_S = 20.0                               # a first word later than this is worth a sentence
OVERRUN = 1.35                              # thinking longer than its limit by this much: the limit did not hold
HOT_C = 86.0
RAM_FULL = 0.93


@dataclass(frozen=True)
class Sample:
    at: float = 0.0                         # time.time()
    source: str = "reply"                   # reply | test
    key: str = ""                           # the model's library key
    name: str = ""                          # its short name with the quantization
    version: str = ""                       # Arnold's
    level: str = ""                         # the performance dial
    effort: str = ""                        # the thinking knob
    tok_s: Optional[float] = None           # tokens written a second
    prompt_tok_s: Optional[float] = None    # tokens read a second
    first_token_s: Optional[float] = None
    first_word_s: Optional[float] = None    # from sending the question to the first word of the answer
    ahead_s: Optional[float] = None         # seconds of reading that were over before the question was put (llm/ahead.py)
    look_back_ms: Optional[float] = None    # looking up what was said in earlier conversations (past/), when it was asked for
    look_back_letters: Optional[int] = None # ... and what the model had to read of it
    thought_s: Optional[float] = None
    limit_s: Optional[float] = None         # how long it was allowed to think
    elapsed_s: Optional[float] = None
    layers_on: int = 0
    layers: int = 0
    vram_used_mb: Optional[float] = None
    vram_total_mb: Optional[float] = None
    vram_others_mb: Optional[float] = None  # held by programs that are not Arnold
    spilled_mb: Optional[float] = None      # the model's graphics data that Windows moved to ordinary memory
    gpu_load: Optional[float] = None        # mean while it answered
    gpu_temp_c: Optional[float] = None      # highest
    hot: bool = False                       # the driver slowed the card down because of the heat
    cpu: Optional[float] = None
    ram: Optional[float] = None             # share of the memory in use
    expected: Optional[float] = None        # tokens a second, loaded as it is
    target: Optional[float] = None          # tokens a second at its best here
    score: Optional[int] = None
    issues: tuple[str, ...] = ()

    @property
    def share(self) -> float:
        return self.layers_on / self.layers if self.layers else 0.0


@dataclass(frozen=True)
class Issue:
    id: str                                 # placement | room | overfull | hot | memory | slower | thinking | overrun
    level: str                              # note | warn | bad
    text: str                               # "English~português"
    action: str = ""                        # "reload"
    action_text: str = ""

    def said(self, pt: bool = False) -> str:
        en, _bar, other = self.text.partition("~")
        return other if pt and other else en


# -- what to expect ---------------------------------------------------------------------------------------------------
def best_seen(samples: Iterable[Sample], key: str, bench: Optional[float] = None) -> Optional[float]:
    """The speed the model has shown it can reach here: the second best of many, so that one lucky number does not rule."""
    seen = sorted((s.tok_s for s in samples if s.key == key and s.tok_s), reverse=True)
    top = seen[1] if len(seen) >= 5 else seen[0] if seen else None
    return max((x for x in (top, bench) if x), default=None)


def fitting_share(model: dict, room_mb: float, ctx: int) -> float:
    """How much of the model fits into this much graphics memory (0..1)."""
    from ..models.fit import need_bytes

    need = (need_bytes(model, ctx) or 0) / 2**20
    return max(0.0, min(1.0, room_mb / need)) if need > 0 else 0.0


def missing_mb(on: int, total: int, own_mb: float) -> float:
    """What the layers that are not on the card would take there, by what the others take (measured, not calculated)."""
    return (total - on) * own_mb / on if on > 0 else math.inf


def target(samples: Iterable[Sample], model: dict, gpu: str, room_mb: float, ctx: int, bench: Optional[float] = None) -> Optional[float]:
    from ..models.fit import speed_at

    figures = (best_seen(samples, model.get("key", ""), bench), speed_at(model, gpu, fitting_share(model, room_mb, ctx)))
    return figures[0] if figures[0] and (not figures[1] or figures[0] >= 0.5 * figures[1]) else figures[1] or figures[0]


def expected(samples: Iterable[Sample], model: dict, gpu: str, share: float) -> Optional[float]:
    """The usual speed of this model with about this much of it on the card; calculated until three replies were measured."""
    from ..models.fit import speed_at

    like = [s.tok_s for s in samples if s.key == model.get("key") and s.tok_s and s.layers and abs(s.share - share) <= 0.08]
    return round(median(like[-20:]), 1) if len(like) >= 3 else speed_at(model, gpu, share)


def score(s: Sample) -> Optional[int]:
    marks = []
    if s.tok_s and s.target:
        marks.append(min(1.0, s.tok_s / s.target))
    if s.first_word_s is not None:
        wait = max(QUICK_S, min(SLOW_S, s.first_word_s))
        marks.append(1.0 - math.log(wait / QUICK_S) / math.log(SLOW_S / QUICK_S))
    return round(100 * sum(marks) / len(marks)) if marks else None


# -- what is wrong ----------------------------------------------------------------------------------------------------
def _n(x: float) -> str:
    return f"{x:.0f}" if x >= 10 else f"{x:.1f}"


def _dec(text: str) -> str:
    return re.sub(r"(\d)\.(\d)", r"\1,\2", text)


def _both(en: str, pt: str, **v) -> str:
    return en.format(**v) + "~" + pt.format(**{k: _dec(x) if isinstance(x, str) else x for k, x in v.items()})


def diagnose(s: Sample, fits_now: Optional[float] = None) -> list[Issue]:
    """What held this reply back, the worst first. ``fits_now``: the share of the model that would fit the card if it were
    loaded again this moment."""
    out: list[Issue] = []
    again = ("reload", "Load it again")
    if s.spilled_mb and s.vram_total_mb and s.vram_used_mb is not None and overfull(s.vram_total_mb - s.vram_used_mb, s.spilled_mb):
        out.append(Issue("overfull", "bad", "The graphics card is overfull, so Windows keeps moving its memory out and back. Loading the model again leaves room.~"
                         "A placa de vídeo está cheia demais, e o Windows fica movendo a memória dela. Carregar o modelo de novo deixa espaço.", *again))
    slow = bool(s.tok_s and s.target and s.tok_s < WEAK * s.target) or (not s.tok_s and bool(s.layers))
    if s.layers and slow and (s.share < PARTLY or s.tok_s and s.layers_on < s.layers):     # (before the first reply only a bad place is worth a word)
        v = {"on": s.layers_on, "all": s.layers, "could": _n(s.target) if s.target else "", "gb": _n((s.vram_others_mb or 0) / 1024)}
        en, pt = "Only {on} of the model's {all} layers are on the graphics card; the processor computes the rest.", "Só {on} das {all} camadas do modelo estão na placa de vídeo; o processador calcula o resto."
        if (s.vram_others_mb or 0) > 3000:
            en, pt = en + " Other programs hold {gb} GB of it.", pt + " Outros programas ocupam {gb} GB dela."
        if fits_now is not None and (fits_now >= s.share + 0.15 or fits_now >= 1.0):
            if s.target:
                en, pt = en + " There is room now: loaded again it can come close to {could} tokens a second.", pt + " Agora há espaço: carregado de novo, pode chegar perto de {could} tokens por segundo."
            out.append(Issue("room", "warn", _both(en, pt, **v), *again))
        else:
            if s.target:
                en, pt = en + " With all of it there it writes about {could} tokens a second. Close what uses the card, or choose a smaller file of the model.", \
                    pt + " Com todas lá, escreve cerca de {could} tokens por segundo. Feche o que usa a placa ou escolha um arquivo menor do modelo."
            out.append(Issue("placement", "warn", _both(en, pt, **v)))
    if s.hot or (s.gpu_temp_c or 0) >= HOT_C:
        out.append(Issue("hot", "warn", _both("The graphics card reached {t} °C and runs slower to cool down.", "A placa de vídeo chegou a {t} °C e fica mais lenta para esfriar.", t=_n(s.gpu_temp_c or HOT_C))))
    if (s.ram or 0) > RAM_FULL:
        out.append(Issue("memory", "warn", "The computer's memory is almost full, and Windows starts to use the disk.~A memória do computador está quase cheia, e o Windows começa a usar o disco."))
    if s.tok_s and s.expected and s.tok_s < WEAK * s.expected and not out:
        busy = (s.cpu or 0) > 85
        out.append(Issue("slower", "warn", _both("It wrote {now} tokens a second; loaded like this it usually manages {usual}." + (" The processor was busy with other work." if busy else " The cause is not in my figures."),
                                                 "Escrevi {now} tokens por segundo; carregado assim, o normal é {usual}." + (" O processador estava ocupado com outro trabalho." if busy else " A causa não aparece nos meus números."),
                                                 now=_n(s.tok_s), usual=_n(s.expected))))
    if s.thought_s and s.limit_s and s.thought_s > OVERRUN * s.limit_s:
        out.append(Issue("overrun", "warn", _both("It thought for {t} s although {limit} s were allowed: this model does not stop thinking when it is asked to.",
                                                  "Pensou por {t} s, embora só {limit} s fossem permitidos: este modelo não para de pensar quando peço.", t=_n(s.thought_s), limit=_n(s.limit_s))))
    elif (s.first_word_s or 0) > WAIT_S and (s.thought_s or 0) > 0.5 * (s.first_word_s or 0):
        out.append(Issue("thinking", "note", _both("{t} of the {w} seconds before the first word went into thinking. The thinking knob turned down makes answers begin sooner.",
                                                   "{t} dos {w} segundos antes da primeira palavra foram de raciocínio. Com o botão de raciocínio mais baixo, a resposta começa antes.", t=_n(s.thought_s), w=_n(s.first_word_s))))
    return out


# -- the log ----------------------------------------------------------------------------------------------------------
_FIELDS = {f.name for f in fields(Sample)}


class Log:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._samples: Optional[list[Sample]] = None

    @property
    def samples(self) -> list[Sample]:
        """Oldest first; a line that cannot be read is left out."""
        if self._samples is None:
            self._samples = []
            try:
                lines = self.path.read_text(encoding="utf-8").splitlines()
            except OSError:
                lines = []
            for line in lines[-KEEP:]:
                try:
                    row = json.loads(line)
                    self._samples.append(Sample(**{**{k: v for k, v in row.items() if k in _FIELDS}, "issues": tuple(row.get("issues") or ())}))
                except (ValueError, TypeError, AttributeError):
                    continue
            if len(lines) > KEEP * 1.5:
                self._write(self._samples)
        return self._samples

    def _write(self, samples: list[Sample]) -> None:
        text = "".join(self._line(s) for s in samples)
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(text, encoding="utf-8", newline="\n")
            tmp.replace(self.path)
        except OSError as exc:
            log.warning("could not shorten the performance log: %s", exc)

    @staticmethod
    def _line(s: Sample) -> str:
        return json.dumps({k: v for k, v in asdict(s).items() if v not in (None, "", ()) and v is not False}, separators=(",", ":")) + "\n"

    def add(self, s: Sample) -> None:
        self.samples.append(s)
        del self._samples[:-KEEP]
        try:
            with self.path.open("a", encoding="utf-8", newline="\n") as f:
                f.write(self._line(s))
        except OSError as exc:
            log.warning("could not write the performance log: %s", exc)


# -- telling it -------------------------------------------------------------------------------------------------------
_ME = r"\b(?:you|your|yourself|arnold|voc[êe]|seu|sua|te)\b"
_ASKS = re.compile(r"\b(?:tokens?(?: per| a|/| por)? ?(?:second|s|segundo)|tok/s|performance|desempenho|response times?|benchmark|how (?:fast|slow)|(?:so|too|very|running|getting|being) slow|slow today|slower|velocidade|"
                   r"(?:t[ãa]o|muito|est[áa]) lent[oa]|qu[ãa]o r[áa]pido)\b", re.I)
_TEST = re.compile(r"^\W*(?:please |can you |could you |por favor,? )?(?:run|do|start|make|fa[çc]a|rode|execute|test|teste)\b.{0,24}\b(?:self.?test|performance|speed|velocidade|desempenho|benchmark|yourself|auto.?teste)\b", re.I)
_NOT = re.compile(r"\b(?:car|carro|gpu market|company|empresa|stock|a[çc][õo]es|team|athlete|player|student|school|sales|vendas|economy|economia|employee|review|theat|concert|song)\w*\b", re.I)


def wants(text: str) -> str:
    """"test" for an order to test itself, "tell" for a question about its own performance, else ""."""
    text = (text or "").strip()
    if len(text) > 160 or _NOT.search(text):
        return ""
    if _TEST.search(text) and (re.search(_ME, text, re.I) or len(text.split()) <= 5):
        return "test"
    return "tell" if _ASKS.search(text) and re.search(_ME, text, re.I) else ""


def _replies(samples: list[Sample]) -> list[Sample]:
    return [s for s in samples if s.score is not None]


def words(samples: list[Sample], pt: bool = False, now: Iterable[Issue] = ()) -> str:
    """The answer to "how are you performing?", from the log alone."""
    rows = _replies(samples)
    say = (lambda en, br: br if pt else en)
    if not rows:
        return say("I have not measured a reply yet. Ask me something, or press Test now in the Performance panel.", "Ainda não medi nenhuma resposta. Pergunte algo ou use Test now no painel Performance.")
    s = rows[-1]
    num = (lambda x: _dec(_n(x)) if pt else _n(x))
    out = [say(f"My last measured reply scored **{s.score} of 100**, with {s.name or 'an unknown model'}.", f"Minha última resposta medida fez **{s.score} de 100**, com {s.name or 'um modelo desconhecido'}.")]
    if s.tok_s:
        out.append(say(f"It wrote {num(s.tok_s)} tokens a second", f"Escrevi {num(s.tok_s)} tokens por segundo") +
                   (say(f"; at its best this model manages about {num(s.target)} here.", f"; no melhor caso, este modelo chega a cerca de {num(s.target)} aqui.") if s.target else "."))
    if s.first_word_s is not None:
        out.append(say(f"The first word came after {num(s.first_word_s)} seconds.", f"A primeira palavra veio depois de {num(s.first_word_s)} segundos."))
    if (s.ahead_s or 0) >= 0.5:
        out.append(say(f"Another {num(s.ahead_s)} seconds of reading were already over when the first take came.", f"Outros {num(s.ahead_s)} segundos de leitura já tinham passado quando veio o primeiro palpite."))
    before = [x for x in rows[:-1] if x.key == s.key and x.source == s.source][-20:]
    if len(before) >= 3:
        usual = round(median(x.score for x in before))
        how = say("better than", "melhor que") if s.score > usual + 5 else say("worse than", "pior que") if s.score < usual - 5 else say("about the same as", "parecido com")
        out.append(say(f"That is {how} usual ({usual}).", f"Isso é {how} o normal ({usual})."))
    found = [i.said(pt) for i in now]
    if found:
        out.append("\n\n" + say("What holds me back:", "O que me atrasa:") + "\n" + "\n".join(f"- {t}" for t in found))
    elif s.score >= 60:
        out.append(say("I see nothing that holds me back.", "Não vejo nada que me atrase."))
    return " ".join(out).replace(" \n", "\n")


def visual(samples: list[Sample], pt: bool = False) -> Optional[dict]:
    """The history as a board for the stage: the speed of the last replies, and the models side by side."""
    from datetime import datetime

    say = (lambda en, br: br if pt else en)
    rows = [s for s in _replies(samples) if s.tok_s][-24:]
    if len(rows) < 2:
        return None
    stamps, used = [], {}
    for s in rows:
        t = datetime.fromtimestamp(s.at).strftime("%d/%m %H:%M")
        used[t] = used.get(t, 0) + 1
        stamps.append(t if used[t] == 1 else f"{t} ({used[t]})")
    source = say("Measured by Arnold on this computer", "Medido por Arnold neste computador")
    line = {"version": 2, "kind": "plot", "chart": "line", "title": say("Speed", "Velocidade"),
            "summary": say("Tokens written a second in the last replies, beside the best of each model here.", "Tokens escritos por segundo, ao lado do melhor que cada modelo alcança aqui."),
            "source": source, "unit": "tok/s", "categories": stamps,
            "series": [{"name": say("Written", "Escritos"), "values": [round(s.tok_s, 1) for s in rows]}]}
    if all(s.target for s in rows):
        line["series"].append({"name": say("At its best", "No melhor caso"), "values": [round(s.target, 1) for s in rows]})
    waits = {"version": 2, "kind": "plot", "chart": "bar", "title": say("Score", "Nota"),
             "summary": say("Half speed against the best, half the wait for the first word; 100 is best.", "Metade velocidade, metade espera pela primeira palavra; 100 é o melhor."),
             "source": source, "categories": stamps, "series": [{"name": say("Score", "Nota"), "values": [s.score for s in rows]}]}
    panels, by = [line, waits], {}
    for s in _replies(samples)[-400:]:
        by.setdefault(s.name or "?", []).append(s)
    if len(by) >= 2:
        mid = (lambda xs, unit: f"{_n(median(xs))} {unit}" if xs else "-")
        panels.append({"version": 2, "kind": "compare", "title": say("Model by model", "Modelo por modelo"), "summary": say("The usual value over all measured replies.", "O valor típico de todas as respostas medidas."),
                       "columns": [say("Speed", "Velocidade"), say("First word", "Primeira palavra"), say("Score", "Nota"), say("Replies", "Respostas")],
                       "rows": [{"label": n[:32], "values": [mid([s.tok_s for s in g if s.tok_s], "tok/s"), mid([s.first_word_s for s in g if s.first_word_s is not None], "s"),
                                                             _n(median(s.score for s in g)), str(len(g))]} for n, g in sorted(by.items(), key=lambda kv: -len(kv[1]))[:8]]})
    return {"version": 2, "kind": "board", "title": say("My performance", "Meu desempenho"), "summary": say("Every figure was measured while I answered.", "Cada número foi medido enquanto eu respondia."), "panels": panels}
