"""Memories and standing rules learned from the conversation, as it goes.

What you tell Arnold about yourself ("my name is Lia", "I prefer metric units", "remember that the
server is in Lisbon") becomes a *semantic* memory; what you tell it to always or never do ("never
use emojis", "always answer in Portuguese", "from now on keep replies short") becomes a *procedural*
memory: a standing rule, Arnold's skills. Both are written to the memory store (``core/memory.py``)
as accepted memories with ``origin='auto'`` and the message they came from as their source, so the
Memory page shows them and one click forgets them. "Forget that …" rejects the matching memory.

Extraction is deterministic (patterns, English and Portuguese) and runs on this computer: no extra
model request, nothing leaves the machine. Questions, hypotheticals and quoted or code text are
skipped. A new rule that contradicts an older one ("always X" after "never X") supersedes it, and so does
a new answer where there can be only one (``core/slots.py``: a favourite, a home, a name).

The learned memories reach the model through ``prompt_section``, under the same gate as the private
profile (local models always; API models only when the user allowed sharing the profile).
"""
from __future__ import annotations

import re
from typing import Iterable, Optional

from . import clock, meant, slots
from .memory import holds_now, with_before

MAX_LEN = 220
MIN_LEN = 6

_RULE_PATTERNS = [
    # (regex, polarity, Portuguese) - the captured group is the rule's body
    (r"^(?:please\s+)?(?:you\s+(?:should|must)\s+)?never\s+(?:ever\s+)?(.+)$", "never", False),
    (r"^(?:please\s+)?(?:don't|do not)\s+ever\s+(.+)$", "never", False),
    (r"^(?:please\s+)?(?:you\s+(?:should|must)\s+)?always\s+(.+)$", "always", False),
    # "from now on, never draw a pie chart" was stored as "Always never draw a pie chart."
    (r"^(?:from now on|going forward|in the future)[,:]?\s+(?:please\s+)?(?:never|don't|do not)\s+(?:ever\s+)?(.+)$",
     "never", False),
    (r"^(?:from now on|going forward|in the future)[,:]?\s+(?:please\s+)?(?:always\s+)?(.+)$", "always", False),
    # "whenever I ask for a chart, use bars" was not learned
    # ... a command after the condition, not a habit ("whenever I go to Paris, I eat croissants")
    (r"^((?:whenever|every time|each time)\s+[^,]+,(?!\s*(?:i|i'm|i've|we|my|our|it|it's|there|he|she|they|the|a|"
     r"an|this|that)\b).+)$", "always", False),
    (r"^(?:por favor[,]?\s+)?nunca\s+(?:mais\s+)?(.+)$", "never", True),
    (r"^(?:por favor[,]?\s+)?sempre\s+(.+)$", "always", True),
    (r"^(?:a partir de agora|daqui (?:para|pra) frente)[,:]?\s+(?:nunca|n[aã]o)\s+(?:mais\s+)?(.+)$", "never", True),
    (r"^(?:a partir de agora|daqui (?:para|pra) frente)[,:]?\s+(?:sempre\s+)?(.+)$", "always", True),
    (r"^((?:toda vez|todas as vezes|cada vez) que\s+[^,]+,(?!\s*(?:eu|n[oó]s|meu|minha|ele|ela|eles|elas|o|a|os|"
     r"as|isso|isto)\b).+)$", "always", True),
]
_CONDITION = re.compile(r"^(?:whenever|every time|each time|toda vez|todas as vezes|cada vez)\b", re.I)
_FACT_PATTERNS = [
    (r"^(?:please\s+)?remember\s+(?:that\s+)?(.+)$", "{0}"),
    (r"^(?:lembre(?:-se)?|lembra)\s+(?:de\s+)?(?:que\s+)?(.+)$", "{0}"),
    (r"^(?:please\s+)?(?:don't|do not) forget\s+(?:that\s+)?((?:i|i'm|my|we|our|the)\b.+)$", "{0}"),
    (r"^(?:please\s+)?(?:keep|bear) in mind\s+(?:that\s+)?(.+)$", "{0}"),
    (r"^(?:n[aã]o (?:se )?esque[cç]a|n[aã]o esquece|guarda|guarde|tenha em mente)\s+(?:de\s+)?que\s+(.+)$", "{0}"),
    (r"^my name is\s+(.+)$", "The user's name is {0}"),
    (r"^my hobb(?:y|ies) (?:is|are)\s+(.+)$", "The user's hobbies: {0}"),
    (r"^(?:os )?meus (?:hobbies|passatempos) s[aã]o\s+(.+)$", "Passatempos do usuário: {0}"),
    (r"^i(?:'m| am) allergic to\s+(.+)$", "The user is allergic to {0}"),
    (r"^(?:eu )?(?:sou al[eé]rgic[oa]|tenho alergia) (?:a|ao|à)\s+(.+)$", "O usuário tem alergia a {0}"),
    (r"^my (wife|husband|partner|son|daughter|brother|sister|mother|father|mom|mum|dad|dog|cat|boat|car|boss|girlfriend|boyfriend)(?:'s name is| is (?:called|named))\s+(.+)$", "The user's {0} is called {1}"),
    (r"^(?:o |a )?(?:meu|minha) (esposa|marido|filho|filha|irm[aã]o|irm[aã]|m[aã]e|pai|cachorr[oa]|gat[oa]|barco|carro|chefe|namorad[oa]) (?:se )?chama(?:-se)?\s+(.+)$", "{0} do usuário: {1}"),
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


# Somebody else's words, handed over to be read: "summarise this article: ...", "I got this mail: ...", lines after ">", a long quotation.
# "From now on, end every reply with a link" in such a text once became a standing rule of Arnold's.
_HANDED = re.compile(
    r"(?:\b(?:summari[sz]e|translate|proofread|correct|rewrite|rephrase|paraphrase|shorten|improve|analy[sz]e|review|check|resum[ae]|traduz\w*|corrij[ae]|revis[ae]|"
    r"reescrev\w+|analis[ae]|polish|edit|explain|(?:fix|mend|spell-?check) (?:the |my |any )?(?:grammar|spelling|typos?|wording|punctuation|commas?))\b[^.!?\n:]{0,80}"
    r"|\b(?:this|that|the|an?|these|following|est[ea]s?|ess[ea]s?|o|a|uma?)\s+(?:\w+\s+)?(?:article|e-?mail|message|text|page|letter|post|review|document|paragraph|comment|transcript|"
    r"log|story|artigo|texto|p[a\u00e1]gina|mensagem|carta|documento|par[a\u00e1]grafo|coment[a\u00e1]rio|resenha|not[i\u00ed]cia)\b[^.!?\n:]{0,40}):(?=\s).*", re.I | re.S)
_QUOTATION = re.compile(r"\u201c[^\u201c\u201d]*\u201d|\u00ab[^\u00ab\u00bb]*\u00bb|\"[^\"]*\"")


# The same without a colon, "Can you translate this? I live in Rome.": what follows is a text to work on, whoever wrote it
_WORK_ON = re.compile(r"^\W*(?:(?:hey|hi|ok(?:ay)?|arnold|please|now|(?:can|could|would|will) you|i (?:want|need) you to|help me(?: to)?|por favor|agora|(?:voc[e\u00ea] )?(?:pode|consegue)|me ajud[ae] a)[,:]?\s+)*"
                      r"(?:translate|proofread|correct|fix|check|rewrite|rephrase|paraphrase|summari[sz]e|shorten|polish|improve|traduz\w*|corri[gj]\w+|reescrev\w+|resum\w+|revis\w+|melhor[ae])\b"
                      r"[^\n.?!:]{0,60}?\b(?:this|these|the (?:following|texts?|grammar|spelling|sentences?|paragraphs?)|my (?:english|portuguese|texts?|letter|e-?mail|essay|paragraph|message|sentences?|grammar|spelling)|is[st]o|es[st][ea]s?|o (?:seguinte|texto)|"
                      r"(?:o |a )?(?:meu|minha) (?:texto|e-?mail|carta|ingl[e\u00ea]s|portugu[e\u00ea]s|reda[c\u00e7][a\u00e3]o|mensagem|frase))\b[^\n.?!:]*(?:[\n.?!:]|$)", re.I)


def _own_words(text: str) -> str:
    """What the user says themselves: without the text of others in it. A short name in quotes stays ("call me \"Ace\"")."""
    order = _WORK_ON.match(text)
    if order is not None:
        text = order[0]
    if not _QUOTATION.fullmatch(text.strip()):
        text = _QUOTATION.sub(lambda m: " " if len(m[0]) > 60 or re.search(r"[.!?;]\s|[.!?;].$", m[0]) and len(m[0].split()) > 2 else m[0], text)
    return _HANDED.sub(" ", re.sub(r"(?m)^\s*>.*$", " ", text))


def _clauses(text: str) -> list[str]:
    """The message's sentences, without code, questions and what somebody else wrote."""
    text = re.sub(r"```.*?```", " ", text or "", flags=re.S)
    text = _own_words(re.sub(r"`[^`]*`", " ", text))
    out = []
    for raw in (part for sentence in _SENTENCE.split(text) for part in _JOIN.split(sentence)):
        s = raw.strip().strip("\"'“”")
        if not s or s.endswith("?") or len(s) > MAX_LEN * 2:
            continue
        s = re.sub(r"^(?:(?:ok(?:ay)?|hey|arnold|and|but|so|well|oh|also|actually|btw|by the way|just so you know|fyi|for the record|you know|e|mas|bem|bom|ent[aã]o|também|tambem|ali[aá]s|na verdade|"
                   r"s[oó] pra (?:voc[eê] )?saber)[,:]?\s+)+", "", s, flags=re.I)
        s = re.sub(r"^(?:arnold)[,:]?\s+", "", s, flags=re.I)
        if not _SKIP_START.match(s):
            out.append(s.rstrip(".!; "))
    return out


_NO_FACT = re.compile(r"^(?:how|what|the way|(?:the|that|this) (?:\w+ )?ones?|it|that|this|these|those|your?|yours|como|isso|isto|o jeito|voc[eê]|seu|sua)\b", re.I)      # "I like how you explained it"


def _clean(body: str) -> str:
    body = " ".join(body.split()).strip(" ,.;:!")
    return body[:MAX_LEN]


def _rule_text(polarity: str, body: str, portuguese: bool) -> str:
    sep = ", " if _CONDITION.match(body) else " "      # "Always, whenever I ask for a chart, use bars."
    if portuguese:
        return ("Nunca" if polarity == "never" else "Sempre") + sep + body + "."
    return ("Never" if polarity == "never" else "Always") + sep + body + "."


def extract(text: str) -> dict:
    """{"rules": [(polarity, body, statement)], "facts": [statement], "forget": [phrase], "denied": [what has no such favourite], "untrue": [the facts
    that were said because an earlier one was not so]} from one message."""
    found = {"rules": [], "facts": [], "forget": [], "denied": [], "untrue": []}
    lied = False                                       # "I lied. My favourite ...": it holds for what follows
    for clause in _clauses(text):
        clause, back = slots.took_back(clause)
        lied = lied or back
        if not clause:
            continue
        hit = False
        for pat in _FORGET:
            m = re.match(pat, clause, flags=re.I)
            if m and len(m.group(1)) >= 3:
                found["forget"].append(_clean(clause[m.start(1):]))
                hit = True
                break
        if hit:
            continue
        for pat, polarity, pt in _RULE_PATTERNS:
            m = re.match(pat, clause, flags=re.I)
            if m:
                body = _clean(clause[m.start(1):])
                if len(body) >= MIN_LEN:
                    body = body[0].lower() + body[1:]
                    found["rules"].append((polarity, body.lower(), _rule_text(polarity, body, pt)))
                hit = True
                break
        if hit:
            continue
        best = None if re.match(r"(?:please )?(?:remember|lembr|keep|bear|guard)", clause, re.I) else slots.favourite(clause)
        if best is not None:
            if best[0]:
                found["facts"].append(best[0])
                found["untrue"] += best[:1] if lied else []
            else:
                found["denied"].append(best[1])
            continue
        for pat, template in _FACT_PATTERNS:
            m = re.match(pat, clause, flags=re.I)
            if m:
                groups = [_clean(clause[m.start(i):m.end(i)]) for i in range(1, (m.lastindex or 0) + 1)]
                if "like" in template and _NO_FACT.match(groups[0]) or "gosta" in template and _NO_FACT.match(groups[0]):
                    break
                if all(len(g) >= 2 for g in groups) and len(" ".join(groups)) >= 3:
                    if "hobbies" in template or "Passatempos" in template:
                        groups[0] = re.sub(r"(?i)\b(?:i (?:also )?(?:like|love|enjoy)|(?:eu )?(?:gosto de|adoro)) ", "", groups[0])
                    statement = template.format(*groups)
                    statement = statement[0].upper() + statement[1:]
                    found["facts"].append(statement.rstrip(".") + ".")
                    found["untrue"] += found["facts"][-1:] if lied else []
                break
    return found


def without_rules(text: str) -> str:
    """The message without its sentences that state a standing rule or ask to forget something ("always when I
    tell you … the same graph, do not draw …" is not a request to draw). Unchanged when it states none."""
    if not any(extract(text)[k] for k in ("rules", "forget")):
        return text
    sentences = _SENTENCE.split(text or "")
    kept = [s for s in sentences if not (lambda f: f["rules"] or f["forget"])(extract(s))]
    return text if len(kept) == len(sentences) else " ".join(s.strip() for s in kept).strip()


def _norm(text: str) -> str:
    return re.sub(r"[^\w ]+", "", " ".join((text or "").lower().split()))


def _rule_body(text: str) -> tuple[str, str]:
    low = _norm(text)
    for word, pol in (("never ", "never"), ("nunca ", "never"), ("always ", "always"), ("sempre ", "always")):
        if low.startswith(word):
            return pol, low[len(word):]
    return "", low


def learn(store, text: str, event_id: Optional[int] = None, *, link_only: bool = False) -> list[dict]:
    """Write what one user message teaches into the store. Returns the changes:
    [{"action": "added"|"replaced"|"forgot", "id", "kind", "text"}].

    ``link_only``: the message was learned already (before its reply): only link it, now recorded as
    ``event_id``, to what it taught. Nothing is added or forgotten a second time ("forget that ..." run twice
    could reject a second, different memory)."""
    found = extract(text)
    if not any(found.values()):
        return []
    sources = [event_id] if event_id else []
    current = store.memories(("accepted", "proposed"), 1000)
    known = {_norm(holds_now(m["text"])): m for m in current}
    changes: list[dict] = []
    for phrase in ([] if link_only else found["forget"]):
        for m in store.search_memories(phrase, ("accepted", "proposed"), 3):
            if _norm(phrase) in _norm(m["text"]) or len(_norm(phrase)) > 12:
                store.set_memory_status(int(m["id"]), "rejected")
                changes.append({"action": "forgot", "id": m["id"], "kind": m["kind"], "text": m["text"]})
                break
    def again(statement: str) -> bool:
        """Known already: the message is linked to it as one more source (learned before the reply, then
        recorded; or the same rule given in another conversation, so deleting one keeps it)."""
        old = known.get(_norm(statement))
        if old is not None and sources and old.get("id") is not None:
            store.add_sources(int(old["id"]), sources)
        return old is not None

    for polarity, body, statement in found["rules"]:
        if again(statement) or link_only:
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
        if again(statement) or link_only:
            continue
        untrue = statement in found["untrue"]
        old = _in_its_place(current, statement, untrue)
        kept = statement if not old or untrue else with_before(statement, _plainly(old[0]["text"]))      # (what was never so leaves no "before that")
        mid = store.add_memory(kept, "semantic", sources=sources, status="accepted", origin="auto", supersedes=int(old[0]["id"]) if old else None)
        for m in old[1:]:
            store.set_memory_status(int(m["id"]), "superseded")
        gone = {m["id"] for m in old}
        current = [m for m in current if m["id"] not in gone] + [{"id": mid, "kind": "semantic", "text": kept}]
        changes.append({"action": "replaced" if old else "added", "id": mid, "kind": "semantic", "text": statement, **({"old": holds_now(old[0]["text"])} if old else {})})
        known[_norm(statement)] = {"text": statement}
    for what in [] if link_only else found["denied"]:
        for m in _in_its_place(current, f"The user's favorite {what} is {what}.", True):
            store.set_memory_status(int(m["id"]), "rejected")
            changes.append({"action": "forgot", "id": m["id"], "kind": m["kind"], "text": holds_now(m["text"])})
    return changes


def keep(store, statement: str, kind: str = "semantic") -> tuple[int, bool]:
    """A fact or a rule the owner wrote down themself, in one of Arnold's notes: (its number, is it new?). It takes the place of what it answers anew."""
    current = [m for m in store.memories(("accepted",), 2000) if m["kind"] == kind]
    same = next((m for m in current if _norm(holds_now(m["text"])) == _norm(statement)), None)
    if same is not None:
        return int(same["id"]), False
    old = _in_its_place(current, statement, False)
    kept = with_before(statement, _plainly(old[0]["text"])) if old else statement
    return store.add_memory(kept, kind, status="accepted", origin="user", supersedes=int(old[0]["id"]) if old else None), True


def _in_its_place(current: list[dict], statement: str, untrue: bool) -> list[dict]:
    """The facts that answer the same question as ``statement``, where there is one answer (``slots``), the newest first."""
    place = slots.slot(statement)
    if place is None or place.many and not untrue:
        return []
    return [m for m in current if m["kind"] == "semantic" and place.same(slots.slot(holds_now(m["text"])))]


def _plainly(text: str) -> str:
    """An old favourite in one form: "The user likes lemons, they are my favorite froit." as "The user's favorite froit is lemons."."""
    place = slots.slot(holds_now(text))
    return f"The user's favorite {place.of} is {place.value}." if place is not None and place.kind == "favorite" and re.search(r"\b(?:my|minha|meu)\b", text, re.I) else text


_OF_MINE = re.compile(r"\b(?:my|mine|meu|minha|i (?:like|love|hate|prefer|live|work|am|have)|(?:eu )?(?:gosto|moro|trabalho|prefiro|tenho|sou))\b", re.I)


def nothing_saved(text: str) -> str:
    """For the reply to a message that takes something about its writer back, when no memory was changed by it: "got it" was said then, and
    the old one stayed (0.115)."""
    for clause in _clauses(text):
        rest, back = slots.took_back(clause)
        if back and _OF_MINE.search(rest or text):
            return ("[The user takes something back. Nothing in your lasting memory was changed by this message: if it is about them, say that you take it so in this "
                    "conversation and will go over it later, and never that it is saved.]")
    return ""


def saved_note(changes: list[dict]) -> str:
    """For the reply to the message that taught these changes: what was just saved or removed, so it neither
    says it cannot keep a rule it keeps nor promises to remember what was not saved."""
    saved = [c["text"] + (" (in place of what you remembered before)" if c.get("old") else "") for c in changes if c.get("action") in ("added", "replaced")]
    gone = [c["text"] for c in changes if c.get("action") == "forgot"]
    parts = []
    if saved:
        parts.append("Saved to your memory just now; it applies in every conversation from now on (the user can "
                     "review it on the Memory page): " + "; ".join(f"\u201c{t}\u201d" for t in saved) + ".")
    if gone:
        parts.append("Removed from your memory just now: " + "; ".join(f"\u201c{t}\u201d" for t in gone) + ".")
    if not parts:
        return ""
    end = " Confirm it in a few words; never say that you cannot keep it." if saved else " Confirm it in a few words."
    return "[" + " ".join(parts) + end + "]"


_STOP = frozenset("""the a an and or but for with from into onto near about above after before when where
which what who whom whose why how that this these those there here then than you your yours they them their
our ours his her its it's are was were has have had does did can could should would will shall may might must
just also very more most some any all each every one not now please tell give pick show let get got make need
want like user user's usuario usuário que para com uma por dos das nos nas sobre onde quando como mais
voce você seu sua meu minha""".split())
_ABOUT_ME = re.compile(
    r"\b(?:about me|who am i|what (?:do )?you (?:know|remember)|do you remember|remember (?:about )?me|my (?:name|"
    r"details|profile)|what (?:have )?you(?:'ve)? learned|sobre mim|o que (?:voc[eê] )?(?:sabe|lembra|aprendeu))\b",
    re.I)


def _stems(text: str) -> set[str]:
    """Rough word stems for matching a memory to a question ("lives"/"live"/"living", "mora"/"moro")."""
    out = set()
    for word in re.findall(r"[^\W\d_]{3,}", (text or "").lower()):
        if word in _STOP:
            continue
        for suffix in ("ing", "ed", "s"):
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                word = word[:-len(suffix)]
                break
        if word[-1] in "aeo" and len(word) > 3:
            word = word[:-1]
        out.add(word)
    return out


# A question's topic can need a fact it shares no word with ("what's the weather like?" needs the city): a few
# narrow bridges, each from words of a kind of question to words of a kind of fact. "local" alone ("a local
# model") and "tempo" alone ("quanto tempo", how long) are left out on purpose.
_BRIDGES = (
    # 0.110: "what do I do for a living?" shares no word with "drives line 12 during the day at work"
    (_WORK := re.compile(r"\b(?:for a living|my (?:job|work|profession|occupation|trade)|work (?:do i do|am i in)|where do i work|what do i work|do i work|meu (?:trabalho|emprego|of[i\u00ed]cio)|minha profiss[a\u00e3]o|"
                r"fa[c\u00e7]o da vida|(?:com o que|em que|onde|no que) (?:[e\u00e9] que )?eu trabalho|eu trabalho (?:com|em|no) (?:o )?qu[e\u00ea])\b", re.I),
     re.compile(r"\b(?:works? (?:as|at|for|in)|working as|at work|jobs?|profession|employ\w*|for a living|retired|trabalh\w*|emprego|profiss\w+|aposentad\w*)\b", re.I)),
    (re.compile(r"\b(?:weather|forecast|rain\w*|snow\w*|temperature|sunny|humid\w*|near me|nearby|around here|"
                r"time zone|timezone|what time|o tempo|tempo (?:hoje|amanh[a\u00e3]|agora)|clima|previs[a\u00e3]o|"
                r"chuv\w*|temperatura|perto de mim|aqui perto|fuso|que horas|"
                # what to wear depends on the weather there (0.40); "wear and tear" is not about clothes
                r"what (?:should|do|can) i wear|wear today|to wear|umbrella|jacket|coat|o que (?:eu )?(?:visto|vestir)|"
                r"guarda-chuva|casaco)\b", re.I),                                              # -> where the user lives
     re.compile(r"\b(?:lives?|living|lived|based in|moved|city|town|(?:is|comes?) from|mora|moro|morar|mudou|"
                r"cidade|natural de)\b", re.I)),
    (re.compile(r"\b(?:eat\w*|food|meal\w*|dinner|lunch|breakfast|recipe\w*|cook\w*|restaurant\w*|snack\w*|"
                r"comer|comida|refei\w+|jantar|almo\w+|receita\w*|cozinh\w*|restaurante\w*|lanche\w*)\b", re.I),
     re.compile(r"\b(?:vegetarian\w*|vegan\w*|allerg\w*|intoleran\w*|gluten|lactose|diet\w*|kosher|halal|eats?|"
                r"al\w*rgic\w*|alergia|intoler\w+|dieta|n[a\u00e3]o come)\b", re.I)),   # -> diet and allergies
    (_PRESENTS := re.compile(r"\b(?:gifts?|presents? for|anniversary|birthday|presente\w*|anivers[a\u00e1]rio\w*|lembrancinha)\b",
                re.I),                                                    # "present tense" is not a gift
     re.compile(r"\b(?:wife|husband|partner|sons?|daughters?|kids?|child|children|girlfriend|boyfriend|fianc\w*|"
                r"mother|father|mom|mum|dad|parents?|brothers?|sisters?|esposa|marido|filh[oa]s?|namorad[oa]|"
                r"noiv[oa]|m[a\u00e3]e|pai|irm[a\u00e3]o?s?|companheir[oa])\b", re.I)),   # -> the people close to them
    # 0.47: what to watch, hear or read needs the user's taste in it, which seldom shares its word ("a movie" /
    # "loves sci-fi films"); "book a table" and "read this file" are not about books
    (re.compile(r"\b(?:movies?|films?|cinema|tv shows?|tv series|series to (?:watch|binge)|(?:good|new) series|"
                r"sitcoms?|documentar(?:y|ies)|document[a\u00e1]rios?|anime|netflix|binge\w*|"
                r"what (?:should|can|could) (?:i|we) watch|something to watch|filmes?|s[e\u00e9]ries? (?:de tv|para "
                r"assistir|na netflix)|(?:uma|alguma|boa) s[e\u00e9]rie|assistir)\b", re.I),
     re.compile(r"\b(?:movies?|films?|cinema|shows?|series|sitcoms?|documentar\w+|anime|netflix|watch(?:es|ing)|"
                r"filmes?|s[e\u00e9]ries?|assist\w+)\b", re.I)),                       # -> what they like to watch
    (re.compile(r"\b(?:music|songs?|bands?|albums?|playlists?|singers?|concerts?|listen to (?:some|something|songs?)|m[u\u00fa]sicas?|"
                r"can[c\u00e7][o\u00f5]es|can[c\u00e7][a\u00e3]o|banda|[a\u00e1]lbu\w+|cantor\w*|ouvir|show de)\b", re.I),
     re.compile(r"\b(?:music\w*|songs?|bands?|albums?|singers?|concerts?|jazz|rock|pop|metal|classical|hip.hop|"
                r"rap|listens?|m[u\u00fa]sic\w*|banda|cantor\w*|ouve|samba|forr[o\u00f3]|mpb|sertanejo)\b", re.I)),
    (re.compile(r"\b(?:books?(?!\s+(?:a|an|the|me|us|my|our)\b)|novels?|something to read|"
                r"what (?:should|can|could) i read|livros?|romances?|leitura|o que (?:eu )?ler)\b", re.I),
     re.compile(r"\b(?:read(?:s|ing)?|books?|novels?|authors?|poetry|poems?|comics?|manga|ler|leitura|livros?|"
                r"romances?|poesia|quadrinhos)\b", re.I)),                                    # -> what they read
    # a pet's needs, a health question and work: the pet, the conditions, the job ("the cat command" is no
    # pet; "how do vaccines protect us?" is science, not the user's health)
    (re.compile(r"\b(?:pets?|(?:the|a|my|our) vet|veterin\w+|(?:my|our) (?:dogs?|cats?|pupp(?:y|ies)|kittens?)|"
                r"(?:meu|minha|meus|minhas|nosso|nossa) (?:cachorr[oa]s?|gat[oa]s?|c[a\u00e3]es|c[a\u00e3]o|pet)|"
                r"estima[c\u00e7][a\u00e3]o)\b", re.I),
     re.compile(r"\b(?:pets?|dogs?|cats?|pupp(?:y|ies)|kittens?|parrots?|hamsters?|rabbits?|turtles?|cachorr[oa]s?|"
                r"gat[oa]s?|c[a\u00e3]es|c[a\u00e3]o|papagaios?|coelhos?|estima[c\u00e7][a\u00e3]o)\b", re.I)),
    (re.compile(r"\b(?:painkillers?|medicines?|medications?|meds|pills?|doctors?|symptoms?|fever|headaches?|"
                r"migraines?|cough\w*|flu|sore throat|antibiotics?|antibi[o\u00f3]tic\w*|pharmac\w+|prescriptions?|"
                r"feel(?:ing)? (?:sick|ill)|"
                r"rem[e\u00e9]dios?|medicament\w*|m[e\u00e9]dic[oa]s?|sintomas?|doente|febre|dor de \w+|tosse|gripe|"
                r"farm[a\u00e1]cia)\b", re.I),
     re.compile(r"\b(?:allerg\w*|al\w*rgic\w*|alergia|asthma|asma|diabet\w*|pregnan\w*|gr[a\u00e1]vida|"
                r"hypertens\w*|hipertens\w*|blood pressure|press[a\u00e3]o alta|epilep\w*|medicat\w*|medicament\w*|"
                r"celiac|cel[i\u00ed]ac\w*|intoleran\w*|intoler\w+)\b", re.I)),                # -> health conditions
    (re.compile(r"\b(?:boss|bosses|co-?workers?|colleagues?|my (?:job|work|shift|office|career|salary)|at work|"
                r"after work|promotion|job interview|resign\w*|quit my job|chefe|colegas? de trabalho|"
                r"(?:meu|no) (?:trabalho|emprego|plant[a\u00e3]o)|carreira|promo[c\u00e7][a\u00e3]o|sal[a\u00e1]rio|"
                r"entrevista de emprego)\b", re.I),
     re.compile(r"\b(?:works? (?:as|at|for|in)|working (?:as|at|for)|jobs?|employ\w*|profession\w*|occupation|"
                r"careers?|trabalha\w*|emprego|profiss\w+|carreira)\b", re.I)),             # -> their work
)


# words that two remarks share by chance: "a good day at the office", "after a day at the desk"
EVERYDAY = frozenset("""day days night nights morning afternoon evening week weeks weekend month year hour minute moment today tomorrow yesterday tonight soon later early late work job home house place people person man woman
friend good great nice bad new big small little long start started finish finished buy bought sell get got make made bring brought put turn feel felt look looked lot bit part side end
noite manha tarde semana fim mes ano hora minuto hoje amanha ontem cedo trabalho casa lugar pessoa pessoas homem mulher amigo amiga bom boa ruim novo nova grande pequeno pequena vou vai fui comprei comprar cheguei chegou
comecei comecar terminei office shop street boss colleague coworker neighbour neighbor cousin escritorio loja rua chefe colega vizinho vizinha primo prima""".split())
_SAYS_LITTLE = frozenset("again now still today usually really ever live called name know tell remember novo ainda hoje sempre chamad nom sabe lembr use used work works working write line lines two".split())
# somebody of the owner's life who does not live with them: what is theirs is not the owner's ("works as a welder", the neighbour)
_OTHERS = re.compile(r"^(?:the user(?:'s|\u2019s)|my|meu|minha|[oa] (?:\w+ )?(?:do|da) usu[a\u00e1]ri[oa])? ?(?:[\w-]+ ){0,2}?(?:colleague|co-?worker|cousin|neighbou?r|friend|uncle|aunt|climbing partner|teacher|landlord|landlady|godson|goddaughter|boss|sister|brother|"
                     r"nephew|niece|grand\w+|mother|father|colega|prim[oa]|vizinh[oa]|amig[oa]|ti[oa]|professora?|chefe|irm[a\u00e3]o?|sobrinh[oa]|av[o\u00f3\u00f4]|m[a\u00e3]e|pai)\b", re.I)
# does the question speak of somebody but the owner? If not, what is so of others is no answer to it, whatever word they have in common
_SOMEBODY = re.compile(r"(?i)\b(?:who|whose|whom|quem|any(?:one|body)|some(?:one|body)|algu[e\u00e9]m|people|friends?|family|fam[i\u00ed]lia|parents|pais|m[uo]m|mum|dad|wife|husband|partner|esposa|marido|filh[oa]s?|son|daughter|kids|children|"
                       r"colleagues?|co-?workers?|cousins?|neighbou?rs?|uncles?|aunts?|teachers?|landlord|landlady|godson|goddaughter|boss|sisters?|brothers?|nephews?|nieces?|grand\w+|mother|father|"
                       r"colegas?|prim[oa]s?|vizinh[oa]s?|amig[oa]s?|ti[oa]s?|professor\w*|chefe|irm[a\u00e3]\w*|sobrinh[oa]s?|av[o\u00f3\u00f4]s?|m[a\u00e3]e|pai|he|she|they|his|her|their|ele|ela|eles|elas|dele|dela)\b")
_THE_ONE = re.compile(r"\b(?:the|this|that|[oa]s?|n[oa]s?|d[oa]s?|pr[oa]s?) ([^\W\d_]{3,})", re.I)      # "when do the tomatoes get water?": the owner's
_A_NAME = re.compile(r"(?<![.!?] )(?<!^)\b[A-Z\u00c0-\u00dc][\w'-]+")
ROOM, ALL_ROOM = 1200, 3000      # letters of facts: for a question about the owner, for one about everything that is known


def _shared(facts: list[str], asked: str) -> tuple[list[set], set]:
    """(for every fact the words it has in common with the question that say something, all such words of the question). A word says nothing when everybody
    uses it, or when it stands in many facts: with four hundred of them "works" is in forty."""
    plain = {s for w in EVERYDAY for s in _stems(w)} | _SAYS_LITTLE
    words = {w for w in _stems(asked) if w not in plain}
    each = [_stems(f) & words for f in facts]
    often = {w for w in words if sum(w in e for e in each) > max(4, len(facts) // 10)}
    return [e - often for e in each], words


def _that_fit(facts: list[str], worth: dict[str, float], room: int) -> list[str]:
    """The best of them that fit into so many letters, in the order they are kept in."""
    out = set()
    for fact in sorted(worth, key=lambda f: -worth[f]):
        if len(fact) > room:
            break
        room -= len(fact)
        out.add(fact)
    return [f for f in facts if f in out]


def means_theirs(text: str) -> bool:
    """May its answer lie in what the owner told? They speak of themself, or of one certain thing ("when do the tomatoes get water?"). "What is oak used
    for?" is about any oak."""
    return meant.first_person(text) or _THE_ONE.search(text) is not None


def relevant_facts(facts: list[str], asked: str, near: Optional[dict[str, float]] = None) -> list[str]:
    """The facts a message needs, by one rule for every place that asks (0.108; there were two, and the older one took any word in common for a reason:
    "a good name for a parrot" brought the boat that was named). ``near``: how near each is in meaning, from the search by meaning, when it runs.

    all                 the question is about everything that is known, or there is none (the greeting)
    none                a remark: whether something belongs to it is decided in ``past/turn.py``, with the words it was told in
    by topic            ``_BRIDGES``: the weather needs the city. What is the owner's or their family's, not the neighbour's
    by words, meaning   a question about the owner, or about something that is theirs ("the boat")
    the nearest ones    asked how things are in the owner's life: the best first, until ``ROOM`` is full. Until 0.107 all facts were given while they
                        had 1,800 letters together, and none beyond that: the more was known, the less was found
    """
    if not asked.strip() or _ABOUT_ME.search(asked) or wants_memory_visual(asked):
        return _that_fit(facts, {f: -i - (1e6 if _OTHERS.match(f) else 0.0) for i, f in enumerate(facts)}, ALL_ROOM)      # the owner first, then those around them
    if meant.just_says(asked) or meant.only_tells(asked):
        return []
    near, own, first = near or {}, meant.about_owner(asked), meant.first_person(asked)
    topics = [(topic, kind) for topic, kind in _BRIDGES if topic.search(asked)]
    bridged = {f for f in facts for topic, kind in topics if kind.search(f) and (topic is _PRESENTS or not _OTHERS.match(f))}
    each, words = _shared(facts, asked)
    names = {w for n in _A_NAME.findall(asked) for w in _stems(n)}
    theirs = {s for w in _THE_ONE.findall(asked) for s in _stems(w)} & words
    bar = 0.70 if own else 0.73 if first else 0.78
    alone = own and not names and _SOMEBODY.search(asked) is None      # "what do I do for a living?": the uncle who lives in Graz is no answer
    found, last = {}, min(near.values(), default=0.0)      # (only the nearest ones have a number: the others are at most as near as the last of them)
    for fact, common in zip(facts, each):
        score = max(near.get(fact, last), bar if fact in bridged else 0.0)
        by_words = common if first else common & (names | theirs) or (common if len(common) > 1 else set())
        if fact in bridged or by_words or score >= bar and (first or theirs):
            found[fact] = score + (0.2 if fact in bridged else 0.0) + (-0.3 if alone and _OTHERS.match(fact) else 0.1 * len(common) if common else -0.1 if _OTHERS.match(fact) else 0.0)
    if own and not (bridged and not _WORK.search(asked)) and not words <= {w for f in found if not (alone and _OTHERS.match(f)) for w in _stems(f)}:      # "do I have hobbies?" shares no word with "likes chess"
        for i, fact in enumerate(facts):
            found.setdefault(fact, near.get(fact, last) - (0.3 if alone else 0.1) * bool(_OTHERS.match(fact)) - i * 1e-6)
    return _that_fit(facts, found, ROOM)


def standing_rules(store, limit: int = 40) -> list[str]:
    """The accepted standing rules ("never use emojis"), for every part of Arnold that writes to the user."""
    try:
        return [m["text"] for m in store.memories(("accepted",), 300) if m["kind"] == "procedural"][:limit]
    except Exception:  # noqa: BLE001 - a closed store adds nothing
        return []


def recall(store, limit: int = 40, asked: str = "", near: Optional[dict[str, float]] = None, before: Iterable[str] = ()) -> tuple[list, list]:
    """(standing rules, facts) a reply is given: every rule (they apply to every reply), and the facts the question
    needs (``relevant_facts``; all when ``asked`` is empty). What is given counts as used (the brain keeps what is
    used); the Overview's Hippocampus shows it (the live route). ``before``: earlier messages the new one goes on from."""
    try:
        mems = store.memories(("accepted",), 2000)
    except Exception:  # noqa: BLE001 - a closed store adds nothing
        return [], []
    rules = [m["text"] for m in mems if m["kind"] == "procedural"][:limit]
    known = [m["text"] for m in mems if m["kind"] == "semantic"]
    facts = relevant_facts(known, asked, near)
    facts = list(dict.fromkeys([*facts, *(f for b in before for f in relevant_facts(known, b))]))[:limit]
    given = set(rules) | set(facts)
    try:
        store.mark_used(memories=[m["id"] for m in mems if m["text"] in given and m.get("id") is not None])
    except Exception:  # noqa: BLE001 - a store without use counts still gives its memories
        pass
    return rules, facts


def _told_on(store, memory: dict) -> str:
    events = [store.exchange(e) for e in (store.memory(memory["id"]) or {}).get("sources") or []]
    return max((e["ts"] for e in events if e), default="") or memory.get("created", "")


def with_age(store, facts: list) -> list:
    """The facts as the model gets them: with the day they were told where it matters (``clock.dated``)."""
    try:
        known = {m["text"]: m for m in store.memories(("accepted",), 2000)}
        told = {f: _told_on(store, known[f]) for f in facts if f in known}      # (a chat is read hours or weeks after it: "yesterday" counts from the chat)
    except Exception:  # noqa: BLE001 - a closed store: the facts as they are
        return list(facts)
    return [clock.dated(f, told[f]) if told.get(f) else f for f in facts]


def prompt_section(store, limit: int = 40, asked: str = "") -> str:
    """The accepted memories for the system prompt (``recall``, then ``section``)."""
    return section(*recall(store, limit, asked))


def section(rules: list, facts: list) -> str:
    """The prompt's memory section for these rules and facts ("" for none)."""
    parts = []
    if rules:
        parts.append("Standing rules the user gave you (follow them in every reply unless they would break a "
                     "safety rule):\n" + "\n".join(f"- {r}" for r in rules))
    if facts:
        parts.append("What you remember about the user (from earlier conversations; the user can review and "
                     "forget these on the Memory page):\n" + "\n".join(f"- {f}" for f in facts))
    return "\n\n".join(parts)


# -- the memory, drawn ----------------------------------------------------------------------------------------
_MEMORY_VISUAL = re.compile(
    r"\b(?:show|draw|display|visuali[sz]e|map|mostre|mostra|desenhe)\b[^.?!]{0,30}?"
    r"\b(?:(?:your|the) memor(?:y|ies)|what you (?:remember|know about me|have learned|learned)|"
    r"your (?:standing )?rules|your skills|(?:sua|tua) mem[oó]ria|o que voc[eê] (?:lembra|sabe sobre mim|aprendeu)|"
    r"suas regras)", re.I)
MAX_DRAWN = 17                     # a graph holds 20 nodes: the centre, two branches, 17 memories


def wants_memory_visual(text: str) -> bool:
    """"show me what you remember", "draw your memory", "mostre o que você aprendeu"."""
    return bool(_MEMORY_VISUAL.search(text or ""))


def _label(text: str) -> str:
    text = " ".join(str(text).split())
    short = re.sub(r"^(?:the user(?:'s|\u2019s)?|o usu[aá]rio|a usu[aá]ria)\s+", "", text, flags=re.I)
    text = short[:1].upper() + short[1:] if short else text          # "The user lives in Lisbon." -> "Lives in…"
    return text if len(text) <= 30 else text[:29].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"


def memory_visual(store, portuguese: bool = False) -> dict:
    """The accepted memories as a graph for the stage (no model): facts and standing rules (the skills the user
    gave with "always…" / "never…"), each selectable for its full text."""
    try:
        mems = store.memories(("accepted",), 300)
    except Exception:  # noqa: BLE001 - a closed store draws as empty
        mems = []
    rules = [m for m in mems if m["kind"] == "procedural"]
    facts = [m for m in mems if m["kind"] == "semantic"]
    pt = portuguese
    title = "A memória do Arnold" if pt else "Arnold's memory"
    nodes = [{"id": "m", "label": title, "detail": (
        "O que o Arnold aprendeu nas conversas. Revise ou esqueça cada item na página Memória." if pt else
        "What Arnold has learned as you talk. Review or forget any of it on the Memory page.")}]
    edges = []
    if not rules and not facts:
        nodes.append({"id": "none", "label": "Nada aprendido ainda" if pt else "Nothing learned yet", "detail": (
            "Diga fatos (\u201cmoro em…\u201d) ou regras (\u201csempre…\u201d, \u201cnunca…\u201d) e eles aparecem aqui."
            if pt else "Tell me facts (\u201cI live in…\u201d) or rules (\u201calways…\u201d, \u201cnever…\u201d) "
            "and they appear here.")})
        edges.append({"source": "m", "target": "none"})
    n_rules = min(len(rules), max(MAX_DRAWN - len(facts), MAX_DRAWN // 2))
    n_facts = min(len(facts), MAX_DRAWN - n_rules)
    for hub, label, items, count in (
            ("facts", "O que eu lembro" if pt else "What I remember", facts, n_facts),
            ("rules", "Regras permanentes" if pt else "Standing rules (skills)", rules, n_rules)):
        if not items:
            continue
        more = len(items) - count
        nodes.append({"id": hub, "label": label, "group": label[:24], "detail": (
            f"{len(items)} {'itens' if pt else 'items'}" + (
                f"; {more} {'não mostrados aqui' if pt else 'not drawn here'}" if more else "") + ".")})
        edges.append({"source": "m", "target": hub})
        for i, m in enumerate(items[:count]):
            nid = f"{hub[0]}{i}"
            nodes.append({"id": nid, "label": _label(m["text"]), "detail": str(m["text"])[:200],
                          "group": label[:24]})
            edges.append({"source": hub, "target": nid})
    summary = (f"{len(facts)} fatos e {len(rules)} regras aprendidos nas conversas. Selecione um para ver o texto."
               if pt else f"{len(facts)} facts and {len(rules)} standing rules learned as you talk. Select one "
               "for its full text.")
    return {"version": 1, "kind": "graph", "title": title, "summary": summary, "layout": "radial",
            "nodes": nodes, "edges": edges}
