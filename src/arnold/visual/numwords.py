"""Spelled-out numbers -> digits, for the visual checks only (pure, English and Portuguese).

With the voice on, Arnold is told to write for the ear, and models then spell their figures out:
"about seventy eight percent nitrogen, twenty one percent oxygen". Every check that looks for
figures in an answer (``fit``, ``choose.quantitative``, the answer extraction) counted digits, so a
spoken-style answer looked like it held no numbers and no chart was ever offered. ``digits`` rewrites
the number words of a text as digits for those checks; the stored reply is never changed.

Only runs that are clearly figures are rewritten: a value of ten or more ("twenty one"), a decimal
("one point four"), or a small number followed by a unit of scale or a percent ("two billion",
"five percent"). "One of the reasons" or "two ideas" stay as they are.
"""
from __future__ import annotations

import re

_EN = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
       "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
       "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
       "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_PT = {"zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "três": 3, "tres": 3, "quatro": 4, "cinco": 5,
       "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13,
       "catorze": 14, "quatorze": 14, "quinze": 15, "dezesseis": 16, "dezasseis": 16, "dezessete": 17,
       "dezassete": 17, "dezoito": 18, "dezenove": 19, "dezanove": 19, "vinte": 20, "trinta": 30,
       "quarenta": 40, "cinquenta": 50, "cinqüenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80,
       "noventa": 90, "cem": 100, "cento": 100, "duzentos": 200, "duzentas": 200, "trezentos": 300,
       "trezentas": 300, "quatrocentos": 400, "quatrocentas": 400, "quinhentos": 500, "quinhentas": 500,
       "seiscentos": 600, "seiscentas": 600, "setecentos": 700, "setecentas": 700, "oitocentos": 800,
       "oitocentas": 800, "novecentos": 900, "novecentas": 900}
_UNITS = dict(_EN, **_PT)
_HUNDRED = {"hundred"}
_THOUSAND = {"thousand", "mil"}
_POINT = {"point", "vírgula", "virgula"}
_JOIN = {"and", "e", "-"}
_SCALE_AFTER = re.compile(r"^\s*(?:percent|per\s*cent|%|million|billion|trillion|thousand|hundred|por\s*cento|"
                          r"milh(?:ão|ao|ões|oes)|bilh(?:ão|ao|ões|oes)|trilh(?:ão|ao|ões|oes)|mil\b)", re.I)
_WORD = re.compile(r"[A-Za-zÀ-ÿ]+|-")
_ALL = set(_UNITS) | _HUNDRED | _THOUSAND | _POINT | _JOIN


def _value(words: list[str]) -> tuple[float, bool]:
    """(value, is_decimal) of a run of number words; raises ValueError when it does not parse."""
    total, current, decimal, places, seen, after_hundred = 0, 0, False, "", False, False
    for w in words:
        if w in _JOIN:
            continue
        if w in _POINT:
            if decimal or not seen:
                raise ValueError(w)
            decimal = True
            continue
        if decimal:
            if w not in _UNITS or _UNITS[w] > 9:
                raise ValueError(w)
            places += str(_UNITS[w])
            continue
        if w in _UNITS:
            v = _UNITS[w]
            if 10 <= current <= 99 and 10 <= v <= 90 and not after_hundred:
                current = current * 100 + v               # a year said in pairs: "nineteen sixty" -> 1960
            else:
                current += v
        elif w in _HUNDRED:
            current = max(1, current) * 100
            after_hundred = True
        elif w in _THOUSAND:
            total += max(1, current) * 1000
            current = 0
            after_hundred = True
        seen = True
    if decimal and not places:
        raise ValueError("point")
    whole = total + current
    return (float(f"{whole}.{places}") if decimal else float(whole)), decimal


def digits(text: str) -> str:
    """``text`` with clear spelled-out figures written as digits (see the module notes)."""
    if not text:
        return text
    out, pos = [], 0
    tokens = [(m.start(), m.end(), m.group(0).lower()) for m in _WORD.finditer(text)]
    i = 0
    while i < len(tokens):
        start, end, word = tokens[i]
        if word not in _UNITS and word not in _HUNDRED and word not in _THOUSAND:
            i += 1
            continue
        if word == "cento" and (i + 1 >= len(tokens) or tokens[i + 1][2] != "e"):
            i += 1                                            # "por cento" is "percent", not a hundred
            continue
        j = i
        run = []
        while j < len(tokens) and tokens[j][2] in _ALL:
            gap = text[tokens[j - 1][1]:tokens[j][0]] if j > i else ""
            if j > i and gap.strip(" -"):                       # punctuation ends a run
                break
            run.append(tokens[j][2])
            j += 1
        while run and (run[-1] in _JOIN or run[-1] in _POINT):  # "seventy and", "one point" (no decimals)
            run.pop()
            j -= 1
        if not run:
            i += 1
            continue
        try:
            value, decimal = _value(run)
        except ValueError:
            i = j
            continue
        run_end = tokens[j - 1][1]
        if value >= 10 or decimal or _SCALE_AFTER.match(text[run_end:run_end + 16]):
            out.append(text[pos:start])
            out.append(f"{value:g}" if decimal else str(int(value)))
            pos = run_end
        i = j
    out.append(text[pos:])
    return "".join(out)
