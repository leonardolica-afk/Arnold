"""Exact answers no model is needed for: sums, percentages, unit conversions, the clock and the calendar (English and
Portuguese; pure, no Qt, no model). ``answer`` returns the sentence to say, or None: anything it does not understand
completely belongs to a model."""
from __future__ import annotations

import ast
import datetime as _dt
import re
import unicodedata
from fractions import Fraction
from typing import Optional

MAX_CHARS = 90
_LEAD = re.compile(r"^(?:(?:hey|hi|hello|ok|okay|so|oi|ola|please|por favor|e ai|quick question|arnold)[\s,!:.]+)+")
_ASK = re.compile(r"^(?:what(?:'s| is| are)|whats|how much (?:is|are|does)|how many (?:is|are)|calculate|compute|work out|solve|tell me|"
                  r"can you (?:tell me|calculate|compute|work out)|quanto (?:e|sao|da|fica)|quantos sao|calcul[ea]|qual (?:e )?o (?:valor|resultado) de|"
                  r"me diga|convert|converta|converte)\s+(?:what(?:'s| is)\s+|quanto (?:e|da)\s+)?")
_WORDS = ((r"\bmultiplied by\b|\btimes\b|\bvezes\b|(?<=[\d)])\s*[x\u00d7]\s*(?=[\d(])", " * "), (r"\bdivided by\b|\bdividido por\b|\u00f7", " / "),
          (r"\bplus\b|\bmais\b", " + "), (r"\bminus\b|\bmenos\b|\u2212", " - "), (r"\bsquared\b|\bao quadrado\b|\u00b2", " ** 2"),
          (r"\bcubed\b|\bao cubo\b|\u00b3", " ** 3"), (r"\bto the power of\b|\belevado a\b|\^", " ** "),
          (r"%\s*(?:of|de|do|da)\b|\bper ?cent of\b|\bpor cento de\b", " / 100 * "))
_ROOT = re.compile(r"^(?:the )?(square|cube) root of ([\d.,]+)$|^(?:a )?raiz (quadrada|cubica) de ([\d.,]+)$")

# name -> (what it measures, how many of its base unit); temperatures are handled by themselves
_UNITS: dict[str, tuple[str, Fraction]] = {}


def _unit(kind: str, factor: str, names: str) -> None:
    for name in names.split("|"):
        _UNITS[name] = (kind, Fraction(factor))


_unit("length", "1", "m|meter|meters|metre|metres|metro|metros")
_unit("length", "1000", "km|kms|kilometer|kilometers|kilometre|kilometres|quilometro|quilometros")
_unit("length", "0.01", "cm|centimeter|centimeters|centimetre|centimetres|centimetro|centimetros")
_unit("length", "0.001", "mm|millimeter|millimeters|millimetre|millimetres|milimetro|milimetros")
_unit("length", "1609.344", "mi|mile|miles|milha|milhas")
_unit("length", "0.3048", "ft|foot|feet|pe|pes")
_unit("length", "0.0254", "inch|inches|polegada|polegadas")
_unit("length", "0.9144", "yd|yard|yards|jarda|jardas")
_unit("length", "1852", "nautical mile|nautical miles|milha nautica|milhas nauticas")
_unit("mass", "1", "kg|kgs|kilo|kilos|kilogram|kilograms|quilo|quilos|quilograma|quilogramas")
_unit("mass", "0.001", "g|gram|grams|grama|gramas")
_unit("mass", "0.45359237", "lb|lbs|pound|pounds|libra|libras")
_unit("mass", "0.028349523125", "oz|ounce|ounces|onca|oncas")
_unit("mass", "6.35029318", "stone|stones")
_unit("mass", "1000", "tonne|tonnes|ton|tons|tonelada|toneladas")
_unit("volume", "1", "l|liter|liters|litre|litres|litro|litros")
_unit("volume", "0.001", "ml|milliliter|milliliters|millilitre|millilitres|mililitro|mililitros")
_unit("volume", "3.785411784", "gallon|gallons|galao|galoes")
_unit("volume", "0.2365882365", "cup|cups")
_unit("time", "1", "second|seconds|segundo|segundos")
_unit("time", "60", "minute|minutes|minuto|minutos")
_unit("time", "3600", "hour|hours|hora|horas")
_unit("time", "86400", "day|days|dia|dias")
_unit("time", "604800", "week|weeks|semana|semanas")
_unit("speed", "1", "m/s|meters per second|metres per second|metros por segundo")
_unit("speed", "5/18", "km/h|kph|kmh|kilometers per hour|kilometres per hour|quilometros por hora")
_unit("speed", "0.44704", "mph|miles per hour|milhas por hora")
_unit("data", "1", "mb|megabyte|megabytes")
_unit("data", "1000", "gb|gigabyte|gigabytes")
_unit("data", "1000000", "tb|terabyte|terabytes")
_HEAT = {n: k for k, names in {"C": "c|\u00b0c|celsius|degrees celsius|degrees c|graus celsius|graus", "F": "f|\u00b0f|fahrenheit|degrees fahrenheit|degrees f|graus fahrenheit",
                               "K": "k|kelvin|kelvins"}.items() for n in names.split("|")}
_NUMBER = r"(-?\d[\d.,]*)"
_CONVERT = (re.compile(rf"^{_NUMBER}\s*(.+?)\s+(?:in|to|into|as|em|para)\s+(.+)$"),
            re.compile(rf"^how (?:many|much) (.+?) (?:are |is )?(?:there )?(?:in|is|are) {_NUMBER}\s*(.+)$"),
            re.compile(rf"^quant[oa]s? (.+?) (?:tem|ha|sao|em|cabem em|da) (?:em )?{_NUMBER}\s*(.+)$"))
_ONE = re.compile(r"^(how (?:many|much) .+? (?:are |is )?(?:there )?in|quant[oa]s? .+? (?:tem|ha|em)) (?:a|an|one|um|uma) ")

_DAYS_EN = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_DAYS_PT = ("segunda-feira", "ter\u00e7a-feira", "quarta-feira", "quinta-feira", "sexta-feira", "s\u00e1bado", "domingo")
_MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
_MONTHS_PT = ("janeiro", "fevereiro", "mar\u00e7o", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
_TIME = re.compile(r"^(?:what time is it(?: now| right now)?|what is the time(?: now)?|whats the time|(?:do you )?(?:know|have) the time|que horas (?:sao|tem)(?: agora)?|me diz as horas)$")
_DATE = re.compile(r"^(?:what(?:'s| is)? (?:the date|todays date|the date today|today's date|day is (?:it|today)(?: today)?)|whats (?:the date|todays date)(?: today)?|"
                   r"what day of the week is (?:it|today)(?: today)?|que dia (?:e hoje|da semana e hoje|da semana estamos)|qual (?:e )?a data(?: de hoje)?|hoje e que dia)$")
_OTHER = re.compile(r"^(?:what day (?:is|was|will be|will it be) (tomorrow|yesterday)|que dia (?:e|foi|sera) (amanha|ontem))$")


def _fold(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.replace("\u2019", "'").replace("\u00b2", "^2").replace("\u00b3", "^3").lower())
    return re.sub(r"\s+", " ", "".join(c for c in plain if not unicodedata.combining(c))).strip()


def _read(number: str, pt: bool) -> Optional[Fraction]:
    """"1,234.5", "1.234,5" and "0,5" as they are meant: a comma before exactly three digits groups them, unless the
    message is Portuguese, where the two signs change places."""
    s = number.strip().rstrip(".,")
    if pt and "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif pt and re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", s):
        s = s.replace(".", "")
    elif re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", s):
        s = s.replace(",", "")
    elif s.count(",") == 1 and "." not in s:
        s = s.replace(",", ".")
    try:
        return Fraction(s)
    except (ValueError, ZeroDivisionError):
        return None


def shown(value: Fraction, pt: bool, places: int = 4) -> tuple[str, bool]:
    """The number as a person writes it, and whether it had to be rounded."""
    digits = places if abs(value) >= 1 or value == 0 else places + 2
    rounded = round(value, digits)
    if rounded == 0 != value:
        return f"{float(value):.3g}".replace(".", "," if pt else "."), True
    text = f"{float(rounded):,.{digits}f}" if abs(value) < 10 ** 11 else f"{int(rounded):,}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if pt:
        text = text.replace(",", "\0").replace(".", ",").replace("\0", ".")
    return text, rounded != value


def _evaluate(expression: str) -> Optional[Fraction]:
    """Numbers and + - * / ** ( ) only, exactly (0.1 + 0.2 is 0.3)."""
    def walk(node) -> Fraction:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return Fraction(str(node.value))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -walk(node.operand) if isinstance(node.op, ast.USub) else walk(node.operand)
        if isinstance(node, ast.BinOp):
            a, b = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            if isinstance(node.op, ast.Div):
                return a / b
            if isinstance(node.op, ast.Pow) and b.denominator == 1 and abs(b) <= 64 and abs(a) <= 10 ** 6:
                return a ** int(b)
        raise ValueError(type(node).__name__)

    try:
        return walk(ast.parse(expression, mode="eval"))
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, RecursionError, MemoryError):
        return None


def _sum(q: str, pt: bool) -> Optional[str]:
    q = _ASK.sub("", q).strip(" =")
    root = _ROOT.match(q)
    if root:
        n = _read(root[2] or root[4], pt)
        if n is None or n < 0:
            return None
        cube = (root[1] or root[3]) in ("cube", "cubica")
        value = Fraction(repr(float(n) ** (1 / 3 if cube else 0.5)))
        near = Fraction(round(value))
        value = near if near ** (3 if cube else 2) == n else value
        exact = value ** (3 if cube else 2) == n
    else:
        for pattern, sign in _WORDS:
            q = re.sub(pattern, sign, q)
        if not re.fullmatch(r"[\d\s.,+\-*/()]+", q) or not re.search(r"\d\s*\)*\s*(?:\*\*|[+\-*/])\s*\(*\s*-?\s*[\d.]", q):
            return None
        if re.fullmatch(r"\d{1,4}\s*([-/])\s*\d{1,2}(?:\s*\1\s*\d{1,4})?", q.strip()) and " " not in q.strip():
            return None                              # "2026-12-27", "24/7": a date or a saying, not a sum
        read = re.sub(r"\d[\d.,]*", lambda m: str(float(n)) if (n := _read(m[0], pt)) is not None and n.denominator != 1 and len(m[0]) < 15
                      else str(int(n)) if n is not None and n.denominator == 1 else "?", q)
        value, exact = _evaluate(read), True
        if value is None or abs(value) > 10 ** 40:
            return None
    text, cut = shown(value, pt)
    about = cut or not exact
    if pt:
        return f"D\u00e1 {'cerca de ' if about else ''}{text}."
    return f"That's {'about ' if about else ''}{text}."


def _unit_of(name: str) -> tuple[str, object]:
    name = re.sub(r"^(?:the |os |as )", "", name.strip(" .?"))
    if name in _HEAT:
        return "heat", _HEAT[name]
    return _UNITS.get(name, ("", None))


def _conversion(q: str, pt: bool) -> Optional[str]:
    q = _ONE.sub(lambda m: m[1] + " 1 ", _ASK.sub("", q) if not q.startswith(("how many", "how much", "quant")) else q)
    for i, pattern in enumerate(_CONVERT):
        m = pattern.match(q)
        if not m:
            continue
        number, source, target = (m[1], m[2], m[3]) if i == 0 else (m[2], m[3], m[1])
        n, (kind, a), (other, b) = _read(number, pt), _unit_of(source), _unit_of(target)
        if n is None or not kind or kind != other or a == b:
            continue
        if kind == "heat":
            celsius = {"C": n, "F": (n - 32) * Fraction(5, 9), "K": n - Fraction("273.15")}[a]
            value = {"C": celsius, "F": celsius * Fraction(9, 5) + 32, "K": celsius + Fraction("273.15")}[b]
            sign = {"C": " \u00b0C", "F": " \u00b0F", "K": " K"}
            left, right, places = shown(n, pt)[0] + sign[a], sign[b], 1
        else:
            value, places = n * a / b, 2 if abs(n * a / b) >= 1 else 4
            left, right = f"{shown(n, pt)[0]} {source.strip()}", " " + target.strip()
        text, cut = shown(value, pt, places)
        if pt:
            return f"{left} s\u00e3o {'cerca de ' if cut else ''}{text}{right}."
        return f"{left} is {'about ' if cut else ''}{text}{right}."
    return None


def _calendar(q: str, now: _dt.datetime, pt: bool) -> Optional[str]:
    q = q.strip(" ?!.")
    if _TIME.match(q):
        return f"S\u00e3o {now:%H:%M}." if pt else f"It's {now:%H:%M}."
    shift = 0
    if (m := _OTHER.match(q)):
        shift = 1 if (m[1] or m[2]) in ("tomorrow", "amanha") else -1
    elif not _DATE.match(q):
        return None
    day = now.date() + _dt.timedelta(days=shift)
    if pt:
        head = {0: "Hoje \u00e9", 1: "Amanh\u00e3 \u00e9", -1: "Ontem foi"}[shift]
        return f"{head} {_DAYS_PT[day.weekday()]}, {day.day} de {_MONTHS_PT[day.month - 1]} de {day.year}."
    head = {0: "It's", 1: "Tomorrow is", -1: "Yesterday was"}[shift]
    return f"{head} {_DAYS_EN[day.weekday()]}, {day.day} {_MONTHS_EN[day.month - 1]} {day.year}."


def answer(text: str, pt: bool = False, now: Optional[_dt.datetime] = None) -> Optional[str]:
    """The exact answer to a question that is nothing but a sum, a conversion, the time or the date; else None."""
    if not text or len(text) > MAX_CHARS or "\n" in text:
        return None
    q = _LEAD.sub("", _fold(text)).strip()
    q = re.sub(r"[\s,]*(?:please|por favor|arnold)?[\s?!.=]*$", "", q)
    if not q:
        return None
    pt = pt or bool(re.search(r"\b(?:quant[oa]s?|que horas|que dia|qual|vezes|dividido|raiz|para|milhas|quilos?|hoje)\b", q))
    if now is None:
        from . import clock

        now = clock.local_now()
    return _calendar(q, now, pt) or _conversion(q, pt) or _sum(q, pt)
