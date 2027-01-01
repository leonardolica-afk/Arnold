"""The vault in a turn of the chat (``chat.py`` asks here): who may read it, what a turn is given, and what the owner can ask of
it in plain words without any model ("add to my notes: ...", "anota aí: ...", "what is outdated in my notes?")."""
from __future__ import annotations

import logging
import re
from typing import Optional

from . import gate, recall, scribe
from .files import VaultError
from .recall import Passage

log = logging.getLogger(__name__)
_T = re.I | re.S
_NOTE = r"(?:the |a |my |a |minha )?(?:note|nota)"
_ADD = [re.compile(p, _T) for p in (
    r"^(?:please |arnold,? )*(?:add|write|put|save|note)(?: (?:this|that|it))? (?:down )?(?:to|in|into) (?:my |the )?(?:notes|knowledge(?: vault| base)?)\s*(?:that\s+|[:,]\s*)(?P<text>.{4,})$",
    rf"^(?:please |arnold,? )*(?:add|write|put|save)(?: this| that)? (?:to|in|into) {_NOTE} [\"“]?(?P<note>[^\"”:\n]{{2,80}}?)[\"”]?\s*:\s*(?P<text>.{{4,}})$",
    r"^(?:please |arnold,? )*(?:note down(?: that|\s*:)|note\s*:)\s*(?P<text>.{4,})$",
    r"^(?:please |arnold,? |(?:can|could|would) you )*(?:(?:make|take|write|create|leave|keep|add|save)(?: me| down)? (?:an? )?(?:quick |short |new )?note(?: (?:for me|to (?:self|myself)))?\s*(?:that\s+|saying\s+(?:that\s+)?|:\s*)"
    r"|notes? to (?:self|myself)\s*[:,\u2013-]?\s*(?:that\s+)?)(?P<text>.{4,}?)\s*\??$",
    r"^(?:por favor,? |arnold,? |(?:voc[eê] )?(?:pode|poderia|consegue) )*(?:cri[ae]r?|faz(?:er)?|fa[cç]a|escrev[ae]r?|deix[ae]r?|salv[ae]r?)(?: (?:pra|para) mim)? uma (?:nova )?nota\s*(?:dizendo |falando |avisando |lembrando )?(?:de )?(?:que\s+|:\s*)(?P<text>.{4,}?)\s*\??$",
    rf"^(?:por favor,? |arnold,? )*(?:anota|anote|escreva|adicione|adiciona|coloque|coloca|salve|salva)(?: isso| a[ií])? (?:na|em) (?:{_NOTE}) [\"“]?(?P<note>[^\"”:\n]{{2,80}}?)[\"”]?\s*:\s*(?P<text>.{{4,}})$",
    r"^(?:por favor,? |arnold,? )*(?:(?:anota|anote)(?: isso| a[ií])?(?: (?:nas|em|às?) (?:minhas )?notas)?|(?:escreva|adicione|adiciona|coloque|coloca|salve|salva)(?: isso)? (?:nas|em|às?) (?:minhas )?notas)\s*(?:que\s+|[:,]\s*)(?P<text>.{4,})$")]
_MAKE = [re.compile(p, _T) for p in (
    r"^(?:please |arnold,? )*(?:create|make|start|open)(?: me)? a (?:new )?note (?:called|named|titled|about) [\"“]?(?P<note>[^\"”:\n]{2,80}?)[\"”]?(?:\s*:\s*(?P<text>.+))?[.!]?$",
    r"^(?:por favor,? |arnold,? )*(?:crie|cria|fa[cç]a|faz|abra|abre) uma (?:nova )?nota (?:chamada|sobre|com o nome) [\"“]?(?P<note>[^\"”:\n]{2,80}?)[\"”]?(?:\s*:\s*(?P<text>.+))?[.!]?$")]
OWN = "What the user tells you about themself is kept by the program, in notes of your own (folder \u201cArnold\u201d in the Library), without their asking; they can correct a line there."
HANDS_OFF = ("You can keep notes for the user, but not from inside a reply: never say that you wrote one. When something is worth keeping, tell them to say \u201cnote this\u201d or "
             "\u201ccreate me a note about \u2026\u201d; then the note is made from this conversation. \u201cAdd to my notes: \u2026\u201d writes their own words.")
_GOES_ON = re.compile(r"^(?:and|but|so|or|why|how come|what about|e|mas|ent[aã]o|ou|por ?qu[eê]|que tal)\b|\b(?:it|that|this|them|those|these|isso|isto|dele|dela|deles|nele|nela)\b", re.I)
_REVIEW = re.compile(r"\b(?:(?:review|check|clean up|tidy) (?:up )?my notes|what(?:'s| is) (?:outdated|missing|open|wrong|contradictory) in my notes|(?:contradictions?|open questions) in my notes|"
                     r"(?:revise|revisa|confira|verifique) (?:as )?minhas notas|o que (?:est[aá]|t[aá]) (?:desatualizado|faltando|errado|aberto) n?as minhas notas)\b", re.I)


def may_read(services, reader: str, kind: str) -> bool:
    """``reader``: "core" | "cortex". ``kind``: "local", or an API: that one only when both the profile and the notes are shared."""
    vault, cfg = getattr(services, "knowledge", None), services.config
    if vault is None or not vault.ready or not cfg.get(f"knowledge.{reader}", True):
        return False
    return kind == "local" or bool(cfg.get("privacy.share_profile_with_api")) and bool(cfg.get("knowledge.share_with_api", False))


def passages(services, asked: str, messages: list[dict], tight: bool = False, near: bool = True) -> list[Passage]:
    """What this turn is given: by its subject, with the message before when it only goes on ("and in Blender?"), or the sources
    of the last reply when the owner asks for them."""
    index = services.knowledge.index
    if index is None or not asked.strip():
        return []
    room = recall.TIGHT_ROOM if tight else recall.CORE_ROOM
    if recall.asks_source(asked):
        last = next((m for m in reversed(messages) if m.get("role") == "assistant"), {})
        return recall.again(index, last.get("knowledge") or [], room)
    name = getattr(getattr(services, "brain", None), "name", "") or "Arnold"
    found = recall.find(index, asked, room, name)
    if not found and len(asked.split()) <= 9 and _GOES_ON.search(asked):
        before = next((str(m.get("content") or "") for m in reversed(messages) if m.get("role") == "user" and m.get("content") != asked), "")
        found = recall.find(index, f"{before} {asked}", room, name) if before else []
    finder = getattr(services, "meaning", None)
    if near and finder is not None and len(found) < 3 and not recall.asks_portrait(asked):
        there = {(p.path, p.heading) for p in found}     # the same in other words: "what do I do for a living?", "I am a carpenter"
        found = [*found, *(p for p in recall.at(index, [n.ref for n in finder.about(asked, ("note",))], recall.TIGHT_ROOM) if (p.path, p.heading) not in there)]
    return found


def guide(services, tight: bool = False) -> str:
    """The owner's note on how to work with them, for every prompt."""
    index = services.knowledge.index
    chosen = str(services.config.get("knowledge.always", "") or "")
    if index is None or not index.notes:
        return ""
    how = recall.guide_for(recall.guide(index, chosen, recall.GUIDE_TIGHT if tight else recall.GUIDE_ROOM))
    return f"{how}\n{OWN + ' ' if services.config.get('knowledge.own', True) else ''}{HANDS_OFF}".strip()


def for_prompt(services, kind: str, asked: str, messages: list[dict], tight: bool = False) -> tuple[str, str, list[Passage]]:
    """(the guide, the passages in words, the passages) for the model that answers. Never stops a turn."""
    if not may_read(services, "core", kind):
        return "", "", []
    try:
        found = passages(services, asked, messages, tight)
        return guide(services, tight), recall.for_core(found), found
    except Exception:  # noqa: BLE001 - the vault closed or its database is unreadable: the turn goes on without it
        log.exception("the notes could not be read for a turn")
        return "", "", []


def for_drawing(services, kind: str, drawn: str, messages: list[dict]) -> tuple[str, list[Passage]]:
    """(the words, the passages) a drawing may be made of. ``drawn``: what is drawn, which is not always the message ("you didn't
    draw it" draws what was asked before): its own notes belong to it, not those the message brought."""
    if not may_read(services, "core", kind):
        return "", []
    try:
        found = passages(services, drawn, messages, near=False)
    except Exception:  # noqa: BLE001 - as above: it is drawn without them
        log.exception("the notes could not be read for a drawing")
        found = []
    found = [p for p in found if p.of != "mention"]
    return recall.for_drawing(found), found


def for_take(services, asked: str, messages: list[dict], given: list[Passage]) -> str:
    """A few lines for the small model's first take, when it may read the notes (it always runs on this computer)."""
    if not may_read(services, "cortex", "local"):
        return ""
    try:
        return recall.for_cortex(given or passages(services, asked, messages, True))
    except Exception:  # noqa: BLE001
        log.exception("the notes could not be read for a first take")
        return ""


def wish(services, text: str) -> Optional[str]:
    """What a note is to be about when the message orders one from the conversation ("" = what was just said), else None."""
    vault = getattr(services, "knowledge", None)
    return scribe.wish(text) if vault is not None and vault.ready else None


# -- asked of the vault itself -----------------------------------------------------------------------------------------
def command(services, text: str, portuguese: bool, source: str = "") -> Optional[tuple[str, list[dict]]]:
    """(the reply, the notes it is about) when the message is an order about the notes, else None. No model is asked."""
    vault, text = getattr(services, "knowledge", None), (text or "").strip()
    if vault is None or not vault.ready or len(text) > 6000:
        return None
    say = (lambda en, pt: pt if portuguese else en)
    for pattern in _MAKE:
        m = pattern.match(text)
        if m:
            return _make(vault, m.group("note").strip(" ."), (m.group("text") or "").strip(), say, source)
    for pattern in _ADD:
        m = pattern.match(text)
        if m:
            return _add(vault, m.group("text").strip(), (m.groupdict().get("note") or "").strip(), say, source)
    if _REVIEW.search(text) and len(text) < 160:
        return _review(vault, say)
    return None


def add(services, words: str, portuguese: bool, source: str = "") -> Optional[tuple[str, list[dict]]]:
    """The owner's own words into the notes, when the order for it was understood elsewhere (``core/orders.py``)."""
    vault = getattr(services, "knowledge", None)
    return _add(vault, words, "", lambda en, pt: pt if portuguese else en, source) if vault is not None and vault.ready else None


def ref(vault, path: str) -> list[dict]:
    """Where a note stands, for the line under a reply."""
    note = vault.note(path)
    return [{"path": path, "name": note.name, "heading": "", "sure": note.confidence, "updated": note.updated, "stale": note.stale()}] if note is not None else []


def _make(vault, name: str, text: str, say, source: str) -> tuple[str, list[dict]]:
    there = vault.index.resolve(name)
    if there:
        return say(f"There's already a note called \u201c{vault.note(there).name}\u201d. I left it alone.", f"J\u00e1 existe uma nota chamada \u201c{vault.note(there).name}\u201d. N\u00e3o mexi nela."), ref(vault, there)
    if gate.sensitive(f"{name} {text}") == gate.REFUSED:
        return _refused(say), []
    try:
        path = vault.create(name)
        if text:
            old = vault.read(path)
            vault.write(path, old.text.rstrip("\n") + f"\n\n{text}\n", old.digest)
        vault.log_write({"note": path, "line": text[:300], "how": gate.WRITTEN, "source": source})
    except VaultError as exc:
        return str(exc), []
    return say(f"Done: there's a new note, \u201c{name}\u201d.", f"Pronto: criei a nota \u201c{name}\u201d."), ref(vault, path)


def _refused(say) -> str:
    return say("I'd rather not write that into a plain note: it looks like a password, a document or an account number. The Vault page keeps such things encrypted.",
               "Prefiro n\u00e3o escrever isso numa nota comum: parece senha, documento ou n\u00famero de conta. A p\u00e1gina Vault guarda essas coisas criptografadas.")


def _add(vault, text: str, name: str, say, source: str) -> tuple[str, list[dict]]:
    target = vault.index.resolve(name) if name else ""
    if name and not target:
        hit = next(iter(vault.search(f'title:"{name}"', 1)), None)
        target = hit.path if hit else ""
        if not target:
            return say(f"I found no note called \u201c{name}\u201d. Say \u201ccreate a note called {name}: \u2026\u201d and I'll make it.",
                       f"N\u00e3o achei a nota \u201c{name}\u201d. Diga \u201ccrie uma nota chamada {name}: \u2026\u201d e eu a crio."), []
    found = gate.judge(vault.index, text, gate.WRITTEN, target)
    if found.verdict == gate.REFUSED:
        return _refused(say), []
    if found.verdict == gate.KNOWN:
        return say(f"That's already in \u201c{_name(found.path)}\u201d: {gate.plain(found.similar[0][1])}", f"Isso j\u00e1 est\u00e1 em \u201c{_name(found.path)}\u201d: {gate.plain(found.similar[0][1])}"), ref(vault, found.path)
    if found.verdict == gate.AGAINST:
        vault.propose(found, gate.WRITTEN, source)
        other = gate.plain(found.similar[0][1])
        return say(f"Hold on: \u201c{_name(found.similar[0][0])}\u201d says \u201c{other}\u201d. I wrote nothing; both wait for you under Knowledge, Review.",
                   f"Espera: \u201c{_name(found.similar[0][0])}\u201d diz \u201c{other}\u201d. N\u00e3o escrevi nada; os dois esperam voc\u00ea em Knowledge, Review."), ref(vault, found.similar[0][0])
    try:                                                              # new, or private and dictated: that is the owner's word
        path = vault.note_down(found.text, found.path, gate.WRITTEN, source)
    except VaultError as exc:
        return str(exc), []
    return say(f"Noted in \u201c{_name(path)}\u201d.", f"Anotado em \u201c{_name(path)}\u201d."), ref(vault, path)


def _name(path: str) -> str:
    return path.rsplit("/", 1)[-1].removesuffix(".md")


def _review(vault, say) -> tuple[str, list[dict]]:
    from .review import KINDS, review

    found = review(vault.index)
    waiting = len(vault.proposals())
    if not found and not waiting:
        return say("Your notes look fine: nothing outdated, open or contradictory.", "Suas notas est\u00e3o em ordem: nada desatualizado, aberto ou contradit\u00f3rio."), []
    pt = {"against": "afirma\u00e7\u00f5es que discordam", "open": "perguntas em aberto", "stale": "talvez desatualizadas", "missing": "links sem nota", "twice": "ditas duas vezes", "alone": "sem liga\u00e7\u00f5es", "broken": "propriedades ileg\u00edveis"}
    rows, refs = [], []
    for kind in KINDS:
        mine = [f for f in found if f.kind == kind]
        if mine:
            rows.append(f"- **{say(KINDS[kind], pt[kind].capitalize())}: {len(mine)}.** " + "; ".join(f"{_name(f.path)}: {f.words[:90]}" for f in mine[:2]))
            refs += [r for f in mine[:2] for r in ref(vault, f.path) if r not in refs]
    if waiting:
        rows.append(say(f"- **Waiting for your word: {waiting}.**", f"- **Esperando voc\u00ea: {waiting}.**"))
    return say("Here's what deserves a look:\n", "Isto merece uma olhada:\n") + "\n".join(rows) + say("\n\nAll of it is under Knowledge, Review.", "\n\nTudo est\u00e1 em Knowledge, Review."), refs[:6]
