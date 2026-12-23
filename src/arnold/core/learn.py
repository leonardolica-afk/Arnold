"""Memories and standing rules learned from the conversation, as it goes.

What you tell Arnold about yourself ("my name is Lia", "I prefer metric units", "remember that the
server is in Lisbon") becomes a *semantic* memory; what you tell it to always or never do ("never
use emojis", "always answer in Portuguese", "from now on keep replies short") becomes a *procedural*
memory: a standing rule, Arnold's skills. Both are written to the memory store (``core/memory.py``)
as accepted memories with ``origin='auto'`` and the message they came from as their source, so the
Memory page shows them and one click forgets them. "Forget that …" rejects the matching memory.

Extraction is deterministic (patterns, English and Portuguese) and runs on this computer: no extra
model request, nothing leaves the machine. Questions, hypotheticals and quoted or code text are
skipped. A new rule that contradicts an older one ("always X" after "never X") supersedes it.

The learned memories reach the model through ``prompt_section``, under the same gate as the private
profile (local models always; API models only when the user allowed sharing the profile).
"""
from __future__ import annotations

import re
from typing import Optional

MAX_LEN = 220
MIN_LEN = 6

_RULE_PATTERNS = [
    # (regex, polarity) - the captured group is the rule's body
    (r"^(?:please\s+)?(?:you\s+(?:should|must)\s+)?never\s+(?:ever\s+)?(.+)$", "never"),
    (r"^(?:please\s+)?(?:don't|do not)\s+ever\s+(.+)$", "never"),
    (r"^(?:please\s+)?(?:you\s+(?:should|must)\s+)?always\s+(.+)$", "always"),
    (r"^(?:from now on|going forward|in the future)[,:]?\s+(?:please\s+)?(?:always\s+)?(.+)$", "always"),
    (r"^(?:por favor[,]?\s+)?nunca\s+(?:mais\s+)?(.+)$", "never"),
    (r"^(?:por favor[,]?\s+)?sempre\s+(.+)$", "always"),
    (r"^(?:a partir de agora|daqui (?:para|pra) frente)[,:]?\s+(?:sempre\s+)?(.+)$", "always"),
]
_FACT_PATTERNS = [
    (r"^(?:please\s+)?remember\s+(?:that\s+)?(.+)$", "{0}"),
    (r"^(?:lembre(?:-se)?|lembra)\s+(?:de\s+)?(?:que\s+)?(.+)$", "{0}"),
    (r"^my name is\s+(.+)$", "The user's name is {0}"),
    (r"^call me\s+(.+)$", "The user wants to be called {0}"),
    (r"^i live in\s+(.+)$", "The user lives in {0}"),
    (r"^i work (?:at|for)\s+(.+)$", "The user works at {0}"),
    (r"^i work as\s+(.+)$", "The user works as {0}"),
    (r"^i(?:'m| am) an?\s+(.+)$", "The user is a {0}"),
    (r"^i prefer\s+(.+)$", "The user prefers {0}"),
    (r"^i (?:really\s+)?(?:like|love|enjoy)\s+(.+)$", "The user likes {0}"),
    (r"^i (?:don't|do not) like\s+(.+)$", "The user does not like {0}"),
    (r"^i hate\s+(.+)$", "The user dislikes {0}"),
    (r"^my (favou?rite(?: \w+){1,3}?|birthday|timezone|time zone|job|role|email|language) is\s+(.+)$", "The user's {0} is {1}"),
    (r"^meu nome (?:é|e)\s+(.+)$", "O nome do usuário é {0}"),
    (r"^(?:me chame|pode me chamar) de\s+(.+)$", "O usuário quer ser chamado de {0}"),
    (r"^(?:eu )?moro em\s+(.+)$", "O usuário mora em {0}"),
    (r"^(?:eu )?trabalho (?:na|no|em|como)\s+(.+)$", "O usuário trabalha {0}"),
    (r"^(?:eu )?prefiro\s+(.+)$", "O usuário prefere {0}"),
    (r"^(?:eu )?(?:gosto|adoro) de\s+(.+)$", "O usuário gosta de {0}"),
]
_FORGET = [r"^(?:please\s+)?forget\s+(?:that\s+|about\s+)?(.+)$", r"^(?:esqueça|esqueca|esquece)\s+(?:que\s+)?(.+)$"]
_SKIP_START = re.compile(r"^(?:if|what if|suppose|imagine|when|whether|se|e se|quando|como)\b", re.I)
_SENTENCE = re.compile(r"(?<=[.!;\n])\s+")
_JOIN = re.compile(r",?\s+(?:and|but|e|mas)\s+(?=(?:i|i'm|my|eu|meu|minha)\b)", re.I)


def _clauses(text: str) -> list[str]:
    """The message's sentences, without code, quotes and questions."""
    text = re.sub(r"```.*?```", " ", text or "", flags=re.S)
    text = re.sub(r"`[^`]*`", " ", text)
    out = []
    for raw in (part for sentence in _SENTENCE.split(text) for part in _JOIN.split(sentence)):
        s = raw.strip().strip("\"'“”")
        if not s or s.endswith("?") or len(s) > MAX_LEN * 2:
            continue
        s = re.sub(r"^(?:ok(?:ay)?|hey|arnold|and|also|btw|by the way|e|também|tambem)[,:]?\s+", "", s, flags=re.I)
        s = re.sub(r"^(?:arnold)[,:]?\s+", "", s, flags=re.I)
        if not _SKIP_START.match(s):
            out.append(s.rstrip(".!; "))
    return out


def _clean(body: str) -> str:
    body = " ".join(body.split()).strip(" ,.;:!")
    return body[:MAX_LEN]


def _rule_text(polarity: str, body: str, portuguese: bool) -> str:
    if portuguese:
        return ("Nunca " if polarity == "never" else "Sempre ") + body + "."
    return ("Never " if polarity == "never" else "Always ") + body + "."


def extract(text: str) -> dict:
    """{"rules": [(polarity, body, statement)], "facts": [statement], "forget": [phrase]} from one message."""
    found = {"rules": [], "facts": [], "forget": []}
    for clause in _clauses(text):
        hit = False
        for pat in _FORGET:
            m = re.match(pat, clause, flags=re.I)
            if m and len(m.group(1)) >= 3:
                found["forget"].append(_clean(clause[m.start(1):]))
                hit = True
                break
        if hit:
            continue
        for pat, polarity in _RULE_PATTERNS:
            m = re.match(pat, clause, flags=re.I)
            if m:
                body = _clean(clause[m.start(1):])
                if len(body) >= MIN_LEN:
                    pt = pat.startswith("^(?:por") or pat.startswith("^(?:a partir")
                    body = body[0].lower() + body[1:]
                    found["rules"].append((polarity, body.lower(), _rule_text(polarity, body, pt)))
                hit = True
                break
        if hit:
            continue
        for pat, template in _FACT_PATTERNS:
            m = re.match(pat, clause, flags=re.I)
            if m:
                groups = [_clean(clause[m.start(i):m.end(i)]) for i in range(1, (m.lastindex or 0) + 1)]
                if all(len(g) >= 2 for g in groups) and len(" ".join(groups)) >= 3:
                    statement = template.format(*groups)
                    statement = statement[0].upper() + statement[1:]
                    found["facts"].append(statement.rstrip(".") + ".")
                break
    return found


def _norm(text: str) -> str:
    return re.sub(r"[^\w ]+", "", " ".join((text or "").lower().split()))


def _rule_body(text: str) -> tuple[str, str]:
    low = _norm(text)
    for word, pol in (("never ", "never"), ("nunca ", "never"), ("always ", "always"), ("sempre ", "always")):
        if low.startswith(word):
            return pol, low[len(word):]
    return "", low


def learn(store, text: str, event_id: Optional[int] = None) -> list[dict]:
    """Write what one user message teaches into the store. Returns the changes:
    [{"action": "added"|"replaced"|"forgot", "id", "kind", "text"}]."""
    found = extract(text)
    if not any(found.values()):
        return []
    sources = [event_id] if event_id else []
    current = store.memories(("accepted", "proposed"), 1000)
    known = {_norm(m["text"]): m for m in current}
    changes: list[dict] = []
    for phrase in found["forget"]:
        for m in store.search_memories(phrase, ("accepted", "proposed"), 3):
            if _norm(phrase) in _norm(m["text"]) or len(_norm(phrase)) > 12:
                store.set_memory_status(int(m["id"]), "rejected")
                changes.append({"action": "forgot", "id": m["id"], "kind": m["kind"], "text": m["text"]})
                break
    for polarity, body, statement in found["rules"]:
        if _norm(statement) in known:
            continue
        opposite = None
        for m in current:
            if m["kind"] == "procedural":
                pol, other = _rule_body(m["text"])
                if pol and pol != polarity and other == _norm(body):
                    opposite = m
                    break
        mid = store.add_memory(statement, "procedural", sources=sources, status="accepted", origin="auto",
                               supersedes=int(opposite["id"]) if opposite else None)
        changes.append({"action": "replaced" if opposite else "added", "id": mid, "kind": "procedural",
                        "text": statement})
        known[_norm(statement)] = {"text": statement}
    for statement in found["facts"]:
        if _norm(statement) in known:
            continue
        mid = store.add_memory(statement, "semantic", sources=sources, status="accepted", origin="auto")
        changes.append({"action": "added", "id": mid, "kind": "semantic", "text": statement})
        known[_norm(statement)] = {"text": statement}
    return changes


def prompt_section(store, limit: int = 40) -> str:
    """The accepted memories for the system prompt: standing rules first, then facts."""
    try:
        mems = store.memories(("accepted",), 300)
    except Exception:  # noqa: BLE001 - a closed store adds nothing
        return ""
    rules = [m["text"] for m in mems if m["kind"] == "procedural"][:limit]
    facts = [m["text"] for m in mems if m["kind"] == "semantic"][:limit]
    parts = []
    if rules:
        parts.append("Standing rules the user gave you (follow them in every reply unless they would break a "
                     "safety rule):\n" + "\n".join(f"- {r}" for r in rules))
    if facts:
        parts.append("What you remember about the user (from earlier conversations; the user can review and "
                     "forget these on the Memory page):\n" + "\n".join(f"- {f}" for f in facts))
    return "\n\n".join(parts)
