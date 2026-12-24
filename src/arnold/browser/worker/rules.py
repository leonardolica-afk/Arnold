"""Deterministic routing rules: the zero-model fast path.

They only fire when the goal is explicit enough to act without judgement:
an explicit URL to open, or a *quoted* term that names exactly one element
("open the 'API reference' page", "search for 'asyncio'", "choose 'Rust'").
Anything ambiguous returns ``None`` and is escalated to the next route.
"""
from __future__ import annotations

import re
from typing import Optional

from ..policy import normalize_url

QUOTED = re.compile(r"(?:(?<=[\s(:])|^)[\"'“‘«]([^\"'“”‘’«»]{1,120})[\"'”’»](?=[\s.,;:!?)]|$)")
URL_RE = re.compile(r"https?://[^\s'\"<>)]+")
# A site named without https:// ("find a potato image in google.com"): common top-level domains only,
# so file names (README.md, setup.py) and abbreviations (e.g.) are not taken for sites.
_TLDS = ("com|org|net|edu|gov|io|ai|dev|app|co|info|biz|me|tv|xyz|site|online|store|shop|news|wiki|"
         "uk|us|br|de|fr|es|it|pt|nl|be|ch|at|se|no|dk|fi|ie|ru|ua|jp|cn|kr|in|au|nz|ca|mx|ar|cl|za|eu")
BARE_SITE_RE = re.compile(rf"(?<![\w@/.:-])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?:{_TLDS})(?![\w-])"
                          r"(?:/[^\s'\"<>)]*)?", re.I)
SEARCH_HINT = re.compile(r"(?i)\b(search|look up|find|query|type|enter|fill)\b")
SELECT_HINT = re.compile(r"(?i)\b(select|choose|pick|set)\b")


INFO_HINT = re.compile(r"(?i)(\?|\b(what|when|which|who|whose|where|why|how (many|much|long|often|to)|tell me|"
                       r"find|look up|summari[sz]e|list|read)\b)")


def is_information_goal(goal: str) -> bool:
    """Goals that ask for information: their answer may appear on any page the task opens."""
    return bool(INFO_HINT.search(goal or ""))


def quoted_terms(goal: str) -> list[str]:
    return [m.strip() for m in QUOTED.findall(goal or "") if m.strip()]


def goal_urls(goal: str) -> list[str]:
    """The URLs the goal names, in order; a bare site ("google.com") with https:// added."""
    goal = goal or ""
    full = list(URL_RE.finditer(goal))
    found = [(m.start(), m.group(0).rstrip(".,;")) for m in full]
    for m in BARE_SITE_RE.finditer(goal):
        if not any(u.start() <= m.start() < u.end() for u in full):
            found.append((m.start(), normalize_url(m.group(0).rstrip(".,;"))))
    return [u for _, u in sorted(found)]


def _norm(text: str) -> str:
    return " ".join((text or "").lower().split())


def _done_terms(history: list[dict]) -> set[str]:
    done = set()
    for h in history:
        if h.get("ok") and h.get("term"):
            done.add(_norm(h["term"]))
    return done


def _is_search_box(c: dict) -> bool:
    text = _norm(" ".join(str(c.get(k) or "") for k in ("label", "role", "name", "placeholder")))
    return "search" in text or c.get("role") == "searchbox" or c.get("input_type") == "search"


def deterministic_step(goal: str, obs: dict, history: list[dict], start_url: str = "",
                       allow_done: bool = True) -> Optional[dict]:
    """Return a typed action (with ``term`` bookkeeping) or ``None``.

    ``allow_done``: whether the rules may declare the task complete once every
    quoted step is done (only sensible when no model can judge the rest of the goal).
    """
    url = obs.get("url", "") or ""
    candidates = [c for c in obs.get("candidates", []) if not c.get("disabled")]
    navigated = any(h.get("action", {}).get("type") == "navigate" and h.get("ok") for h in history)

    # 1. open the explicit start page / URL named in the goal
    target = start_url or (goal_urls(goal)[0] if goal_urls(goal) else "")
    if target and not navigated and _norm(url.rstrip("/")) != _norm(target.rstrip("/")):
        return {"type": "navigate", "url": target, "reason": "explicit URL in the task"}
    if not url or url.startswith(("about:", "chrome:")):
        return None

    terms = quoted_terms(goal)
    done = _done_terms(history)
    last = history[-1] if history else None

    # 2. submit what was just typed
    if last and last.get("ok") and last.get("action", {}).get("type") == "type" and not last.get("page_changed") \
            and last.get("action", {}).get("element") in {c["id"] for c in candidates}:
        submit = [c for c in candidates if c["kind"] == "click" and _norm(c.get("label")) in ("search", "go", "submit search")]
        if len(submit) == 1:
            return {"type": "click", "element": submit[0]["id"], "reason": "submit the typed search"}
        return {"type": "press_enter", "element": last["action"]["element"], "reason": "submit the typed text"}

    for term in terms:
        key = _norm(term)
        if key in done:
            continue
        # 3. choose an option
        if SELECT_HINT.search(goal):
            selects = [c for c in candidates if c["kind"] == "select" and any(_norm(o) == key for o in c.get("options", []))]
            if len(selects) == 1:
                if _norm(selects[0].get("value")) == key:
                    continue
                option = next(o for o in selects[0]["options"] if _norm(o) == key)
                return {"type": "select", "element": selects[0]["id"], "text": option, "term": term,
                        "reason": f"the goal names the option '{term}'"}
        # 4. click the one element whose label is exactly the quoted term
        exact = [c for c in candidates if c["kind"] == "click" and _norm(c.get("label")) == key]
        if len(exact) == 1:
            return {"type": "click", "element": exact[0]["id"], "term": term,
                    "reason": f"exactly one element is labelled '{term}'"}
        # 5. type the quoted term into the only search box
        if SEARCH_HINT.search(goal):
            boxes = [c for c in candidates if c["kind"] == "fill" and c.get("input_type") != "password"]
            search_boxes = [c for c in boxes if _is_search_box(c)] or (boxes if len(boxes) == 1 else [])
            if len(search_boxes) == 1 and _norm(search_boxes[0].get("value")) != key:
                return {"type": "type", "element": search_boxes[0]["id"], "text": term, "term": term,
                        "reason": f"type the quoted search term '{term}'"}
        return None  # the next quoted term needs judgement: escalate
    # 6. every explicit step is done: claim completion (verified by System 2 when available)
    rejected = any(h.get("summary") == "claimed done" for h in history)
    if allow_done and terms and not rejected and last and last.get("ok") and \
            (last.get("page_changed") or last.get("action", {}).get("type") == "select"):
        return {"type": "done", "reason": "all explicitly named steps are completed"}
    return None
