"""Turn a model's imperfect reply for one of the newer kinds into a valid visual (pure).

The companion of ``normalize.py``: the same idea (map what the model meant, clip, drop what is broken, never invent)
for ``dynamics``, ``math``, ``motion``, ``lesson``, ``logic``, ``sheet``, ``calendar``, ``space`` (in ``space.py``) and ``system`` (in ``system.py``). Three things are special here:

* **TeX inside JSON.** ``"\\frac"`` written with one backslash reads as a form feed and "rac". ``tex_escapes`` repairs
  the raw reply before it is parsed.
* **Names in formulas** must be the visual's own: ids are made valid once and every formula follows.
* **Answers are checked.** A lesson's number question whose hint or text holds a formula is not trusted blindly: what
  can be computed is computed (``kinds.semantic`` and the page then check the rest).
"""
from __future__ import annotations

import math
import re
from datetime import date
from typing import Any, Optional

from . import expr, kinds, labs, logic_expr, space, system
from .kind_catalog import COLOURS
from .normalize import MODEL_SOURCE, _first, clean, num

# TeX commands that start like a JSON escape (\b \f \n \r \t \u): "\frac" is meant, never a form feed.
_TEX_WORDS = re.compile(
    r"(?:beta|bar|begin|big\w*|Big\w*|binom|bmod|bot|boxed|bullet|boldsymbol|because|bf|frac|forall|flat|frown|nu|neq?|nabla|not|notin|neg|ni|nmid|nolimits|nexists|rho|right\w*|rangle|rceil|rfloor|rm|"
    r"theta|tau|times|text\w*|tan|tanh|tfrac|to|top|tilde|triangle\w*|therefore|tbinom|upsilon|uparrow|underbrace|underline|uplus|updownarrow)(?![a-z])")


def tex_escapes(raw: str) -> str:
    """The raw reply with every TeX backslash written the way JSON needs."""
    def fix(m: re.Match) -> str:
        body = m[1]
        if body == "\\" or body in ('"', "/"):
            return m[0]
        if body[0].isalpha():
            if body[0] in "bfnrtu" and not _TEX_WORDS.match(body):
                return m[0]                          # a real escape: \n, \t, \u00e9
            return "\\\\" + body
        return "\\\\" + body
    return re.sub(r"\\(\\|[A-Za-z]+(?:[0-9a-fA-F]{4})?|.)", fix, raw or "", flags=re.S)


def tex(value: Any, limit: int) -> str:
    """One line of TeX without its delimiters; "" when it is unusable."""
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return ""
    s = str(value).strip()
    s = re.sub(r"^\s*(?:\$\$?|\\\[|\\\()\s*|\s*(?:\$\$?|\\\]|\\\))\s*$", "", s)
    s = re.sub(r"\\(?:begin|end)\{(?:align|equation|gather|split|aligned)\*?\}|\\displaystyle\b|\\(?:label|tag)\{[^{}]*\}", " ", s)
    if "\\begin" not in s:
        s = re.sub(r"\\\\(?=[A-Za-z]{2})", r"\\", s)       # escaped once too often
        s = re.sub(r"\s*\\\\\s*$|&", " ", s)
    s = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", s).replace("$", " ").split())
    if len(s) > limit or s.count("{") != s.count("}"):
        return ""
    return s


def rich(value: Any, limit: int) -> str:
    """Text with $TeX$ in it: the words cleaned like any label, the formulas like TeX, money kept as money."""
    if value is None or isinstance(value, (dict, list)):
        return ""
    s = re.sub(r"\\\(\s*(.+?)\s*\\\)", r"$\1$", str(value))
    out: list[str] = []
    pos = 0
    for m in re.finditer(r"\$([^$\n]{1,240}?)\$", s):
        body = m[1]
        maths = body == body.strip() and (re.search(r"[\\^_=+<>]", body) or not re.search(r"\s", body))
        if m.start() < pos or not maths:
            continue
        out.append(_words(s[pos:m.start()]))
        out.append(f"${tex(body, 240)}$" if tex(body, 240) else "")
        pos = m.end()
    out.append(_words(s[pos:]))
    text = re.sub(r"\s+", " ", "".join(out)).strip()
    if len(text) <= limit:
        return text
    for cut in (i for i in range(limit - 1, limit // 3, -1) if text[i] == " "):
        if text[:cut].count("$") % 2 == 0:
            return text[:cut].rstrip(" ,;:-") + "…"
    return ""


def _words(text: str) -> str:
    """Plain words between formulas; the spaces at both ends are kept."""
    s = text.replace("$", "USD ")
    lead, trail = " " if s[:1].isspace() else "", " " if s[-1:].isspace() else ""
    body = clean(s, 2000)
    return f"{lead}{body}{trail}" if body else (" " if lead or trail else "")


# -- names and formulas ------------------------------------------------------------------------------------------
_GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "θ": "theta", "κ": "kappa", "λ": "lambda", "μ": "mu", "ν": "nu", "ρ": "rho", "σ": "sigma", "τ": "tau", "φ": "phi", "ω": "omega"}


def _name(value: Any, taken: set[str], fallback: str) -> str:
    s = "".join(_GREEK.get(c, c) for c in str(value or "").strip())
    s = re.sub(r"[^A-Za-z0-9_]+", "_", s).strip("_")[:16]
    if not s or not s[0].isalpha():
        s = (fallback + s)[:16]
    if s in kinds._RESERVED:
        s = (s + "_")[:15] + "v" if len(s) > 14 else s + "_v"
    base, n = s, 2
    while s in taken:
        s = f"{base[:13]}{n}"
        n += 1
    taken.add(s)
    return s


def formula(value: Any, renamed: Optional[dict[str, str]] = None) -> str:
    """A formula without its left side ("dN/dt = r*N" is r*N), its names as the visual calls them."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return repr(value)
    s = "".join(_GREEK.get(c, c) for c in str(value or "").strip().strip("$`"))
    s = re.sub(r"^\s*(?:d?\s*[A-Za-z_]\w*\s*(?:/\s*d?t)?'?′?\s*(?:\(\s*[a-z]\s*\))?)\s*=(?!=)\s*", "", s)
    s = re.sub(r"\b(?:Math|np|numpy|math)\.", "", s).replace("**", "^").strip().rstrip(";.")
    for old, new in sorted((renamed or {}).items(), key=lambda p: -len(p[0])):
        if old and old != new:
            s = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(old)}(?![A-Za-z0-9_])", new, s, flags=re.I if len(old) > 2 else 0)
    return s[:160]


_LEFT = re.compile(r"^\s*(?:d\s*\(?\s*([A-Za-z_]\w*?)\s*\)?\s*/\s*d\s*t|([A-Za-z_]\w*)\s*['′])\s*(?:\(\s*t\s*\))?\s*=")
_KNOWN = {*expr.F, *expr.ALIAS, *expr.CONST, "and", "or", "not"}


def _spelled(source: str, names: list[str]) -> str:
    """The names in a formula as the visual spells them: "rN" is r*N, "coffee" is Coffee. T is never read as t (time)."""
    exact, folded = set(names), {}
    for n in names:
        folded[n.lower()] = "" if n.lower() in folded else n

    def one(m: re.Match) -> str:
        w = m[0]
        if w in exact or w.lower() in _KNOWN:
            return w
        if len(w) > 1 and folded.get(w.lower()):
            return folded[w.lower()]
        rest, parts = w, []
        while rest:                                  # names written together, only when every piece is a name
            hit = next((rest[:n] for n in range(len(rest), 0, -1) if rest[:n] in exact), None)
            if hit is None:
                return w
            parts.append(hit)
            rest = rest[len(hit):]
        return "(" + "*".join(parts) + ")"
    return re.sub(r"[A-Za-z_][A-Za-z0-9_]*", one, source)


def _tidy(v: float) -> float:
    return float(f"{v:.6g}")


def _ok(source: str, names: list[str]) -> bool:
    try:
        expr.compile(source, names)
        return True
    except expr.ExprError:
        return False


def _rows(obj: dict, *keys: str) -> list[dict]:
    raw = _first(obj, *keys)
    if isinstance(raw, dict):                        # {"N": {...}, "P": {...}}
        raw = [dict(v, id=v.get("id", k)) if isinstance(v, dict) else {"id": k, "value": v} for k, v in raw.items()]
    return [r for r in raw if isinstance(r, dict)] if isinstance(raw, list) else []


_RATE = ("rate", "equation", "derivative", "formula", "change", "dt", "ode")


def dynamics(obj: dict, pt: bool) -> dict:
    taken: set[str] = {"t"}
    renamed: dict[str, str] = {}
    variables, parameters = [], []

    def named(r: dict, fallback: str, left: str = "") -> str:
        old = str(_first(r, "id", "symbol") or left or _first(r, "name", "label") or "")
        new = _name(old, taken, fallback)
        for alias in (old, left, r.get("name"), r.get("symbol"), r.get("label")):
            if isinstance(alias, str) and alias.strip() and alias.strip() not in ("t", "d"):
                renamed.setdefault(alias.strip(), new)
        return new

    for r in _rows(obj, "variables", "states", "quantities", "species")[:6]:
        m = _LEFT.match(str(_first(r, *_RATE) or ""))
        variables.append((named(r, "x", (m[1] or m[2]) if m else ""), r))
    for r in _rows(obj, "parameters", "params", "constants")[:8]:
        new = named(r, "k")
        value = num(_first(r, "value", "default", "start"))
        if value is None:
            continue
        lo, hi = num(_first(r, "min", "minimum", "from")), num(_first(r, "max", "maximum", "to"))
        if lo is None or hi is None or not lo < hi:
            lo, hi = (_tidy(value / 4), _tidy(value * 3)) if value > 0 else (_tidy(value * 3), _tidy(value / 4)) if value < 0 else (0.0, 1.0)
        row = {"id": new, "label": clean(_first(r, "label", "name", "id"), 40) or new, "value": value, "min": min(lo, value), "max": max(hi, value)}
        unit = clean(_first(r, "unit", "units"), 16)
        parameters.append({**row, "unit": unit} if unit else row)
    names = [n for n, _ in variables] + [p["id"] for p in parameters] + ["t"]
    out_vars = []
    for new, r in variables:
        start = num(_first(r, "start", "initial", "initial_value", "value", "x0"))
        rate = _spelled(formula(_first(r, *_RATE), renamed), names)
        row = {"id": new, "label": clean(_first(r, "label", "name", "id"), 40) or new, "start": 0.0 if start is None else start, "rate": rate or "0"}
        unit = clean(_first(r, "unit", "units"), 16)
        out_vars.append({**row, "unit": unit} if unit else row)
    used = " ".join(v["rate"] for v in out_vars)
    parameters = [p for p in parameters if re.search(rf"(?<![A-Za-z0-9_]){re.escape(p['id'])}(?![A-Za-z0-9_])", used)]   # a slider that does nothing is noise
    out = {"variables": out_vars, "duration": abs(num(_first(obj, "duration", "time", "end", "t_max")) or 0) or 50.0}
    if parameters:
        out["parameters"] = parameters
    derived = []
    for r in _rows(obj, "derived", "outputs")[:4]:
        source = _spelled(formula(_first(r, "formula", "expression", "value"), renamed), names)
        if _ok(source, names):
            derived.append({"id": _name(_first(r, "id", "name", "label"), taken, "d"), "label": clean(_first(r, "label", "name", "id"), 40) or "–", "formula": source})
    if derived:
        out["derived"] = derived
    unit = clean(_first(obj, "time_unit", "unit"), 16)
    if unit:
        out["time_unit"] = unit
    view = _first(obj, "view")
    if view in ("time", "phase", "both") and (view == "time" or len(out_vars) > 1):
        out["view"] = view
    notes = [n for n in (clean(x, 210) for x in (_first(obj, "notes", "look") or []) if isinstance(x, str)) if n][:5]
    if notes:
        out["notes"] = notes
    return out


def maths(obj: dict, pt: bool) -> dict:
    steps = []
    raw = _first(obj, "steps", "lines", "derivation", "proof") or []
    for r in raw[:20] if isinstance(raw, list) else []:
        line = tex(_first(r, "tex", "latex", "math", "equation", "expression") if isinstance(r, dict) else r, 420)
        if not line:
            continue
        note = rich(_first(r, "note", "explanation", "why", "reason", "text"), 220) if isinstance(r, dict) else ""
        steps.append({"tex": line, "note": note} if note else {"tex": line})
    out: dict = {"steps": steps[:16]}
    plot = _first(obj, "plot", "graph", "function")
    source = formula(plot.get("formula") if isinstance(plot, dict) else plot)
    lo, hi = (num(_first(plot if isinstance(plot, dict) and "from" in plot else obj, k)) for k in ("from", "to"))
    if source and _ok(source, ["x"]):
        lo, hi = (lo, hi) if lo is not None and hi is not None and lo < hi else (-5.0, 5.0)
        out["plot"] = {"formula": source, "from": lo, "to": hi}
    return out


_COLOUR_WORDS = {"gray": "grey", "yellow": "amber", "gold": "amber", "red": "rose", "pink": "rose", "purple": "violet", "cyan": "teal", "turquoise": "teal"}
_LIMITS = {"x": (-9, 9), "y": (-6, 6), "x2": (-9, 9), "y2": (-6, 6), "w": (0.05, 18), "h": (0.05, 12), "r": (0.05, 8), "size": (0.2, 3), "at": (-1e6, 1e6), "from": (-1e6, 1e6), "to": (-1e6, 1e6),
           "low": (-1e6, 1e6), "high": (-1e6, 1e6)}


def _colour(value: Any) -> Optional[str]:
    s = str(value or "").lower().strip()
    s = _COLOUR_WORDS.get(s, s)
    return s if s in COLOURS else None


_DO = {"create": "draw", "write": "draw", "show": "fade_in", "appear": "fade_in", "fadein": "fade_in", "hide": "fade_out", "remove": "fade_out", "fadeout": "fade_out", "transform": "morph", "replace": "morph", "rotate": "turn",
       "spin": "turn", "scale": "grow", "highlight": "flash", "indicate": "flash", "shift": "move", "pause": "wait", "color": "paint", "recolor": "paint", "slide": "travel"}


def _act(a: Any) -> dict:
    """One action, whether it was written as an object or as words ("fade_in title", "morph a into b")."""
    if isinstance(a, str):
        words = a.replace("(", " ").replace(")", " ").replace(",", " ").split()
        words = [w for w in words if w.lower() not in ("the", "to", "into", "with")]
        a = {"do": words[0], "id": words[1] if len(words) > 1 else "", "to": words[2] if len(words) > 2 else None} if words else {}
    if not isinstance(a, dict):
        return {}
    out = {**a, "id": _first(a, "id", "object", "target", "element"), "seconds": _first(a, "seconds", "duration", "run_time", "time")}
    do = str(_first(a, "do", "action", "type", "animation") or "").lower().replace("-", "_").replace(" ", "_")
    return {**out, "do": _DO.get(do, _DO.get(do.replace("_", ""), do))}


def _shape(r: dict) -> dict:
    """The names other tools use for the same measures: position, radius, width, a square's size."""
    r = dict(r)
    for names, value in ((("x", "y"), _first(r, "position", "pos", "center", "centre", "at_point")), (("x", "y"), _first(r, "start")), (("x2", "y2"), _first(r, "end"))):
        if isinstance(value, list) and len(value) >= 2:
            for k, v in zip(names, value):
                r.setdefault(k, v)
    for ours, theirs in (("r", "radius"), ("w", "width"), ("h", "height"), ("color", "colour"), ("size", "font_size")):
        if theirs in r:
            r.setdefault(ours, r[theirs] if theirs != "font_size" else None)
    if str(r.get("type", "")).lower() == "square":
        side = num(_first(r, "size", "side", "w", "side_length")) or 2.0
        r.update(w=side, h=side)
        r.pop("size", None)
    return r


def motion(obj: dict, pt: bool) -> dict:
    taken: set[str] = set()
    ids: dict[str, str] = {}
    objects = []
    raw = _first(obj, "objects", "elements", "shapes") or []
    for r in raw[:40] if isinstance(raw, list) else []:
        kind = {"label": "text", "formula": "tex", "equation": "tex", "point": "dot", "square": "rect", "rectangle": "rect", "vector": "arrow", "graph": "curve", "plane": "axes"}.get(
            str(r.get("type", "")).lower(), str(r.get("type", "")).lower()) if isinstance(r, dict) else ""
        if kind not in kinds.MOTION_NEEDS:
            continue
        r = _shape(r)
        old = str(r.get("id") or kind)
        new = _name(old, taken, kind[:3])
        ids.setdefault(old, new)
        o: dict = {"id": new, "type": kind}
        for key, (lo, hi) in _LIMITS.items():
            v = num(r.get(key))
            if v is not None:
                o[key] = min(hi, max(lo, v))
        if kind == "tex":
            o["tex"] = tex(_first(r, "tex", "latex", "text"), 240) or "?"
        elif kind == "text":
            o["text"] = clean(_first(r, "text", "label"), 120) or "–"
        if isinstance(r.get("points"), list):
            flat = [num(p) for q in r["points"] for p in (q if isinstance(q, list) else [q])]
            o["points"] = [max(-9.0, min(9.0, p)) for p in flat if p is not None][:48]
            o["points"] = o["points"][:len(o["points"]) // 2 * 2]
        if r.get("on"):
            o["on"] = str(r["on"])
        if r.get("formula") and kind == "curve":
            o["formula"] = formula(r["formula"])
        if _colour(r.get("color")):
            o["color"] = _colour(r.get("color"))
        for key in ("fill", "dashed"):
            if isinstance(r.get(key), bool):
                o[key] = r[key]
        objects.append(o)
    known = {o["id"]: o for o in objects}
    for o in objects:                                # what an object stands on, and what the type needs by default
        if "on" in o:
            o["on"] = ids.get(o["on"], o["on"])
        elif o["type"] == "curve":
            o["on"] = next((a["id"] for a in objects if a["type"] == "axes"), "")
        elif o["type"] == "area":
            o["on"] = next((a["id"] for a in objects if a["type"] == "curve"), "")
        defaults = {"circle": {"r": 1.0}, "rect": {"w": 2.0, "h": 1.2}, "axes": {"w": 8.0, "h": 5.0, "from": -5.0, "to": 5.0, "low": -3.0, "high": 3.0}}.get(o["type"], {})
        for key, value in defaults.items():
            o.setdefault(key, value)
        if o["type"] in ("line", "arrow"):
            o.setdefault("x2", o.get("x", 0.0) + 2)
            o.setdefault("y2", o.get("y", 0.0))
    good = {}
    for o in objects:                                # a curve without axes, an unreadable formula: left out
        host = known.get(o.get("on", ""))
        if o["type"] == "curve" and (not host or host["type"] != "axes" or not _ok(o.get("formula", ""), ["x"])):
            continue
        if o["type"] == "area" and (not host or host["type"] != "curve"):
            continue
        if o["type"] == "dot" and "on" in o and (not host or host["type"] not in ("curve", "axes")):
            o.pop("on")
        if o["type"] == "polygon" and len(o.get("points", [])) < 6:
            continue
        good[o["id"]] = o
    good = {k: o for k, o in good.items() if o["type"] != "area" or o["on"] in good}
    steps = []
    raw_steps = _first(obj, "steps", "scenes", "timeline") or []
    for s in raw_steps[:24] if isinstance(raw_steps, list) else []:
        if not isinstance(s, dict):
            continue
        actions = []
        acts = _first(s, "actions", "animations", "do") or []
        for a in acts[:14] if isinstance(acts, list) else []:
            a = _act(a)
            do = a.get("do", "")
            if do not in kinds.MOTION_ACTS:
                continue
            act: dict = {"do": do}
            if do != "wait":
                act["id"] = ids.get(str(a.get("id")), str(a.get("id")))
                if act["id"] not in good:
                    continue
            if do == "morph":
                act["to"] = ids.get(str(a.get("to")), str(a.get("to")))
                if act["to"] not in good:
                    continue
            if do == "travel" and "on" not in good[act["id"]]:
                continue
            for key, (lo, hi) in {"x": (-9, 9), "y": (-6, 6), "by": (-3600, 3600), "at": (-1e6, 1e6), "seconds": (0.1, 12)}.items():
                v = num(a.get(key))
                if v is not None:
                    act[key] = min(hi, max(lo, v))
            if _colour(a.get("color")):
                act["color"] = _colour(a.get("color"))
            if a.get("after") is True:
                act["after"] = True
            if all(k in act for k in kinds.MOTION_ACTS[do]):
                actions.append(act)
        note = rich(_first(s, "note", "text", "caption", "narration"), 200)
        if actions and note:
            steps.append({"note": note, "actions": actions})
    # what is never drawn would never be seen: it appears with the first step that mentions it, else with the first
    shown = {a.get("id") for s in steps for a in s["actions"] if a["do"] in ("draw", "fade_in")} | {a.get("to") for s in steps for a in s["actions"] if a["do"] == "morph"}
    if steps:
        for o in good.values():
            if o["id"] not in shown:
                home = next((s for s in steps if any(a.get("id") == o["id"] for a in s["actions"])), steps[0])
                home["actions"] = ([{"do": "fade_in", "id": o["id"]}] + home["actions"])[:14]
    return {"objects": list(good.values())[:40], "steps": steps}


def _index(answer: Any, options: list[str]) -> Optional[int]:
    """Which option is right: an index, a letter, or the option's own text."""
    if isinstance(answer, str):
        folded = [labs.fold(o).strip(" .") for o in options]
        text = labs.fold(answer).strip(" .")
        if text in folded:
            return folded.index(text)
        if len(text) == 1 and "a" <= text <= "e":
            return ord(text) - 97
    v = num(answer)
    return int(v) if v is not None and v == int(v) else None


_SUM = re.compile(r"^(what(?:'s| is| does)|how much is|compute|calculate|evaluate|work out|quanto (?:e|é|vale|da|dá)|calcule|qual (?:e|é) o valor de)?\s*:?\s*\$?([\d\s.+\-−*/^×÷·()]+?)\$?\s*(?:=\s*)?(?:equal)?\s*[?.:=]*\s*$", re.I)


def computed(text: str) -> Optional[float]:
    """The value of a question that is plain arithmetic ("What is 3/4 + 1/8?", "2 + 3 = ?"); None for any other."""
    m = _SUM.match(text.strip())
    if not m or not re.search(r"\d\s*[-+−*/^×÷·]\s*\(?\s*\d", m[2]) or not (m[1] or text.rstrip().endswith(("?", "="))):
        return None
    try:
        v = expr.compile(m[2], [])()
    except expr.ExprError:
        return None
    return v if v == v and abs(v) < 1e12 else None


def lesson(obj: dict, pt: bool, question: str = "") -> dict:
    steps = []
    raw = _first(obj, "steps", "questions", "slides", "cards") or []
    for r in raw[:14] if isinstance(raw, list) else []:
        if not isinstance(r, dict):
            continue
        kind = str(r.get("type", "")).lower().replace("-", "_").replace(" ", "_")
        kind = {"multiple_choice": "choice", "quiz": "choice", "question": "choice", "true_false": "choice", "numeric": "number", "input": "number", "calculation": "number", "sort": "order", "ordering": "order",
                "sequence": "order"}.get(kind, kind)
        given = _first(r, "options", "choices", "answers")
        if kind not in ("explain", "choice", "number", "order"):          # the type was left out: the fields say it
            kind = "choice" if isinstance(given, (list, dict)) else "number" if num(_first(r, "answer", "correct")) is not None else "explain"
        text = rich(_first(r, "text", "question", "prompt", "body", "content", "statement", "explanation"), 600)
        if not text:
            continue
        s: dict = {"type": kind if kind in ("explain", "choice", "number", "order") else "explain", "text": text}
        line = tex(r.get("tex"), 420) if r.get("tex") else ""
        if line:
            s["tex"] = line
        for key in ("hint", "why"):
            value = rich(_first(r, key, *(("explanation", "reason") if key == "why" else ())), 300)
            if value:
                s[key] = value
        if s["type"] == "choice":
            if isinstance(given, dict):              # {"A": "Voltage", "B": "Current"}
                given = [f"{k}) {v}" for k, v in given.items()]
            given = given if isinstance(given, list) else ["True", "False"] if not pt else ["Verdadeiro", "Falso"]
            options = [o for o in (rich(_first(x, "text", "label", "option") if isinstance(x, dict) else x, 120) for x in given) if o]
            marked = next((k for k, x in enumerate(given) if isinstance(x, dict) and (x.get("correct") is True or x.get("is_correct") is True)), None)
            answer = _first(r, "answer", "correct", "correct_index", "solution", "correct_answer")
            if isinstance(answer, bool):
                answer = 0 if answer else 1
            right = marked if marked is not None and answer is None else _index(answer, options)
            if all(re.match(rf"^\(?{chr(97 + k)}[).:]\s*\S", o, re.I) for k, o in enumerate(options)):
                options = [re.sub(r"^\(?\w[).:]\s*", "", o) for o in options]          # the page letters them itself
            if len(set(options)) != len(options) or len(options) > 5:
                continue
            exact = computed(text)
            if exact is not None:                    # a sum has one answer, whatever the model marked
                values = [num(o) for o in options]
                right = next((k for k, v in enumerate(values) if v is not None and abs(v - exact) < 1e-9 * max(1.0, abs(exact)) and re.fullmatch(r"[-−]?[\d.,]+", options[k])), right)
            if len(options) < 2 or right is None or not 0 <= right < len(options):
                continue
            s.update(options=options, answer=right)
        elif s["type"] == "number":
            said = _first(r, "answer", "correct", "solution", "value", "correct_answer")
            answer = num(said)
            if answer is None:
                continue
            exact = computed(text)
            if exact is not None and abs(exact - answer) > 0.02 * max(1e-9, abs(exact)):
                answer = float(f"{exact:.10g}")      # the arithmetic is Arnold's, never the model's
            s["answer"] = answer
            tolerance = num(r.get("tolerance"))
            s["tolerance"] = abs(tolerance) if tolerance else (0.0 if answer == int(answer) else round(abs(answer) * 0.02, 6))
            behind = re.fullmatch(r"\s*[-−]?[\d.,]+\s*([^\d\s]\S{0,11})\s*", said) if isinstance(said, str) else None
            unit = clean(_first(r, "unit", "units") or (behind[1] if behind else ""), 16)
            if unit:
                s["unit"] = unit
        elif s["type"] == "order":
            items = [i for i in (rich(x, 120) for x in (_first(r, "items", "order", "sequence") or [])) if i]
            items = list(dict.fromkeys(items))[:7]
            if len(items) < 3:
                continue
            s["items"] = items
        steps.append(s)
    extra = explore_step(question, pt)
    if extra and steps:
        steps = steps[:13]
        steps.insert(max(1, len(steps) - 1), extra)      # play with it before the last question
    return {"steps": steps}


# A goal to reach in a lab, for a lesson about its subject (figure or control, bounds, task, why it matters).
_GOALS: dict[str, tuple] = {
    "epicycles": ({"figure": "harmonics", "min": 20}, "Add circles until the wave has corners. How many does it take before you would call it square?~Adicione círculos até a onda ganhar quinas. Quantos são precisos para chamá-la de quadrada?",
                  "Each circle adds a smaller, faster wave; together they make any shape.~Cada círculo soma uma onda menor e mais rápida; juntas elas fazem qualquer forma."),
    "taylor": ({"figure": "degree", "min": 9}, "Raise the degree until the polynomial hugs the curve across the whole view.~Aumente o grau até o polinômio colar na curva em toda a vista.",
               "Every extra term matches one more derivative at the centre.~Cada termo a mais acerta mais uma derivada no centro."),
    "integral": ({"figure": "n", "min": 60}, "Cut the area into more strips until the error almost vanishes.~Corte a área em mais fatias até o erro quase sumir.", "The integral is what the strips approach as they get thinner.~A integral é o valor a que as fatias tendem."),
    "derivative": ({"figure": "h", "max": 0.1}, "Bring the two points together until the line touches the curve at one place.~Aproxime os dois pontos até a reta tocar a curva num só lugar.",
                   "The slope of that line is the derivative.~A inclinação dessa reta é a derivada."),
    "unit_circle": ({"figure": "angle", "min": 88, "max": 92}, "Turn the angle until the sine is as large as it can be.~Gire o ângulo até o seno ser o maior possível.", "At 90° the point is at the top: sine 1, cosine 0.~Em 90° o ponto está no alto: seno 1, cosseno 0."),
    "double_pendulum": ({"figure": "damping", "min": 0.2}, "Chaos needs no friction. Add some and watch it calm down.~O caos dispensa atrito. Adicione um pouco e veja tudo se acalmar.", "Friction takes the energy away, and with it the surprise.~O atrito tira a energia e, com ela, a surpresa."),
    "pendulum_wave": ({"figure": "cycle", "max": 30}, "Make all pendulums line up again within 30 seconds.~Faça todos os pêndulos se alinharem de novo em até 30 segundos.", "A shorter pendulum swings faster, always by the same law.~Um pêndulo mais curto balança mais rápido, sempre pela mesma lei."),
    "gas": ({"figure": "temperature", "min": 600}, "Heat the gas above 600 kelvin and watch the pressure.~Aqueça o gás acima de 600 kelvin e observe a pressão.", "Hotter molecules hit the walls harder and more often.~Moléculas mais quentes batem mais forte e mais vezes."),
    "ripple": ({"figure": "spacing", "min": 4}, "Pull the two sources apart. What happens to the number of quiet lines?~Afaste as duas fontes. O que acontece com o número de linhas calmas?", "More distance, more places where crests meet troughs.~Mais distância, mais lugares onde cristas encontram vales."),
    "optics": ({"figure": "index", "min": 1.9}, "Raise the glass index and see how much harder the light bends.~Aumente o índice do vidro e veja a luz dobrar mais.", "The slower light is inside the glass, the more it bends.~Quanto mais lenta a luz no vidro, mais ela dobra."),
    "epidemic": ({"figure": "vaccinated", "min": 70}, "Vaccinate enough people to stop the outbreak.~Vacine gente suficiente para parar o surto.", "When most contacts are immune, each case infects fewer than one other.~Quando a maioria é imune, cada caso infecta menos de um outro."),
    "neural_net": ({"figure": "neurons", "min": 6}, "Give the network more neurons until it can bend its boundary around the data.~Dê mais neurônios à rede até ela curvar a fronteira em volta dos dados.",
                   "Each neuron adds one more fold to the boundary.~Cada neurônio acrescenta uma dobra à fronteira."),
    "regression": ({"figure": "degree", "min": 6}, "Raise the degree to 6 or more. The line now touches more points: is it better?~Aumente o grau para 6 ou mais. A curva toca mais pontos: ela é melhor?",
                   "It learned the noise. A simpler curve predicts new points better.~Ela aprendeu o ruído. Uma curva mais simples prevê melhor pontos novos."),
    "galton": ({"figure": "rows", "min": 16}, "Add rows of pegs, 16 or more, and watch the pile take its shape.~Adicione fileiras de pinos, 16 ou mais, e veja a pilha tomar forma.", "Many small random choices add up to a bell curve.~Muitas escolhas aleatórias pequenas somam uma curva de sino."),
    "gradient_descent": ({"figure": "rate", "max": 0.03}, "Make the steps so small that the ball rolls down smoothly.~Faça passos tão pequenos que a bola desça suavemente.", "Small steps are safe but slow; big ones overshoot.~Passos pequenos são seguros e lentos; os grandes passam do ponto."),
    "boids": ({"figure": "alignment", "max": 0.2}, "Stop the birds from matching their neighbours' direction. Does the flock survive?~Impeça as aves de seguir a direção das vizinhas. O bando resiste?", "Three simple rules make a flock; take one away and it falls apart.~Três regras simples fazem um bando; sem uma delas, ele se desfaz."),
}


def explore_step(question: str, pt: bool) -> Optional[dict]:
    """A step to play with the subject, when one of Arnold's labs is about it."""
    lab_id = next((i for i in labs.named(question or "") if i in _GOALS), None)
    if lab_id is None:
        return None
    goal, task, why = _GOALS[lab_id]
    lang = "pt" if pt else "en"
    return {"type": "explore", "text": labs.tr(task, lang), "lab": lab_id, "goal": dict(goal), "why": labs.tr(why, lang)}


def logic(obj: dict, pt: bool) -> dict:
    outputs = []
    raw = _first(obj, "outputs", "formulas", "results", "gates") or []
    if isinstance(raw, dict):
        raw = [{"label": k, "formula": v} for k, v in raw.items()]
    for r in raw[:4] if isinstance(raw, list) else []:
        source = str(_first(r, "formula", "expression", "value") if isinstance(r, dict) else r).strip()
        source = re.sub(r"^\s*\w+\s*=(?!=)\s*", "", source)[:200]
        outputs.append({"label": clean(_first(r, "label", "name", "id"), 32) if isinstance(r, dict) else "Y", "formula": source})
    named = []
    for r in (_first(obj, "inputs", "variables") or [])[:5]:
        said = str(_first(r, "id", "symbol", "name", "label") if isinstance(r, dict) else r or "").strip()
        taken = {n["id"].lower() for n in named}
        i = re.sub(r"[^A-Za-z0-9_]", "", said)[:16]
        if re.search(r"\s", said):                   # "Door open" is D, with its name beside it
            i = next((c for c in [w[0].upper() for w in said.split() if w[:1].isalpha() and w[0].isascii()] + list("ABCDXYZ") if c.lower() not in taken), "")
            for o in outputs:
                o["formula"] = re.sub(rf"(?<!\w){re.escape(said)}(?!\w)", i, o["formula"], flags=re.I)
        if i and i[0].isalpha() and i.lower() not in taken:
            label = clean(_first(r, "label", "name"), 32) if isinstance(r, dict) else clean(said, 32) if i != said else ""
            named.append({"id": i, **({"label": label} if label and label != i else {})})
    if not named:
        named = [{"id": n} for n in dict.fromkeys(n for o in outputs for n in logic_expr.names_in(o["formula"]))][:5]
    for o in outputs:                                # one spelling for the page, whatever signs the model used
        try:
            o["formula"] = logic_expr.text(logic_expr.parse(o["formula"], [n["id"] for n in named]))
        except logic_expr.LogicError:
            pass                                     # refused by the validator, with the reason for the repair
    return {"inputs": named, "outputs": outputs}


def sheet(obj: dict, pt: bool, source: Optional[str], illustrative: bool) -> dict:
    columns: list[dict] = []
    rows_in = _first(obj, "rows", "data", "values", "table") or []
    cols_in = _first(obj, "columns", "headers", "header") or []
    if not cols_in and isinstance(rows_in, list) and rows_in and isinstance(rows_in[0], dict):
        cols_in = list(rows_in[0])
    for c in cols_in[:14] if isinstance(cols_in, list) else []:
        name = clean(_first(c, "name", "label", "title", "id") if isinstance(c, dict) else c, 40)
        col: dict = {"name": name or f"#{len(columns) + 1}"}
        m = re.match(r"^(.{1,36}?)\s*\(([^()]{1,12})\)$", col["name"])
        unit = clean(c.get("unit"), 16) if isinstance(c, dict) else ""
        if m and not unit:
            col["name"], unit = m[1], m[2]
        if unit:
            col["unit"] = unit
        while col["name"] in {x["name"] for x in columns}:
            col["name"] = f"{col['name'][:36]} 2"
        if isinstance(c, dict) and c.get("formula"):
            col["formula"] = str(c["formula"]).strip().lstrip("=")[:160]
        columns.append(col)
    names = kinds.letters(len(columns)) + ["row"]
    by_name = {x["name"]: kinds.letters(len(columns))[k] for k, x in enumerate(columns)}
    for i, c in enumerate(columns):
        if "formula" in c:
            c["formula"] = formula(re.sub(r"\b([A-Z])\d+\b", r"\1", c["formula"]), by_name)
            if not _ok(c["formula"], names) or expr.uses(expr.compile(c["formula"], names).tree, chr(65 + i)):
                c.pop("formula")
    rows = []
    for r in rows_in[:300] if isinstance(rows_in, list) else []:
        cells = [r.get(c["name"], r.get(str(cols_in[k]) if not isinstance(cols_in[k], dict) else "")) for k, c in enumerate(columns)] if isinstance(r, dict) else list(r) if isinstance(r, list) else []
        rows.append((cells + [None] * len(columns))[:len(columns)])
    for k, c in enumerate(columns):                  # "=B2*C2" down a column is one formula for the column
        written = {re.sub(r"(?<=[A-Z])\d+\b", "", v.lstrip("= ")) for v in (r[k] for r in rows) if isinstance(v, str) and v.lstrip().startswith("=")}
        shared = formula(written.pop(), by_name) if len(written) == 1 and "formula" not in c else ""
        if shared and _ok(shared, names) and not expr.uses(expr.compile(shared, names).tree, chr(65 + k)):
            c["formula"] = shared
    rows = worked_out(rows, columns)
    rows = [r for r in rows if any(v is not None for v in r)]
    out: dict = {"columns": columns, "rows": rows}
    chart = _first(obj, "chart")
    if chart in ("none", "bar", "line", "scatter"):
        out["chart"] = chart
    if any(isinstance(v, (int, float)) for r in rows for v in r):
        out["source"] = clean(source or MODEL_SOURCE[pt], 96)
    if illustrative:
        out["illustrative"] = True
    return out


_TOTALS = {"sum": sum, "soma": sum, "average": lambda v: sum(v) / len(v), "avg": lambda v: sum(v) / len(v), "mean": lambda v: sum(v) / len(v),
           "media": lambda v: sum(v) / len(v), "média": lambda v: sum(v) / len(v), "min": min, "minimo": min, "mínimo": min, "max": max, "maximo": max,
           "máximo": max, "count": len}
_CALL = re.compile(r"([^\W\d_]+)\(([^()]*)\)")
_AT = re.compile(r"\$?\b([A-N])\$?(\d{1,3})\b")


def worked_out(rows: list[list], columns: list[dict]) -> list[list]:
    """The cells of a sheet. What was written as a spreadsheet formula in single cells ("=SUM(B2:B5)", "=B2*1.2") is
    worked out here, by the formula reader; a column with one formula of its own is left to the page."""
    def written(v: Any) -> bool:
        return isinstance(v, str) and v.lstrip().startswith("=")

    out = [[None if "formula" in columns[k] or written(v) else cell(v) for k, v in enumerate(r)] for r in rows]
    formulas = {(i, k): v.strip().lstrip("= ").replace("$", "") for i, r in enumerate(rows) for k, v in enumerate(r)
                if written(v) and "formula" not in columns[k]}
    if not formulas:
        return out
    # rows are numbered from 2 (the header is row 1), or from 1 when a formula mentions row 1 or every one its own row so
    apart = [int(m[2]) - i for (i, _), f in formulas.items() for m in _AT.finditer(re.sub(r"\w+:\w+", "", f))]
    named = [int(m[2]) for f in formulas.values() for m in _AT.finditer(f)]
    first = 1 if 1 in named or (apart and set(apart) == {1}) else 2
    open_: set = set()

    def value(i: int, k: int) -> Optional[float]:
        if not (0 <= i < len(rows) and 0 <= k < len(columns)) or (i, k) in open_:
            return None
        if out[i][k] is None and ((i, k) in formulas or "formula" in columns[k]):
            open_.add((i, k))
            try:
                got = solve(formulas[(i, k)]) if (i, k) in formulas else expr.compile(columns[k]["formula"], kinds.letters(len(columns)) + ["row"])(
                    *[float(value(i, j) or 0.0) if j != k else 0.0 for j in range(len(columns))], float(i + 1))
            except (expr.ExprError, ValueError, ZeroDivisionError):
                got = None
            open_.discard((i, k))
            if (i, k) not in formulas:
                return got
            out[i][k] = _whole(round(got, 6)) if got is not None and abs(got) < 1e15 else None
        v = out[i][k]
        return float(v) if isinstance(v, (int, float)) else None

    def total(m: re.Match) -> str:
        do, found = _TOTALS.get(m[1].lower()), []
        if m[1].lower() in ("round", "arred") and re.search(r"[,;]\s*\d+\s*$", m[2]):
            inner, places = re.split(r"[,;](?=\s*\d+\s*$)", m[2])
            return f"({round(solve(inner) or 0.0, int(places))!r})"
        if do is None:
            return f"{m[1]}\x02{m[2]}\x03"             # sqrt(…), round(…): the formula reader knows them
        for part in re.split(r"[,;]", m[2]):
            span = re.fullmatch(r"\s*([A-N])(\d{1,3})\s*:\s*([A-N])(\d{1,3})\s*", part)
            if span:
                found += [value(i - first, k) for i in range(int(span[2]), int(span[4]) + 1) for k in range(ord(span[1]) - 65, ord(span[3]) - 64)]
            elif part.strip():
                found.append(solve(part))
        found = [v for v in found if v is not None]
        if not found:
            raise ValueError("nothing to add up")
        return f"({do(found)!r})"

    def solve(f: str) -> Optional[float]:
        before = None
        while f != before:
            before, f = f, _CALL.sub(total, f)
        f = re.sub(r"(\d)\s*%", r"\1/100", f.replace("\x02", "(").replace("\x03", ")"))

        def at(m: re.Match) -> str:
            v = value(int(m[2]) - first, ord(m[1]) - 65)
            if v is None:
                raise ValueError(f"nothing in {m[0]}")
            return f"({v!r})"

        got = expr.compile(_AT.sub(at, f), ["x"])(0.0)
        return got if math.isfinite(got) else None

    for i, k in formulas:
        value(i, k)
    return out


def cell(v: Any) -> Any:
    """One cell: a number when it reads as one ("1,234.5", "$3", "12%"), else a short text, else nothing."""
    if v is None or isinstance(v, (dict, list)):
        return None
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, (int, float)):
        return _whole(num(v))
    text = clean(v, 80)
    if re.fullmatch(r"[-+−(]?\s*(?:R\$|US\$|[$€£¥])?\s*[-−]?\d[\d.,'\s]*\s*(?:%|€|R\$)?\s*\)?", text):
        n = num(text)
        if n is not None:
            return _whole(n)
    return text if text and text not in ("-", "–", "—", "n/a", "N/A") else None


def _whole(v: Optional[float]) -> Any:
    return int(v) if v is not None and v == int(v) else v


_TIME = re.compile(r"^\s*(\d{1,2})(?:[:h.](\d{2}))?\s*(am|pm|h)?\s*$", re.I)


def clock(value: Any) -> str:
    """"9:30", "14h", "2 pm" as HH:MM ("" when it is not a time of day)."""
    m = _TIME.match(str(value or ""))
    if not m or not (m[2] or m[3]):
        return ""
    hour = int(m[1]) % 12 + 12 if (m[3] or "").lower() == "pm" else 0 if (m[3] or "").lower() == "am" and int(m[1]) == 12 else int(m[1])
    minute = int(m[2] or 0)
    return f"{hour:02d}:{minute:02d}" if hour < 24 and minute < 60 else ""


def hours(value: Any) -> tuple[str, str]:
    """"9:00-11:30", "2 to 4 pm", "14h às 16h" as (from, until); one time as (from, "")."""
    parts = re.split(r"\s*(?:-|–|—|\bto\b|\buntil\b|\bàs\b|\bas\b|\baté\b)\s*", str(value or "").strip(), maxsplit=1, flags=re.I)
    if len(parts) < 2:
        return clock(value), ""
    first, last = parts
    half = re.search(r"[ap]m\s*$", last, re.I)
    if half and not re.search(r"[ap]m\s*$", first, re.I) and first.strip().isdigit():
        first += half[0]                             # "2 to 4 pm"
    if re.search(r"\dh?$", first.strip()) and last.strip().lower().endswith("h") and first.strip().isdigit():
        first += "h"                                 # "9-11h"
    return clock(first), clock(last)


MONTHS = {**{m: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)},
          **{m: i for i, m in enumerate("janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split(), 1)},
          **{m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}, "sept": 9, "fev": 2, "abr": 4, "ago": 8, "set": 9, "out": 10, "dez": 12}
_DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6, "seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "dom": 6}


def month_of(value: Any, today: date) -> str:
    """"March 2027", "2027-03", "03/2027", "março" as YYYY-MM ("" when it names no month)."""
    s = labs.fold(str(value or ""))
    m = re.search(r"\b(\d{4})[-/](0?[1-9]|1[0-2])\b", s)
    if m:
        return f"{m[1]}-{int(m[2]):02d}"
    m = re.search(r"\b(0?[1-9]|1[0-2])[-/](\d{4})\b", s)
    if m:
        return f"{m[2]}-{int(m[1]):02d}"
    word = next((w for w in re.findall(r"[a-z]+", s) if w in MONTHS), "")
    year = re.search(r"\b(\d{4})\b", s)
    if not word:
        return ""
    return f"{int(year[1]) if year else today.year + (MONTHS[word] < today.month - 6):04d}-{MONTHS[word]:02d}"


def day_of(value: Any, month: str, today: date, pt: bool = False) -> str:
    """A day however it was written: 2027-03-03, "March 3", "3 de março", "15/03", 15 (of the month), "Monday" (of the week ahead)."""
    exact = iso(value)
    if exact:
        return exact
    s = labs.fold(str(value if value is not None else "")).strip()
    base = date(int(month[:4]), int(month[5:7]), 1) if month else today
    make = lambda y, m, d: date(y, m, d).isoformat()  # noqa: E731
    try:
        m = re.search(r"\b(\d{1,2})[/.](\d{1,2})(?:[/.](\d{4}))?\b", s)
        if m:
            a, b = int(m[1]), int(m[2])
            d, mo = (a, b) if pt or a > 12 else (b, a)
            return make(int(m[3]) if m[3] else base.year, mo, d)
        word = next((w for w in re.findall(r"[a-z]+", s) if w in MONTHS), "")
        n = re.search(r"\b(\d{1,2})(?:st|nd|rd|th|o)?\b", s)
        if word and n:
            year = re.search(r"\b(\d{4})\b", s)
            return make(int(year[1]) if year else base.year, MONTHS[word], int(n[1]))
        if re.fullmatch(r"(?:day|dia)?\s*\d{1,2}(?:st|nd|rd|th)?", s) and n and month:
            return make(base.year, base.month, int(n[1]))
        weekday = _DAYS.get(s[:3]) if re.match(r"(?:mon|tues?|wed(?:nes)?|thur?s?|fri|sat(?:ur)?|sun)(?:day)?s?\b|(?:segunda|terca|quarta|quinta|sexta)\b|(?:seg|ter|qua|qui|sex|sab(?:ado)?|dom(?:ingo)?)\b", s) else None
        if weekday is not None:
            start = today if not month or month == today.isoformat()[:7] else base
            return date.fromordinal(start.toordinal() + (-start.weekday()) % 7 + weekday).isoformat()
    except ValueError:
        pass
    return ""


def iso(value: Any) -> str:
    m = re.match(r"^\s*(\d{4})-(\d{1,2})-(\d{1,2})", str(value or ""))
    try:
        return date(int(m[1]), int(m[2]), int(m[3])).isoformat() if m else ""
    except ValueError:
        return ""


def calendar(obj: dict, pt: bool, today: Optional[date] = None) -> dict:
    events = []
    now = today or date.today()
    month = month_of(_first(obj, "month", "mes", "start"), now)
    raw = _first(obj, "events", "items", "tasks", "eventos") or []
    for r in raw[:160] if isinstance(raw, list) else []:
        if not isinstance(r, dict):
            continue
        when = _first(r, "date", "start", "start_date", "day", "data", "dia")
        first = day_of(when, month, now, pt)
        label = clean(_first(r, "label", "title", "name", "event", "evento"), 48)
        if not first or not label:
            continue
        e = {"date": first, "label": label}
        last = day_of(_first(r, "end", "end_date", "to"), first[:7], now, pt)
        if last > first:
            e["end"] = last
        start, until = hours(_first(r, "time", "hour", "hours", "start_time", "horario", "hora"))
        inside, close = (re.match(r"^\d{4}-\d{2}-\d{2}[T ](\d{2}:\d{2})", str(v or "")) for v in (when, _first(r, "end", "end_date")))
        start, until = start or (inside[1] if inside else ""), clock(_first(r, "until", "end_time")) or until or (close[1] if close else "")
        if start:
            e["time"] = start
            if until and (until > start or "end" in e):
                e["until"] = until
        for key, limit, names in (("detail", 200, ("detail", "description", "note")), ("group", 24, ("group", "category", "type"))):
            value = clean(_first(r, *names), limit)
            if value:
                e[key] = value
        events.append(e)
    if not month or (events and not any(e["date"][:7] <= month <= e.get("end", e["date"])[:7] for e in events)):
        month = min(e["date"] for e in events)[:7] if events else now.isoformat()[:7]
    out: dict = {"month": month, "events": sorted(events, key=lambda e: (e["date"], e.get("time", "")))}
    days = [date.fromisoformat(e.get(k, e["date"])).toordinal() for e in events for k in ("date", "end")]
    if len(events) > 2 and max(days) - min(days) < 7 and sum("time" in e for e in events) * 2 > len(events):
        out["view"] = "week"                         # a plan of hours within one week reads as a week
    if today:
        out["today"] = today.isoformat()
    return out


def normalize(kind: str, obj: dict, *, pt: bool = False, question: str = "", title: str = "", summary: str = "", source: Optional[str] = None, illustrative: bool = False) -> dict:
    """A candidate visual of one of the newer kinds (``spec.checked_proposal`` decides)."""
    head = {"version": 2, "kind": kind, "title": clean(_first(obj, "title", "name"), 72) or clean(title, 72) or kind.capitalize(),
            "summary": clean(_first(obj, "summary", "description", "caption"), 210) or clean(summary, 210) or clean(title, 210) or kind.capitalize()}
    if pt:
        head["lang"] = "pt"
    body = {"dynamics": lambda: dynamics(obj, pt), "math": lambda: maths(obj, pt), "motion": lambda: motion(obj, pt), "lesson": lambda: lesson(obj, pt, question), "logic": lambda: logic(obj, pt),
            "sheet": lambda: sheet(obj, pt, source, illustrative), "calendar": lambda: calendar(obj, pt, date.today()), "space": lambda: space.normalize(obj, pt), "system": lambda: system.normalize(obj, pt)}[kind]()
    return {**head, **body}
