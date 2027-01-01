"""The owner corrected something: which lines of their own notes still say the old thing, and how each would read.

Found by code, never by a model, and changed only after a yes (``Knowledge.propose_mend``, ``accept``). A line keeps its own wording where
the old answer stands in it as it was; only the answer is another. Arnold's own notes are not looked at here: they follow its memory.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..core import slots
from . import gate
from .index import Index

MOST = 12                                                # lines offered at once
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")
_MENTION = re.compile(r"\b(?:fav|preferid|predilet|liv|mora|name|nome|called|chama|birthday|time ?zone|email|language|work|trabalh)", re.I)


@dataclass(frozen=True)
class Place:
    path: str
    line: str                                            # as it stands, without its bullet
    new: str


def _differs(a: str, b: str) -> bool:
    x, y = (re.sub(r"^(?:the|an?|o|a|os|as) ", "", " ".join(re.findall(r"\w+", gate.plain(v).lower()))) for v in (a, b))
    return bool(x and y) and not slots.alike(x, y) and x not in y and y not in x


def rewritten(line: str, here: slots.Slot, old: str, new: str) -> str:
    """The line with the new answer in it: in the place of the old one where that stands there as a word, else of what the line gives as its answer."""
    words, tail = gate.plain(line), line[len(gate.plain(line)):]
    for answer in (old, here.value if len(here.value.split()) <= 4 else ""):
        found = re.search(rf"(?<!\w){re.escape(answer)}(?!\w)", words, re.I) if answer else None
        if found is not None:
            said = new[:1].upper() + new[1:] if found.group()[:1].isupper() and not found.start() else new
            return words[:found.start()] + said + words[found.end():] + tail
    return ""


def find(index: Index, statement: str, old: str = "") -> list[Place]:
    """Where the notes give another answer than ``statement`` ("The user's favorite fruit is quinces."). ``old``: the fact it replaced."""
    new, was = slots.slot(statement), slots.slot(old) if old else None
    out: list[Place] = []
    if new is None or not new.value or new.many and was is None:
        return out
    before = was.value if was is not None else ""
    with index.lock:
        for path, note in sorted(index.notes.items()):
            if note.kept:
                continue
            for section in note.sections:
                for raw in section.text.split("\n"):
                    line = _BULLET.sub("", raw).strip()
                    if not line or not _MENTION.search(line) or len(line) > 400:
                        continue
                    words = re.sub(r"\*\*|__", "", gate.plain(line))
                    here = next((s for part in (words, *re.split(r"(?<=[.!?;])\s+", words)) if (s := slots.slot(part)) is not None and s.same(new)), None)
                    if here is None or not _differs(here.value, new.value) or new.many and _differs(here.value, before):
                        continue
                    better = rewritten(line, here, before, new.value) or gate.line_for(statement, gate.TOLD)[2:]
                    if better != line and len(out) < MOST:
                        out.append(Place(path, line, better))
    return out


_YES = re.compile(r"^\W*(?:arnold,? )?(?:(?:yes|yeah|yep|yup|sure|ok(?:ay)?|please|go ahead|do it|of course|absolutely|sim|claro|pode(?: ser| sim)?|isso|por favor|faz isso|beleza)\b[\s,.!]*)+"
                  r"(?:(?:please |can you |pode )?(?:change|update|correct|fix|rewrite|replace|do|muda|mude|mudar|atualiza|atualize|corrige|corrija|troca|troque)\b(?: (?:it|them|that|those|all|both|my notes?|the notes?|in my notes?|there|too|as well|"
                  r"isso|eles|elas|tudo|as duas|minhas notas|as notas|nas minhas notas|l[a\u00e1]|tamb[e\u00e9]m))*)?[\s,.!]*(?:please|thanks|thank you|por favor|obrigad[oa])?\W*$", re.I)


def says_yes(text: str) -> bool:
    """Nothing but a yes: "yes", "sure, change them", "sim, muda nas minhas notas". Whatever goes on to something else is none."""
    return len(text or "") <= 80 and _YES.match(text or "") is not None


def button(places: list, portuguese: bool = False) -> str:
    """What the button under the reply says."""
    notes = {p[0] for p in places}
    if len(notes) == 1:
        name = next(iter(notes)).rsplit("/", 1)[-1].removesuffix(".md")
        name = name if len(name) <= 40 else name[:39].rstrip() + "\u2026"
        return f"Change it in \u201c{name}\u201d"
    return f"Change it in {len(notes)} of my notes"


def ask(n: int) -> str:
    """For the model that answers. No name and no word of the notes: it may be an online one."""
    return (f"[{'One line' if n == 1 else f'{n} lines'} in the user's own notes still {'says' if n == 1 else 'say'} the old thing. You may not change their notes without a yes: end with one short question, "
            "whether you shall change it there too. A button under your reply does it. Do not say that it is done.]")
