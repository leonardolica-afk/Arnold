"""Pure helpers turning an observed page into what each decider consumes.

A *candidate* is one interactive element the worker observed, identified by
the browser-use selector index of that observation:

    {"id": 12, "kind": "click"|"fill"|"select", "tag": "a", "role": "link",
     "label": "API reference", "href": "...", "value": "...", "options": [...],
     "input_type": "", "in_form": False, "form_method": "", "disabled": False,
     "checked": None}

Element ids are only valid for the observation they came from; the agent
re-observes after every action, so a stale id can never be acted on.
"""
from __future__ import annotations

import hashlib
from typing import Optional
from urllib.parse import urlsplit

from ..policy import DENY, action_permission

LABEL_CHARS = 80
SYSTEM2_TEXT_CHARS = 3000
SYSTEM1_TEXT_CHARS = 1200
MAX_SYSTEM2_CANDIDATES = 80

NON_TEXT_INPUTS = {"button", "submit", "reset", "checkbox", "radio", "image", "file", "hidden", "range", "color"}


def candidate_kind(tag: str, input_type: str, role: str, contenteditable: bool = False) -> str:
    tag = (tag or "").lower()
    if tag == "select":
        return "select"
    if tag == "textarea" or contenteditable:
        return "fill"
    if tag == "input" and (input_type or "text").lower() not in NON_TEXT_INPUTS:
        return "fill"
    if role in ("textbox", "searchbox") and tag not in ("button", "a"):
        return "fill"
    return "click"


def clean_label(*parts: Optional[str]) -> str:
    for part in parts:
        if part and str(part).strip():
            return " ".join(str(part).split())[:LABEL_CHARS]
    return ""


def page_signature(url: str, title: str, text: str, scroll_y: int = 0) -> str:
    """Identity of what the agent currently sees (content *and* scroll position)."""
    return hashlib.sha1(f"{url}\n{title}\n{scroll_y}\n{text[:4000]}".encode("utf-8", "replace")).hexdigest()[:16]


_ACTION_OF_KIND = {"click": "click", "fill": "type", "select": "select"}


def to_laya_page(obs: dict, mode: Optional[str] = None) -> dict:
    """The jev-ultrafast observation format the Laya checkpoint was trained on.

    With ``mode``, only the elements the task's mode would let System 1 act on
    are offered: in read-only mode a search box, dropdown or form button is
    left out, so System 1 chooses among the links and scrolling it may use
    instead of proposing a move the policy refuses and abstaining.
    """
    actions = []
    for c in obs.get("candidates", []):
        if c.get("disabled"):
            continue
        if mode is not None and action_permission(
                {"type": _ACTION_OF_KIND.get(c.get("kind"), "click")}, c, mode)[0] == DENY:
            continue
        base = {"node": c["id"], "label": c.get("label") or c.get("tag", "element")}
        if c.get("role"):
            base["role"] = c["role"]
        if c.get("checked") is not None:
            base["checked"] = bool(c["checked"])
        if c["kind"] == "select":
            current = c.get("value", "")
            for k, option in enumerate(c.get("options") or []):
                actions.append({**base, "id": f"e{c['id']}o{k}", "kind": "select",
                                "label": f"{base['label']} → {option}", "value": option, "current_value": current})
        elif c["kind"] == "fill":
            actions.append({**base, "id": f"e{c['id']}", "kind": "fill", "current_value": c.get("value", ""),
                            "value": c.get("value", "")})
        else:
            actions.append({**base, "id": f"e{c['id']}", "kind": "click"})
    actions.append({"id": "scroll_down", "kind": "scroll", "label": "Scroll down"})
    actions.append({"id": "wait", "kind": "wait", "label": "Wait for the page to update"})
    return {"url": obs.get("url", ""), "title": obs.get("title", ""),
            "text": (obs.get("text") or "")[:SYSTEM1_TEXT_CHARS], "actions": actions}


def _short_href(href: str, page_url: str) -> str:
    """Same-origin links as a path (shorter, harder to confuse), others in full."""
    try:
        h, p = urlsplit(href), urlsplit(page_url)
    except ValueError:
        return href[:90]
    if h.scheme == p.scheme and h.netloc == p.netloc:
        return (h.path or "/") + (f"?{h.query}" if h.query else "")
    return href[:90]


def describe_candidates(candidates: list[dict], limit: int = MAX_SYSTEM2_CANDIDATES, page_url: str = "") -> str:
    """One line per element: ``[id] what "label" details`` (the id is what actions refer to)."""
    lines = []
    # what is on screen first: the observation reaches far below the view (the page's order otherwise)
    candidates = [c for c in candidates if c.get("near", True)] + [c for c in candidates if not c.get("near", True)]
    for c in candidates[:limit]:
        if c.get("disabled"):
            continue
        what = {"fill": "text field", "select": "dropdown"}.get(c["kind"]) or c.get("role") or c.get("tag") or "element"
        if what in ("a",):
            what = "link"
        bits = [f"[{c['id']}]", what, '"' + (c.get("label") or "").replace('"', "'") + '"']
        if c["kind"] == "fill":
            bits.append(f"value={c.get('value', '')!r}")
            if c.get("input_type") == "password":
                bits.append("(password field: never type here)")
        if c["kind"] == "select":
            bits.append(f"selected={c.get('value', '')!r} options={c.get('options', [])[:15]!r}")
        if c.get("href"):
            bits.append(f"-> {_short_href(c['href'], page_url)}")
        if c.get("checked") is not None:
            bits.append(f"checked={c['checked']}")
        if c.get("in_form") and c.get("form_method") == "post":
            bits.append("(submits a form)")
        lines.append(" ".join(b for b in bits if b))
    if len(candidates) > limit:
        lines.append(f"... {len(candidates) - limit} more elements not shown (scroll to reveal others)")
    return "\n".join(lines)


def describe_history(history: list[dict], limit: int = 8) -> str:
    out = []
    for h in history[-limit:]:
        what = h.get("summary") or h.get("action", {}).get("type", "")
        kind = (h.get("action") or {}).get("type")
        if not h.get("ok"):
            result = f"FAILED: {h.get('error', '')[:120]}"
        elif kind in ("type", "select"):
            result = "done, the field now has this value (do not repeat it)"
        else:
            result = "ok, page changed" if h.get("page_changed") else "ok, page unchanged"
        out.append(f"{h.get('n', '?')}. [{h.get('route', '?')}] {what} -> {result}")
    return "\n".join(out) or "(no actions yet)"


def summarize_action(action: dict, candidates_by_id: dict) -> str:
    kind = action.get("type", "")
    c = candidates_by_id.get(action.get("element")) if action.get("element") is not None else None
    target = f" '{c.get('label') or c.get('tag')}'" if c else ""
    if kind == "type":
        return f"type {action.get('text', '')!r} into{target}"
    if kind == "select":
        return f"select {action.get('text', '')!r} in{target}"
    if kind == "navigate":
        return f"navigate to {action.get('url', '')}"
    if kind == "done":
        return "done"
    return f"{kind}{target}"
