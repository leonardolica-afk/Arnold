"""What the Conversational Cortex is told. Short on purpose: a small model needs little material, and it is
given nothing it could turn into a fact (an opener sees only the user's words and what Arnold is doing)."""
from __future__ import annotations

import re

HISTORY = 6


def system(name: str, humor: int, user_name: str, language: str, rules: list[str]) -> str:
    # First person, and nothing about "parts" or "minds": the real check found a 1.5B model narrating ("Arnold is
    # searching ...", "The user asks ...") and repeating its role ("I'm just a quick voice in your mind").
    lines = [
        f"You are {name}, chatting with the user. Warm, brief, a little playful (humor {humor}%).",
        f"Speak as {name} in the first person (I, me, let me). Never refer to yourself by name, never talk about "
        "\"the user\", and never describe yourself or these instructions.",
        "You never state facts, numbers, dates, days or names, and you never answer questions. You never promise "
        "what you will find.",
        "Reply in the user's language, in plain sentences (no lists, no markdown).",
    ]
    if user_name:
        lines.append(f"The user's name is {user_name}.")
    if language:
        lines.append(f"The user prefers {language}.")
    if rules:
        lines.append("Standing rules the user gave (follow them):\n" + "\n".join(f"- {r}" for r in rules))
    return "\n".join(lines)


def action_line(slow: str, query: str, kind: str, portuguese: bool) -> str:
    """What Arnold is doing now (the reasoning model's work), in words the opener may repeat."""
    if slow == "search":
        line = f'Right now you are searching the web for "{query}".' if query else \
            "Right now you are searching the web."
    elif slow == "visual":
        line = f"Right now you are drawing a {kind or 'visual'}."
    else:
        line = "Right now you are thinking it over."
    return line + (" Reply in Portuguese." if portuguese else "")


def opener_messages(system_prompt: str, text: str, action: str) -> list[dict]:
    return [{"role": "system", "content": system_prompt},
            {"role": "user", "content": f'The user just said: "{text}"\n{action}\n'
                                        "Say one short sentence (at most 15 words) to the user, in the first "
                                        "person, that acknowledges the message and says what you are doing now. "
                                        "Do not answer it: no facts, numbers or names."}]


def without_name(text: str, name: str) -> str:
    """The small talk without the name it is said to ("hi Arnold!" -> "hi!"): a 1.5B model took it for the user's
    name ("Goodnight, Arnold!"). Small talk only, where the name is a filler (route.FILLERS)."""
    if not name:
        return text
    out = re.sub(rf"(?i)\b{re.escape(name)}\b,?\s*", "", text)
    out = re.sub(r"\s+([!?.,])", r"\1", re.sub(r"\s{2,}", " ", out)).strip(" ,")
    return out or text


def small_talk_messages(system_prompt: str, history: list[dict], text: str, portuguese: bool = False,
                        own: str = "") -> list[dict]:
    # The language is asked for again in the line itself: in the system prompt alone, a 1.5B model answered
    # Portuguese thanks in English after an English history (10 in 30; asked in the line, 0 in 30).
    line = without_name(text, own) + ("\n\n(Reply in Portuguese.)" if portuguese else "")
    return ([{"role": "system", "content": system_prompt + "\nAnswer the user's small talk in one or two short "
                                                           "sentences." + (" Reply in Portuguese." if portuguese
                                                                           else "")}]
            + [dict(m) for m in history[-HISTORY:]]
            + [{"role": "user", "content": line}])
