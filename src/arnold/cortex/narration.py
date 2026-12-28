"""The Conversational Cortex on a slow turn, after its first take: at most one second thought, grounded in what is really
happening (the search results' titles, or a long thinking so far), until the reasoning model's first word. Up to 0.60 it
kept talking, up to four lines: a commentary nobody had asked for.

Pure pacing and material; the chat (ChatSession._narrate) asks for the lines and the guard checks each one.
Measured on this PC (0.35): Kokoro speaks about 2.8 words a second at speed 1.0, a short line is synthesized in
0.4-0.9 s, and the 1.5B Cortex writes one in 0.4-1.3 s on the CPU."""
from __future__ import annotations

MAX_LINES = 2          # the first take and one second thought
PAUSE_S = 4.0          # at least this long after the first take
LONG_S = 12.0          # thinking shorter than this gets no comment
WORDS_PER_S = 2.8      # Kokoro's speaking rate at speed 1.0
VOICE_S = 0.7          # from a line's text to its first sound (synthesis of a short line)
LEAD_S = 1.6           # a line is asked for this long before the one being said ends (written, then synthesized)
POLL_S = 0.5           # with nothing new to talk about, look again this often
MIN_NEW = 80           # characters of new thinking worth a line
THOUGHTS_CHARS = 700   # the recent thinking a line is written from
CONTEXT_CHARS = 200    # of it, what was already there when the last line was asked for


def pace(now: float, free_at: float, line: str) -> tuple[float, float]:
    """When ``line`` will have been said (it waits for the one being said, ending at ``free_at``), and when the
    next line should be asked for."""
    ends = max(now + VOICE_S, free_at) + len(line.split()) / WORDS_PER_S
    return ends, ends - LEAD_S


def new_thinking(thoughts: str, seen: int) -> tuple[str, int]:
    """The recent thinking to write the next line from, and the new mark; ("", seen) when too little is new."""
    if len(thoughts) - seen < MIN_NEW:
        return "", seen
    recent = thoughts[max(0, seen - CONTEXT_CHARS):][-THOUGHTS_CHARS:]
    if len(recent) == THOUGHTS_CHARS and " " in recent:
        recent = recent[recent.index(" ") + 1:]          # from a whole word
    return recent.strip(), len(thoughts)


def visual_material(what: str, spec: dict) -> str:
    """A visual drawn first, now on screen, as a progress line may mention it: what it is, its title and summary."""
    title, summary = str(spec.get("title") or "").strip(), str(spec.get("summary") or "").strip()
    return f"{what}: \"{title}\"" + (f" ({summary})" if summary else "")


def results_material(found) -> str:
    """The search results as a progress line may use them: titles and sites only (no snippets, no figures)."""
    from ..core import websearch

    lines = [f"- {r.title} ({websearch.host_of(r.url)})" for r in found.results[:4] if r.title]
    provider = getattr(found, "provider", "") or ""
    return "\n".join(lines) + (f"\n(searched with {provider})" if provider and lines else "")
