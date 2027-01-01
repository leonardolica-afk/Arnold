"""What a model is told in a turn: the system prompt, and what stands beside the message.

``system`` is who Arnold is, the day, the project, how the owner likes to be helped, what it remembers and what its notes and its own
record say. ``beside`` is what only this message needs: what was just learned from it, how long it has been, what Arnold can do.
The chat (``chat.ChatSession``) asks for both before a request; nothing here sends anything.
"""
from __future__ import annotations

import logging
import re

from .core import abilities, about, clock, learn, websearch
from .core.projects import project_prompt
from .core.vault import vault_prompt
from .knowledge import turn as knowledge_turn
from .past import turn as past_turn
from .record import turn as self_turn
from .visual.data import looks_portuguese

log = logging.getLogger(__name__)


def system(chat, local: bool = False, asked: str = "", context_tokens: int = 8192, greeting: bool = False, **kwargs) -> str:
    # today's date in every prompt, the minute only when asked (0.43: Arnold guessed the date)
    s = chat.s
    parts = [s.brain.system_prompt(**kwargs), clock.now_line(asked), project_prompt(chat.project)]
    here = local or greeting                       # (only a local model is asked for a greeting)
    guide, notes, chat._knew = knowledge_turn.for_prompt(s, "local" if here else "api", asked, chat.conversation.messages, tight(chat, here, context_tokens))
    parts.append(guide)
    if kwargs.get("include_private") and chat.memory is not None and s.config.get("memory.recall", True):
        rules, facts = chat._recall = facts_for(chat, asked)     # the same gate as the profile
        portuguese = looks_portuguese(asked)
        parts.append(learn.section(rules, [clock.week_in(f, portuguese) for f in learn.with_age(chat.memory, facts)]))
    parts.append(notes)
    subject = (chat._subject or (asked if about.about_me(asked) else "")) if asked else ""
    library = chat._library("core")
    if subject and library is not None:
        # "what version are you?", "why?" after it: the entries of Arnold's own record the question is about
        parts.append(self_turn.for_core(subject, library, chat._lived(), context_tokens, chat._speed() if local else None))
    elif subject:
        parts.append(about.details(subject, lived=chat._lived()))
    if chat._turn_search_mode() == "auto":
        parts.append(websearch.MODEL_HINT)
    if local:
        parts.append(vault_section(s))
    return "\n\n".join(p for p in parts if p)


def facts_for(chat, asked: str) -> tuple[list, list]:
    """(the standing rules, the learned facts) this message is given."""
    # "and next weekend?" keeps the facts the plan before it needed; a message that stands by itself does not get those of the last one
    recent = [str(m.get("content") or "") for m in chat.conversation.messages if m.get("role") == "user" and m.get("content") != asked]
    goes_on = len(asked.split()) <= 9 and knowledge_turn._GOES_ON.search(asked) is not None
    return learn.recall(chat.memory, asked=asked, near=past_turn.facts_near(chat, asked), before=recent[-2:] if goes_on else ())


def tight(chat, here: bool, context_tokens: int) -> bool:
    """Every word read costs time: a small window, or a model on this computer that is slow."""
    return context_tokens < 6000 or here and (chat._speed() or 99.0) < 6.0


def vault_section(services) -> str:
    """The unlocked vault, for local models only and only when the user allowed it."""
    vault = getattr(services, "vault", None)
    if vault is None or not vault.unlocked or not services.config.get("vault.share_with_local", False):
        return ""
    try:
        return vault_prompt(vault.profile_lines())
    except Exception:  # noqa: BLE001 - locked in between: simply nothing
        return ""


# "why didn't you say that from the beginning?": the model knows nothing of how its replies were made, and told a story of pages it had opened (2027-01-01)
_HOW_SO = re.compile(r"\b(?:why|how come|what made you)\b.{0,60}\b(?:answer\w*|repl(?:y|ies|ied)|respon\w+|said|say|told|tell|slow|long|first|beginning|before|earlier|wrong|guess\w*|know)\b|"
                     r"\bpor ?qu[e\u00ea]\b.{0,60}\b(?:respo\w+|disse|falou|contou|demor\w+|lent[oa]|antes|come[c\u00e7]o|errad[oa]|palpite|sabia)\b", re.I)
_TO_YOU = re.compile(r"\b(?:did(?:n'?t| not)?|do(?:n'?t| not)?|were|was|could(?:n'?t| not)?|have(?:n'?t| not)?) (?:you|that|it|this)\b|\bvoc[e\u00ea]\b|\byour (?:\w+ )?(?:answer|reply|response|guess)\b", re.I)


def came_about(messages: list[dict], text: str) -> str:
    """How the last replies were made, as the app knows it, when the message asks why one was late, wrong or different; "" else."""
    text = (text or "").replace("\u2019", "'")
    if len(text.split()) > 24 or not (_HOW_SO.search(text) and _TO_YOU.search(text)):
        return ""
    lines, asked = [], ""
    for m in messages:
        if m.get("role") == "user":
            asked = " ".join(str(m.get("content") or "").split())[:90]
        elif m.get("role") == "assistant" and m.get("content") and asked and asked != " ".join(text.split())[:90]:
            route = m.get("route") or {}
            if m.get("backend") == "Arnold (local)":
                how = "answered at once by a rule of the app, from words and pictures that were ready; no model wrote it"
            elif m.get("by") == "cortex" or route.get("by") == "cortex":
                how = "answered by the small model alone"
            else:
                how = "written by the big model" + (", with the entries of your own record in front of it" if route.get("record") else ", without your own record, because the message was not recognized as one about you" if "record" in route else "")
                how += f"; the first word came after {route['first_word_s']:.0f} s" if route.get("first_word_s") else ""
                how += "; before it the small model had said a guess" if m.get("opener") else ""
            lines.append(f'- "{asked}": {how}')
    if not lines:
        return ""
    return ("[From the app, in case they ask why a reply came as it did. This is all that is known about how the last replies were made:\n" + "\n".join(lines[-3:])
            + "\nAnswer with these facts only, in one to three plain sentences, without a comparison or a story. A reply that came at once did come from the beginning: say so if that is the one they mean. "
              "Take the blame where it is due. Do not invent another cause, and promise no repair.]")


def beside(chat, text: str, doing: set) -> tuple[str, str]:
    """(what this message needs beside it, how long the pause before it was). ``doing``: abilities the turn uses already. What was
    said in earlier conversations stands here and not in the system prompt: a local server keeps what it has read of that."""
    memo = chat._learn_first(text)                 # before the prompt: the reply sees what it was just taught
    doing = doing | ({"memory"} if memo else set())
    said, passed = chat.conversation.messages, ""
    if clock.asks_the_gap(text):                   # facts the small model does not have: the big one answers
        ended = next((c["updated"] for c in chat.store.list() if c["id"] != chat.conversation.id and c["updated"]), "")
        memo = "\n\n".join(x for x in (memo, clock.gap_answer(said, ended)) if x)
    else:
        passed = clock.pause(said)
    # "can you ...?", "remind me ...": what Arnold can and cannot do, with its state now (beside the message: the big one says it)
    looked = chat._past.words if chat._past is not None else ""
    facts = facts_for(chat, text)[1] if chat.memory is not None and not any(hint in looked for hint in (past_turn.IN_PORTUGUESE, past_turn.IN_ITS_OWN)) else []
    language = past_turn.tongue(text, facts).strip() if facts else ""
    memo = "\n\n".join(x for x in (memo, looked, came_about(said, text), language, abilities.for_prompt(chat.s, text, doing | ({"recall"} if looked else set()))) if x)
    return memo, passed
