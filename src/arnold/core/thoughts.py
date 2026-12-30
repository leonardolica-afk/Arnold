"""Ideas read out of a running train of thought, without a model.

A model that thinks writes sentences; a picture of its thinking needs the few words each of them is about. ``Reader`` takes
the text as it arrives and gives an ``Idea`` for every sentence or two: what kind of step it is (the goal, a doubt, another
way, a check, a sum, a piece of code, a conclusion), a label of one to four words, and the words it shares with other ideas.

Nothing is made up: a label is always a run of words from the text itself, and the kind comes from the words people (and
models) use to turn a thought: "wait", "alternatively", "so". English and Portuguese.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from ..maths.plain import in_words

KINDS = ("goal", "idea", "doubt", "turn", "check", "sum", "code", "result")

_STOP = frozenset("""
a about above actually after again all already also although always am an and another any anything are around as ask asked
asking asks at back be because been before being below best better between both but by can cannot case come could
did do does doing don done down each either else enough even ever every example explain explanation fact few final finally
find first for from further get give given go going good got great had has have having he her here hers him his hmm how however
i if in indeed instead into is it its itself just keep key kind know last least less let lets like likely list little ll look
looking lot made main make makes making many may maybe me mean means mention might mm more most much must my need needed needs
never new next no nor not nothing now of off often ok okay on once one only onto or other others our out over own part
perhaps point possible probably provide put question quick quite rather re really reply respond response right said same
say says second see seem seems she should show similar simple simply since so some something sort start still step
such sure take tell than that the their them then there therefore these they thing things think thinking third this those though
three through thus to too try two under until up us use used user using ve very want wanted wants was way we well were what when
where whether which while who whole whose why will with within without word words would write writing yes yet you your yours
answer answers mentioned consider considering include including cover covering short long clear clearly brief briefly wait
near outside inside piece small big large close high low side end beginning rest
sometimes usually called calls comes coming came easier harder depends else's gives happens appear appears leads
hold alternatively check verify confirm double let's it's i'm i'll i've don't doesn't didn't isn't aren't that's there's
user's they're you're we're can't won't
à às ao aos a agora ainda algo alguma algum algumas alguns além ali antes ao apenas aqui as assim até bem bom cada caso certo coisa
com como conta da dar das de dela dele deles depois desde deve devo diz dizer do dois dos e é ela elas ele eles em então entre era
essa essas esse esses esta está estão estas este estes eu exemplo explicar explicação falar faz fazer foi for forma fosse há
isso isto já lá lhe logo mais mas me mesma mesmo meu minha muito muita na não nas nem nenhum nessa nesse nesta neste no nos nós
nossa nosso num numa o onde os ou outra outro para parte pela pelo pergunta perguntou perguntando pode podem poderia por porque
porém portanto posso pouco precisa preciso primeiro primeira quais qual qualquer quando quanto que quer quero quem resposta
responder se seja sem sempre ser será seu seus só sobre sua suas também talvez tem têm tenho ter toda todas todo todos três tudo um
uma umas uns usar uso usuário vai vamos você vocês vou espera hum
""".split())
_JOIN = frozenset("of and in the to for from vs per by de da do das dos e em ao à".split())

_WORD = re.compile(r"[^\W\d_][\w'’\-]*|\d+(?:[.,]\d+)*%?", re.UNICODE)
_END = re.compile(r"(?<=[.!?…])[\"')\]]*\s+(?=\S)|\n+")
_FENCE = re.compile(r"^[ \t]*```[ \t]*([\w+#-]*)[ \t]*$", re.M)
_MARKS = re.compile(r"[*_`#>]+|^\s*(?:[-+•]|\d+[.)])\s+", re.M)
_NAME = re.compile(r"\b(?:def|class|function|fn|func|struct|interface|const|let|var|CREATE TABLE|SELECT)\s+([A-Za-z_]\w*)")

_KIND = (
    ("doubt", re.compile(r"^(?:wait\b|hmm+\b|hold on|but\b|however\b|actually\b|no[,.]|not (?:quite|sure)|on second thought|i(?:'m| am) not sure|oops|"
                         r"espera\b|mas\b|por[ée]m\b|na verdade|n[ãa]o tenho certeza|opa\b)|\b(?:i was wrong|that(?:'s| is) (?:wrong|not right)|mistake|me enganei|est[áa] errado)\b", re.I)),
    ("turn", re.compile(r"^(?:alternatively|or (?:maybe|perhaps|i|we)|another (?:way|option|approach|idea)|instead\b|what if|maybe i|"
                        r"alternativamente|ou (?:talvez|ent[ãa]o)|outra (?:forma|op[çc][ãa]o|ideia)|em vez disso|e se\b)", re.I)),
    ("check", re.compile(r"\b(?:let me (?:check|verify|double|re-?check|confirm|test)|double[- ]check|verify(?:ing)?\b|check(?:ing)?\s*:|make sure|sanity check|"
                         r"(?:vamos|vou|deixa eu) (?:conferir|verificar|checar)|conferindo|verificando|para ter certeza)\b", re.I)),
    ("goal", re.compile(r"\b(?:the user|user|they|he|she|the question|this question)\b[^.!?]{0,40}\b(?:wants?|asks?|asked|asking|needs?|is (?:about|asking)|would like|requests?)\b|"
                        r"^(?:goal|task|objetivo|tarefa)\s*:|\bo usu[áa]rio (?:quer|pede|pediu|perguntou|pergunta|est[áa] perguntando|precisa)\b", re.I)),
    ("result", re.compile(r"^(?:so\b|thus\b|therefore\b|hence\b|in (?:short|summary|conclusion)|finally\b|final answer|the answer|overall\b|"
                          r"ent[ãa]o\b|portanto\b|logo[,]|assim[,]|em resumo|por fim|a resposta|concluindo)", re.I)),
)
_SUM = re.compile(r"\d[\d.,]*\s*(?:[=×·*/÷+≈^]|\s-\s)\s*[\w(√]|[=≈]\s*-?\d|\bsqrt\b|√\s*\d")


@dataclass(frozen=True)
class Idea:
    kind: str
    label: str
    text: str
    words: frozenset = field(default_factory=frozenset)


def stem(word: str) -> str:
    """Words that differ only by an ending count as one: droplets/droplet, refracts/refraction, cores/cor."""
    w = word.casefold().replace("’", "'").removesuffix("'s")
    if len(w) > 5:
        for end in ("ations", "ation", "ções", "ção", "ings", "ing", "ies", "ed", "es", "s", "ly", "ive"):
            if w.endswith(end) and len(w) - len(end) >= 4:
                return w[:-len(end)]
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def content(text: str) -> list[str]:
    """The words that carry the meaning, in order, as they are written."""
    return [w for w in _WORD.findall(text) if len(w) > 1 and w.casefold().replace("’", "'") not in _STOP]


def words(text: str) -> frozenset:
    return frozenset(stem(w) for w in content(text) if not w[0].isdigit())


def plain(text: str) -> str:
    """Without Markdown's marks, on one line."""
    return " ".join(_MARKS.sub(" ", in_words(text)).split())


def name(text: str, known: Counter | None = None, wanted: frozenset = frozenset(), used: frozenset = frozenset(), longest: int = 26) -> str:
    """The one to four words a sentence is about, out of the sentence itself."""
    text = plain(text)
    runs: list[list] = []
    tokens = list(_WORD.finditer(text))
    for i, m in enumerate(tokens):
        w = m.group()
        low = w.casefold().replace("’", "'")
        good = low not in _STOP and (len(w) > 2 or w[0].isdigit() or w.isupper())
        near = bool(runs) and runs[-1][-1] == i - 1 and re.fullmatch(r"[ ’'\-]?", text[tokens[i - 1].end():m.start()]) is not None
        if good:
            runs[-1].append(i) if near else runs.append([i])
        elif low in _JOIN and near and runs[-1][-1] == i - 1 and len(runs[-1]) < 4:
            runs[-1].append(i)
    best, top = "", 0.0
    for run in runs:
        while run and tokens[run[-1]].group().casefold() in _JOIN:
            run.pop()
        for n in range(1, min(4, len(run)) + 1):
            for a in range(len(run) - n + 1):
                part = [tokens[k] for k in run[a:a + n]]
                if part[0].group().casefold() in _JOIN or part[-1].group().casefold() in _JOIN:
                    continue
                label = text[part[0].start():part[-1].end()]
                if len(label) > longest:
                    continue
                score = 0.0
                for m in part:
                    w = m.group()
                    if w.casefold() in _JOIN:
                        continue
                    s = stem(w)
                    score += (1.0 + 0.22 * min(4, (known or {}).get(s, 0)) + (0.7 if s in wanted else 0.0) + (0.5 if w[0].isupper() and m.start() else 0.0)
                              + min(len(w), 11) * 0.06 - (0.7 if w[0].isdigit() else 0.0))
                score /= 1.0 + 0.32 * (len(part) - 1)
                if a + n == len(run) and tokens[run[0]].start() <= 4 and text[part[-1].end():part[-1].end() + 1] == ":":
                    score += 1.4                                  # "Snell's law: ...": the text names its subject itself
                if label.casefold() in used:
                    score *= 0.55
                if score > top:
                    best, top = label, score
    return best[:1].upper() + best[1:]


def kind_of(text: str) -> str:
    text = plain(text)
    for kind, pattern in _KIND:
        if pattern.search(text):
            return kind
    return "sum" if _SUM.search(text) else "idea"


class Reader:
    """Reads a text as it arrives; ``feed`` and ``close`` give the ideas that are complete."""

    ENOUGH, SHORT = 70, 24      # characters: shorter sentences wait for the next one, unless they say how a thought turns

    def __init__(self, question: str = "") -> None:
        self.wanted = words(question)
        self.known: Counter = Counter()
        self.used: set[str] = set()
        self._rest = ""
        self._held = ""
        self._code: list[str] | None = None
        self._lang = ""

    @property
    def pending(self) -> str:
        """What has been read and is not an idea yet: the one that is forming."""
        return (self._held + " " + self._rest).strip()

    def feed(self, chunk: str) -> list[Idea]:
        self._rest += chunk
        out: list[Idea] = []
        while True:
            fence = _FENCE.search(self._rest)
            if self._code is not None:
                if fence is None:
                    return out
                out += self._listing(self._rest[:fence.start()])
                self._rest, self._code = self._rest[fence.end():], None
                continue
            if fence is not None and self._rest[fence.end():fence.end() + 1] == "\n":
                before, self._lang = self._rest[:fence.start()], fence.group(1)
                out += self._sentences(before, False)
                if len(self._held) < 48:                      # "In code:" is not an idea of its own
                    self._held = ""
                out += self._sentences("", True)
                self._rest, self._code = self._rest[fence.end() + 1:], []
                continue
            break
        cut = max((m.end() for m in _END.finditer(self._rest)), default=0)
        tail = self._rest[cut:]
        if tail.lstrip().startswith("`"):                     # maybe the beginning of a fence: wait for its line
            pass
        done, self._rest = self._rest[:cut], tail
        return out + self._sentences(done, False)

    def close(self) -> list[Idea]:
        rest, self._rest = self._rest, ""
        if self._code is not None:
            self._code = None
            return self._listing(rest)
        return self._sentences(rest, True)

    # -- inside --------------------------------------------------------------------------------------------------
    def _sentences(self, text: str, last: bool) -> list[Idea]:
        out: list[Idea] = []
        at = 0
        for m in [*_END.finditer(text), None]:
            piece = plain(text[at:m.start() if m else len(text)])
            broke = m is not None and "\n" in m.group()
            at = m.end() if m else at
            if piece:
                turns = kind_of(piece) not in ("idea", "sum")
                if self._held and turns:
                    out += self._idea()
                self._held = f"{self._held} {piece}".strip()
            if self._held and ((broke and (len(self._held) >= self.SHORT or kind_of(self._held) != "idea")) or len(self._held) >= self.ENOUGH):
                out += self._idea()
        if last and self._held:
            out += self._idea()
        return out

    def _idea(self) -> list[Idea]:
        text, self._held = self._held, ""
        mine = content(text)
        for w in mine:
            self.known[stem(w)] += 1
        label = name(text, self.known, self.wanted, frozenset(self.used))
        if not label:
            return []
        self.used.add(label.casefold())
        return [Idea(kind_of(text), label, text, words(text))]

    def _listing(self, code: str) -> list[Idea]:
        found = _NAME.search(code)
        label = found.group(1) if found else (self._lang or "code").capitalize()
        if not code.strip():
            return []
        return [Idea("code", label[:26], code.strip("\n"), words(" ".join(re.findall(r"[A-Za-z]{3,}", code))))]


def alike(a: frozenset, b: frozenset) -> float:
    """How much two ideas are about the same thing: 0 to 1, by the words they share."""
    if not a or not b:
        return 0.0
    both = len(a & b)
    return both / min(len(a), len(b)) * min(1.0, both / 2)
