"""Turn a streaming reply into speakable chunks (pure, no Qt).

The reply arrives token by token. ``SpeechSegmenter.feed(text, final)`` is called with the
whole text so far and returns the new chunks whose end is certain: a sentence ending, a line
break, or a long clause. Every chunk keeps its *raw* span ``[start, end)`` in the reply, so
the chat can highlight exactly what has been spoken. Fenced blocks (code, ``diagram``) are
never spoken. ``speakable()`` removes markdown so the voice does not read symbols. A formula is never cut
in two and is read as a person would read it (``maths.speech``); of a table only its headings are said,
because nobody follows forty cells by ear and the table is on the screen.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..maths.find import formulas
from ..maths.speech import say
from ..visual import claims

_ABBREV = {"e.g", "i.e", "etc", "vs", "mr", "mrs", "ms", "dr", "sr", "jr", "st", "no", "fig", "approx", "ex",
           "sra", "srta", "pág", "obs", "aprox"}
_END = re.compile(r"[.!?…]+[\"')\]]*(?=\s)|\n")
_FENCE = re.compile(r"^[ \t]*```", re.M)
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_SHOWN = re.compile(r"!\[\[[^\]\n]*\]\]|!\[[^\]\n]*\]\([^)\n]*\)")               # a picture is seen, not said
_WIKI = re.compile(r"\[\[([^\]|\n]+)(?:\|([^\]\n]*))?\]\]")
_URL = re.compile(r"https?://\S+")
_EMPH = re.compile(r"(\*\*|__|\*|~~|`)")
_LIST = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+", re.M)
_HEAD = re.compile(r"^[ \t]*#{1,6}[ \t]*", re.M)
_SPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class Chunk:
    index: int
    start: int
    end: int
    text: str           # what the voice says


# -- what the voice says ---------------------------------------------------------------------------
# The synthesizer reads what it is given: "*", "#", "|", "->" and "(" come out as noises or as words
# ("asterisk", "slash"), and markdown leaks in from the model's habits. ``speakable`` turns the raw
# text into the sentence a person would say, in English or Portuguese (``lang`` from the voice).
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\uFE0F\u200D\u20E3]+")
_TAG = re.compile(r"</?[a-zA-Z][^<>]{0,60}>")
_TABLE_RULE = re.compile(r"^[ \t]*\|?[ \t]*:?-{2,}:?[ \t]*(?:\|[ \t]*:?-{2,}:?[ \t]*)*\|?[ \t]*$", re.M)
_HRULE = re.compile(r"^[ \t]*(?:-{3,}|\*{3,}|_{3,}|={3,})[ \t]*$", re.M)
_QUOTE = re.compile(r"^[ \t]*>+[ \t]?", re.M)
_FOOTNOTE = re.compile(r"\[\^?\d{1,3}\]")
_LATEX = re.compile(r"\\\(|\\\)|\\\[|\\\]|\$\$|\$(?!\s?\d)")
_WORDS = {
    "en": {"to": " to ", "from": " from ", "and": " and ", "so": ", so ", "times": " times ", "div": " divided by ",
           "pm": " plus or minus ", "about": "about ", "ne": " is not ", "le": " at most ", "ge": " at least ",
           "lt": " less than ", "gt": " more than ", "eq": " equals ", "plus": " plus ", "minus": " minus ",
           "range": " to ", "per": " per ", "or": " or ", "deg": " degrees", "degC": " degrees Celsius",
           "degF": " degrees Fahrenheit", "number": "number ", "squared": " squared", "cubed": " cubed",
           "power": " to the power of ", "sqrt": "the square root of ", "over": " over ", "pi": "pi",
           "infinity": "infinity", "percent": " percent", "of": "of"},
    "pt": {"to": " para ", "from": " de ", "and": " e ", "so": ", então ", "times": " vezes ",
           "div": " dividido por ", "pm": " mais ou menos ", "about": "cerca de ", "ne": " diferente de ",
           "le": " no máximo ", "ge": " pelo menos ", "lt": " menor que ", "gt": " maior que ", "eq": " igual a ",
           "plus": " mais ", "minus": " menos ", "range": " a ", "per": " por ", "or": " ou ", "deg": " graus",
           "degC": " graus Celsius", "degF": " graus Fahrenheit", "number": "número ", "squared": " ao quadrado",
           "cubed": " ao cubo", "power": " elevado a ", "sqrt": "a raiz quadrada de ", "over": " sobre ",
           "pi": "pi", "infinity": "infinito", "percent": " por cento", "of": "de"},
}
_ABBREVIATIONS = {
    "en": [(r"\be\.g\.", "for example"), (r"\bi\.e\.", "that is"), (r"\betc\.", "et cetera"),
           (r"\bvs\.?(?=\s)", "versus"), (r"\bapprox\.", "approximately"), (r"\bno\.(?=\s*\d)", "number"),
           (r"\bDr\.(?=\s+[A-Z])", "Doctor"), (r"\bMr\.(?=\s+[A-Z])", "Mister"), (r"\bMrs\.(?=\s+[A-Z])", "Missus"),
           (r"\bMs\.(?=\s+[A-Z])", "Miz"), (r"\bcf\.", "compare"), (r"\bw/o\b", "without"), (r"\bw/(?=\s)", "with")],
    "pt": [(r"\bex\.:?", "por exemplo"), (r"\bp\.\s?ex\.", "por exemplo"), (r"\betc\.", "etcétera"),
           (r"\bvs\.?(?=\s)", "versus"), (r"\baprox\.", "aproximadamente"), (r"\bn[º°o]\.?(?=\s*\d)", "número "),
           (r"\bSr\.(?=\s+[A-Z])", "senhor"), (r"\bSra\.(?=\s+[A-Z])", "senhora"), (r"\bDr\.(?=\s+[A-Z])", "doutor"),
           (r"\bDra\.(?=\s+[A-Z])", "doutora"), (r"\bobs\.:?", "observação:")],
}
_UNITS = {
    "en": [("km/h", "kilometers per hour"), ("m/s²", "meters per second squared"), ("m/s", "meters per second"),
           ("km²", "square kilometers"), ("m²", "square meters"), ("km³", "cubic kilometers"), ("m³", "cubic meters"),
           ("kWh", "kilowatt hours"), ("mph", "miles per hour"), ("km", "kilometers"), ("cm", "centimeters"),
           ("mm", "millimeters"), ("kg", "kilograms"), ("mg", "milligrams"), ("GHz", "gigahertz"),
           ("MHz", "megahertz"), ("kHz", "kilohertz"), ("Hz", "hertz"), ("GB", "gigabytes"), ("MB", "megabytes"),
           ("TB", "terabytes"), ("KB", "kilobytes"), ("ms", "milliseconds"), ("kW", "kilowatts"), ("MW", "megawatts"),
           ("GW", "gigawatts"), ("mL", "milliliters"), ("ml", "milliliters"), ("lbs", "pounds"), ("ft", "feet"),
           ("min", "minutes"), ("hrs", "hours"), ("yrs", "years"), ("sec", "seconds"),
           ("in", None), ("m", "meters"), ("g", "grams"), ("L", "liters"), ("h", "hours")],
    "pt": [("km/h", "quilômetros por hora"), ("m/s²", "metros por segundo ao quadrado"), ("m/s", "metros por segundo"),
           ("km²", "quilômetros quadrados"), ("m²", "metros quadrados"), ("km³", "quilômetros cúbicos"),
           ("m³", "metros cúbicos"), ("kWh", "quilowatts-hora"), ("km", "quilômetros"), ("cm", "centímetros"),
           ("mm", "milímetros"), ("kg", "quilos"), ("mg", "miligramas"), ("GHz", "gigahertz"), ("MHz", "megahertz"),
           ("kHz", "quilohertz"), ("Hz", "hertz"), ("GB", "gigabytes"), ("MB", "megabytes"), ("TB", "terabytes"),
           ("ms", "milissegundos"), ("kW", "quilowatts"), ("MW", "megawatts"), ("GW", "gigawatts"),
           ("mL", "mililitros"), ("ml", "mililitros"), ("min", "minutos"), ("seg", "segundos"), ("m", "metros"),
           ("g", "gramas"), ("L", "litros"), ("h", "horas")],
}
_CURRENCY = {"en": [(r"R\$", "reais"), (r"US\$|\$", "dollars"), ("€", "euros"), ("£", "pounds"), ("¥", "yen"),
                    ("₹", "rupees")],
             "pt": [(r"R\$", "reais"), (r"US\$|\$", "dólares"), ("€", "euros"), ("£", "libras"), ("¥", "ienes"),
                    ("₹", "rúpias")]}
_MAGNITUDE = r"(?:\s*(?:thousand|million|billion|trillion|mil|milh(?:ão|ões|ao|oes)|bilh(?:ão|ões|ao|oes)|" \
             r"trilh(?:ão|ões|ao|oes)|bn|mn|[kKMBT](?![a-zA-Z])))?"
_FRACTIONS = {"en": {"1/2": "one half", "1/3": "one third", "2/3": "two thirds", "1/4": "one quarter",
                     "3/4": "three quarters", "1/10": "one tenth"},
              "pt": {"1/2": "meio", "1/3": "um terço", "2/3": "dois terços", "1/4": "um quarto",
                     "3/4": "três quartos", "1/10": "um décimo"}}
_MAG_WORD = {"en": {"k": " thousand", "K": " thousand", "M": " million", "B": " billion", "bn": " billion",
                    "mn": " million", "T": " trillion"},
             "pt": {"k": " mil", "K": " mil", "M": " milhões", "B": " bilhões", "bn": " bilhões", "mn": " milhões",
                    "T": " trilhões"}}
_NUM = r"\d+(?:[.,]\d+)*"


def _lang(lang: str) -> str:
    return "pt" if (lang or "").lower().startswith("pt") else "en"


def _table_row(m: re.Match) -> str:
    cells = [c.strip() for c in m.group(0).strip().strip("|").split("|")]
    return ", ".join(c for c in cells if c) + "."


def _latex(text: str, w: dict) -> str:
    text = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", lambda m: f"{m.group(1)}{w['over']}{m.group(2)}", text)
    text = re.sub(r"\\sqrt\{([^{}]*)\}", lambda m: w["sqrt"] + m.group(1), text)
    text = re.sub(r"\\(?:times|cdot)\b", w["times"], text)
    text = re.sub(r"\\(?:approx|sim)\b", " ~", text)
    text = re.sub(r"\\(?:leq?|le)\b", " ≤ ", text)
    text = re.sub(r"\\(?:geq?|ge)\b", " ≥ ", text)
    text = re.sub(r"\\(?:neq?)\b", " ≠ ", text)
    text = re.sub(r"\\pi\b", " pi ", text)
    text = re.sub(r"\\infty\b", " " + w["infinity"] + " ", text)
    text = re.sub(r"\\(?:text|mathrm|mathbf|mathit|operatorname)\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\([a-zA-Z]+)", r"\1", text)                 # \alpha -> alpha, \Delta -> Delta
    return text


def speakable(raw: str, lang: str = "en") -> str:
    """The words to say for a piece of the reply (markdown, symbols and units spelled out, never read)."""
    L = _lang(lang)
    w = _WORDS[L]
    found = formulas(raw)
    for f in reversed(found):
        raw = f"{raw[:f.start]} {say(f.of(raw), L)} {raw[f.end:]}"
    text = _WIKI.sub(lambda m: m.group(2) or m.group(1).replace("#", ", "), _SHOWN.sub(" ", raw))
    text = _LINK.sub(r"\1", text)
    text = _URL.sub("link", text)
    text = _TAG.sub(" ", text)
    text = _EMOJI.sub(" ", text)
    text = _FOOTNOTE.sub("", text)
    text = _TABLE_RULE.sub("", text)
    text = re.sub(r"^[ \t]*\|.*\|[ \t]*$", _table_row, text, flags=re.M)
    text = _HRULE.sub("", text)
    text = _QUOTE.sub("", text)
    text = _HEAD.sub("", text)
    text = _LIST.sub("", text)
    text = _EMPH.sub("", text)
    text = re.sub(r"(?<!\w)_(\S[^_]*?)_(?!\w)", r"\1", text)      # _italic_ but not snake_case
    # currency before the number: "$5 billion" -> "5 billion dollars", "R$ 20" -> "20 reais"
    for sym, word in _CURRENCY[L]:
        text = re.sub(r"(?:" + sym + r")\s?(" + _NUM + r")(" + _MAGNITUDE + r")",
                      lambda m, word=word: f"{m.group(1)}{_MAG_WORD[L].get(m.group(2).strip(), m.group(2))} {word}",
                      text)
    text = _LATEX.sub(" ", text)
    if "\\" in text:
        text = _latex(text, w)
    for pattern, said in _ABBREVIATIONS[L]:
        text = re.sub(pattern, said, text)
    text = re.sub(r"\band/or\b", "and or", text)
    text = re.sub(r"\be/ou\b", "e ou", text)
    text = re.sub(r"\b(about|around|roughly|approximately|cerca de|aproximadamente|uns|umas)\s*[~≈∼]\s*", r"\1 ",
                  text, flags=re.I)
    text = re.sub(r"(?<=[\w)%])[ \t]*\n+", ". ", text)                        # a line end is a sentence end
    #                                                   ("Steps:\n" keeps its colon: a pause, not a stop)
    # numbers with a short magnitude: "2.1B" -> "2.1 billion", "300k" -> "300 thousand"
    text = re.sub(r"\b(" + _NUM + r")(k|K|M|B|T|bn|mn)\b", lambda m: m.group(1) + _MAG_WORD[L][m.group(2)], text)
    # temperatures and angles
    text = re.sub(r"(\d)\s?°\s?C\b", r"\1" + w["degC"], text)
    text = re.sub(r"(\d)\s?°\s?F\b", r"\1" + w["degF"], text)
    text = re.sub(r"(\d)\s?°", r"\1" + w["deg"], text)
    # units after a number
    for unit, said in _UNITS[L]:
        if said is None:
            continue
        text = re.sub(r"(?<=\d)\s?" + re.escape(unit) + r"(?![\w²³/])", " " + said, text)
    # powers and roots
    text = re.sub(r"(\w)\s?(?:\^2|²)", r"\1" + w["squared"], text)
    text = re.sub(r"(\w)\s?(?:\^3|³)", r"\1" + w["cubed"], text)
    text = re.sub(r"(\w)\s?\^\s?\{?(-?\w+)\}?", lambda m: m.group(1) + w["power"] + m.group(2), text)
    text = re.sub(r"√\s?(\w+)", lambda m: w["sqrt"] + m.group(1), text)
    # fractions, ratios, dates and "and/or"
    for frac, said in _FRACTIONS[L].items():
        text = re.sub(r"(?<![\d/])" + re.escape(frac) + r"(?![\d/])", said, text)
    text = re.sub(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b", r"\1 \2 \3", text)           # a date, digit groups
    text = re.sub(r"\b24/7\b", "twenty four seven" if L == "en" else "24 horas por dia", text)
    text = re.sub(r"(?<=\d)\s?/\s?(?=\d)", w["over"], text)
    text = re.sub(r"(?<=[A-Za-zÀ-ÿ])\s?/\s?(?=[A-Za-zÀ-ÿ])", w["per"] if False else w["or"], text)
    # arrows and math between things
    text = re.sub(r"\s*(?:<->|<=>|↔|⇔)\s*", w["and"], text)
    text = re.sub(r"\s*(?:=>|⇒|⟹)\s*", w["so"], text)
    text = re.sub(r"\s*(?:-+>|→|⟶|➔|➜|➝|►|▶|⇨)\s*", w["to"], text)
    text = re.sub(r"\s*(?:<-+|←|⟵)\s*", w["from"], text)
    text = re.sub(r"(?<=\d)\s?[×x]\s?(?=\d)", w["times"], text)
    text = re.sub(r"\s?[×÷]\s?", lambda m: w["times"] if "×" in m.group(0) else w["div"], text)
    text = re.sub(r"\s?±\s?", w["pm"], text)
    text = re.sub(r"(?:~|≈|∼)\s?(?=\d)", w["about"], text)
    text = re.sub(r"\s?≠\s?", w["ne"], text)
    text = re.sub(r"\s?(?:≤|<=)\s?", w["le"], text)
    text = re.sub(r"\s?(?:≥|>=)\s?", w["ge"], text)
    text = re.sub(r"(?<=[\w)])\s?<\s?(?=[\w(])", w["lt"], text)
    text = re.sub(r"(?<=[\w)])\s?>\s?(?=[\w(])", w["gt"], text)
    text = re.sub(r"(?<=[\w)])\s?=\s?(?=[\w(-])", w["eq"], text)
    text = re.sub(r"(?<=\d)\s?\+\s?(?=\d)", w["plus"], text)
    text = re.sub(r"(?<=[\w)])\s+\+\s+(?=[\w(])", w["plus"], text)                # "x^2 + y^2"
    text = re.sub(r"\bC\+\+", "C plus plus", text)
    text = re.sub(r"(?<=\d)\s?[−–]\s?(?=\d)", w["range"], text)                    # "10–20" is a range
    text = re.sub(r"(?<=\d)\s+-\s+(?=\d)", w["minus"], text)                       # "5 - 3"
    text = re.sub(r"(?<=\d)-(?=\d)", w["range"], text)                             # "1990-2000"
    text = re.sub(r"(?<![\w])−\s?(?=\d)", w["minus"].strip() + " ", text)
    text = re.sub(r"(?<=\d)\s?\*\s?(?=\d)", w["times"], text)
    text = re.sub(r"#\s?(?=\d)", w["number"], text)
    text = text.replace("∞", " " + w["infinity"] + " ").replace("π", " pi ")
    text = re.sub(r"(\d)\s?%", r"\1" + w["percent"], text)
    text = text.replace("&", w["and"])
    # f(x), O(n log n): a function of something, not a pause
    text = re.sub(r"\b([A-Za-z])\(([^()]{1,30})\)", lambda m: f"{m.group(1)} {w['of']} {m.group(2)}", text)
    # brackets read as pauses; symbols that have no sound are dropped
    text = re.sub(r"\s*\(\s*", ", ", text)
    text = re.sub(r"\s*\)\s*", ", ", text)
    text = re.sub(r"\s+[—–-]{1,2}\s+|\s*—\s*", ", ", text)
    text = re.sub(r"[\[\]{}<>|*#_~^`\\•·▪◦●○■□✓✔✗✘★☆→←↑↓]+", " ", text)
    text = re.sub(r"[“”\"«»]|(?<!\w)['‘’]|['‘’](?!\w)", "", text)
    text = text.replace("...", "…")
    text = _SPACE.sub(" ", text).strip()
    text = re.sub(r"\s+([,.;:!?…])", r"\1", text)
    text = re.sub(r"([,;:])(?:\s*[,;:])+", r"\1", text)                            # ", ," -> ","
    text = re.sub(r"^[,;:.\s]+|[,;\s]+$", "", text)                                # a final ":" is a pause
    text = re.sub(r",\s*([.!?…])", r"\1", text)
    return text


def _solid(text: str, more: bool) -> tuple[str, int]:
    """(the same text with every formula as one long word, so that nothing cuts it, where a formula that is still being
    written begins)"""
    until = len(text)
    for f in formulas(text, more):
        text = text[:f.start] + "x" * (f.end - f.start) + text[f.end:]
        if not f.closed:
            until = f.start
    return text, until


_TABLE_ROW = re.compile(r"[ \t]*\|")
_TABLE_SAID = {"en": "There is a table on the screen", "pt": "Há uma tabela na tela"}


def _headings(line: str, lang: str) -> str:
    """What is said of a table: that it is there, and what its columns are."""
    cells = [speakable(c, lang).rstrip(".") for c in line.strip().strip("|").split("|")]
    named = ", ".join(c for c in cells if c)
    lead = _TABLE_SAID[_lang(lang)]
    return f"{lead}: {named}." if named else f"{lead}."


def _is_abbreviation(text: str, dot: int) -> bool:
    j = dot
    while j > 0 and (text[j - 1].isalpha() or text[j - 1] == "."):
        j -= 1
    word = text[j:dot].lower().strip(".")
    return (len(word) == 1 and word.isalpha()) or word in _ABBREV


_CLAUSE = re.compile(r"[,;:]+(?=\s)|\s[\u2014\u2013-](?=\s)")


class SpeechSegmenter:
    FIRST_MIN = 2          # speak the very first sentence as soon as it ends (latency)
    FIRST_WORDS = 7        # ... or its first clause, or its first seven words: synthesis time grows with length
    MERGE_BELOW = 10       # later tiny sentences ride along with the next one
    LONG = 220             # no boundary this long: cut at a comma or a space

    def __init__(self, lang: str = "en") -> None:
        self.pos = 0
        self.count = 0
        self.in_fence = False
        self.in_table = False
        self.lang = lang                # "en" or "pt..." (the voice's language): how symbols are said

    def feed(self, text: str, final: bool = False) -> list[Chunk]:
        text = claims.mask(text)        # imaginary "[Screen shows …]" blocks are never spoken (same offsets)
        chunks: list[Chunk] = []
        solid, until = _solid(text, not final)
        if final:
            until = len(text)
        while self.pos < len(text):
            if self.in_fence:
                close = _FENCE.search(text, self.pos)
                if close is None:
                    if final:
                        self.pos = len(text)
                    break
                line_end = text.find("\n", close.end())
                if line_end < 0 and not final:
                    break
                self.pos = len(text) if line_end < 0 else line_end + 1
                self.in_fence = False
                continue
            if self.in_table or _TABLE_ROW.match(text, self.pos) and text[self.pos - 1:self.pos] in ("", "\n"):
                step = self._table(text, final, chunks)
                if step is None:
                    break                                       # the line that decides is still being written
                if step:
                    continue
            fence = _FENCE.search(text, self.pos)
            if fence is not None and fence.start() <= self.pos:
                # a fence opens right here: skip its opening line, then its body (never spoken)
                line_end = text.find("\n", fence.end())
                if line_end < 0:
                    if not final:
                        break
                    self.pos = len(text)
                    break
                self.pos = line_end + 1
                self.in_fence = True
                continue
            limit = min(fence.start() if fence else len(text), until)
            if limit <= self.pos:
                break
            cut = self._boundary(solid, self.pos, limit, final or fence is not None)
            if cut is None:
                break
            raw = text[self.pos:cut]
            said = speakable(raw, self.lang)
            if said and any(ch.isalnum() for ch in said):
                chunks.append(Chunk(self.count, self.pos, cut, said))
                self.count += 1
            self.pos = cut          # a fence starting here is skipped by the branch above
        return chunks

    def _table(self, text: str, final: bool, chunks: list):
        """A table's lines: True when one was passed over, False when this is no table, None when that is not certain yet."""
        end = text.find("\n", self.pos)
        if end < 0 and not final:
            return None
        stop = len(text) if end < 0 else end + 1
        line = text[self.pos:stop]
        if self.in_table:
            self.in_table = "|" in line
            if self.in_table:
                self.pos = stop
            return self.in_table
        after = text.find("\n", stop)
        under = text[stop:] if after < 0 else text[stop:after]
        if after < 0 and not final and not under.strip(" \t|:-"):
            return None
        if "-" not in under or not _TABLE_RULE.fullmatch(under):
            return False
        cut = len(text) if after < 0 else after + 1
        chunks.append(Chunk(self.count, self.pos, cut, _headings(line, self.lang)))
        self.count += 1
        self.pos, self.in_table = cut, True
        return True

    def _boundary(self, text: str, start: int, limit: int, closed: bool):
        """End offset of the next chunk in text[start:limit], or None if not certain yet."""
        segment_min = self.FIRST_MIN if self.count == 0 else self.MERGE_BELOW
        sentence = None
        for m in _END.finditer(text, start, limit):
            end = m.end()
            if m.group(0) != "\n" and m.group(0).startswith(".") and _is_abbreviation(text, m.start()):
                continue
            body = text[start:end].strip()
            if len(body) < segment_min and m.group(0) != "\n":
                continue
            sentence = end      # (a blank line: consume it)
            break
        if self.count == 0 and text[start:limit].strip():
            # The reply's first words: Kokoro needs 0.4 s for one word and 2.5 s for 25 (this PC), so a long
            # first sentence spoken whole kept Arnold silent for seconds after the reply appeared.
            # A first sentence already complete and short (up to 12 words) stays whole: no one-word tail.
            known = sentence if sentence is not None else (limit if closed and limit > start else None)
            early = self._early(text, start, limit)
            if early is not None and (known is None or (early < known and len(text[start:known].split()) > 12)):
                return early
        if sentence is not None:
            return sentence
        if closed and limit > start:
            return limit
        if limit - start > self.LONG:
            window = text[start:start + self.LONG]
            for sep in (", ", "; ", " - ", " "):
                k = window.rfind(sep)
                if k > 40:
                    return start + k + len(sep)
        return None

    def _early(self, text: str, start: int, limit: int):
        """End of the first clause (two words at least), or of the seventh word once an eighth has begun."""
        clause = next((c.end() for c in _CLAUSE.finditer(text, start, limit)
                       if len(text[start:c.start()].split()) >= 2), None)
        words = list(re.finditer(r"\S+", text[start:limit]))
        seventh = start + words[self.FIRST_WORDS - 1].end() if len(words) > self.FIRST_WORDS else None
        found = [x for x in (clause, seventh) if x is not None]
        return min(found) if found else None


# Short requests count too ("mostre o Brasil no mapa", "onde fica a Hungria?" were read as English): common verbs,
# question words and contractions that English does not use.
_PT_HINTS = re.compile(r"\b(você|não|está|são|também|então|porque|obrigad[oa]|olá|bom dia|boa noite|eu|isso|"
                       r"para|com|uma|mas|tudo|aqui|agora|ainda|mostre|mostra|desenhe|fa[cç]a|coloque|onde|fica|"
                       r"qual|quais|quando|quem|nesse|neste|nessa|nesta|esse|essa|meu|minha|seu|sua|dos|das|nos|"
                       r"nas|pelo|pela|sobre|muito|mais|menos|globo|mapa(?! mundi)|gr[aá]fico|"
                       # the Conversational Cortex's short replies ("De nada!", "Valeu!", "Pode deixar!"); no word
                       # that is English too ("legal", "to")
                       r"de nada|precis\w*|fique|fico|vontade|tchau|valeu|beleza|pode|deixa\w*|durma|igualmente|"
                       r"disponha|feliz|ajud\w*|que|bem|estou|sempre|prazer|abra[cç]o|demais|noite|oi|como|vai|certo|"
                       # short answers with a date ("366 dias. Tem um dia extra, o 29 de fevereiro.")
                       r"tem|t[eê]m|dias?|anos?|hoje|ontem|amanh[aã]|faz|janeiro|fevereiro|mar[cç]o|abril|maio|"
                       r"junho|julho|agosto|setembro|outubro|novembro|dezembro)\b", re.I)
_EN_HINTS = re.compile(r"\b(the|you|and|is|are|it|that|this|with|for|what|have|not|of)\b", re.I)


def looks_portuguese(text: str) -> bool:
    sample = text[:400]
    pt = len(_PT_HINTS.findall(sample)) + 2 * len(re.findall(r"[ãõçáéíóúâêôà]", sample, re.I))
    en = len(_EN_HINTS.findall(sample))
    return pt > en
