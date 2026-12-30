"""What went wrong lately in the conversations with Arnold, counted (for Claude Code, never for Arnold itself).

    .venv\\Scripts\\python.exe -I scripts/recent_limits.py              counts only; runs at the start of every Claude session
    .venv\\Scripts\\python.exe -I scripts/recent_limits.py --read       the same with the moments themselves, for the skill recurring-limits
    .venv\\Scripts\\python.exe -I scripts/recent_limits.py --reviewed   remember that everything up to now was reviewed

It only reads. The moments are private: they are printed for the session and go into no file, commit or document. The
one thing it writes is ``.claude/limits.local.json`` (ignored by Git): the time of the last review.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARK = ROOT / ".claude" / "limits.local.json"
SLOW_WORD_S, SLOW_TOKENS, LONG_THOUGHT_S = 20.0, 8.0, 60.0
LABELS = {"slow_first_word": f"first real word after more than {SLOW_WORD_S:.0f} s", "slow_writing": f"fewer than {SLOW_TOKENS:.0f} tokens a second", "long_thought": f"thought longer than {LONG_THOUGHT_S:.0f} s",
          "stopped": "you stopped the reply", "error": "the reply failed", "cut": "thought, and had to answer again without thinking", "search": "the web search failed", "task": "a browser task failed",
          "unhappy": "you said that something was wrong or missing", "repeat": "you asked the same thing again"}
UNHAPPY = re.compile(r"\b(?:(?:do(?:es)?|did|is|are|was|can|could|has|have)(?:n'?t| not) (?:work\w*|show\w*|open\w*|load\w*|appear\w*|see|right|correct|what i)|not working|nothing (?:happen\w*|show\w*|appear\w*)|wrong|broken|"
                     r"still (?:no|not|the same|missing)|you (?:forgot|missed|ignored|didn'?t|did not|keep)|too (?:slow|long)|where(?:'s| is) (?:the|my)|i (?:asked|said|told you)|try again|bug|"
                     r"n[ãa]o (?:funciona\w*|funcionou|apareceu|aparece|abriu|foi isso|[ée] isso|est[áa] certo)|errad[oa]|de novo n[ãa]o|cad[êe]|demor\w+|voc[êe] (?:esqueceu|ignorou|n[ãa]o)|tente? (?:de novo|novamente))\b", re.I)


def data_dir() -> Path:
    return Path(os.environ.get("ARNOLD_DATA_DIR") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Arnold")


def when(text: str) -> float:
    try:
        moment = datetime.fromisoformat(str(text))
    except ValueError:
        return 0.0
    return (moment if moment.tzinfo else moment.astimezone()).timestamp()


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w{4,}", text.lower()))


def moments(messages: list[dict]) -> list[tuple[str, dict]]:
    """(what went wrong, the message) for one conversation."""
    out, before = [], None
    for m in messages:
        role, text = m.get("role"), str(m.get("content") or "")
        if role == "user":
            if UNHAPPY.search(text):
                out.append(("unhappy", m))
            mine = _words(text)
            if before and len(mine) >= 4 and len(mine & before) / len(mine | before) >= 0.6:
                out.append(("repeat", m))
            before = mine
        elif role == "task" and m.get("status") == "failed":
            out.append(("task", m))
        elif role == "assistant":
            route = m.get("route") if isinstance(m.get("route"), dict) else {}
            tests = (("slow_first_word", (route.get("first_word_s") or 0) > SLOW_WORD_S), ("slow_writing", 0 < (m.get("tokens_per_s") or 0) < SLOW_TOKENS),
                     ("long_thought", (m.get("thought_s") or 0) > LONG_THOUGHT_S), ("stopped", m.get("status") == "stopped"), ("error", m.get("status") == "error"),
                     ("cut", bool(m.get("thinking_cut"))), ("search", bool(m.get("search_error"))))
            out += [(kind, m) for kind, hit in tests if hit]
    return out


def review(folder: Path, since: float) -> tuple[int, list[tuple[str, dict]]]:
    """(conversations with something new, the moments since then)."""
    talks, found = 0, []
    for path in sorted(folder.glob("*.json")):
        try:
            if path.stat().st_mtime <= since:
                continue
            talk = json.loads(path.read_text(encoding="utf-8"))
            if talk.get("private"):                          # off the record: nobody reads it
                continue
            messages = [m for m in talk.get("messages", []) if isinstance(m, dict)]
        except (OSError, ValueError, AttributeError):
            continue
        new = [m for m in messages if when(m.get("ts", "")) > since]
        if new:
            talks += 1
            found += moments(new)
    return talks, sorted(found, key=lambda f: when(f[1].get("ts", "")))


def main(args: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        since = float(json.loads(MARK.read_text(encoding="utf-8"))["reviewed"])
    except (OSError, ValueError, KeyError, TypeError):
        since = 0.0
    if "--reviewed" in args:
        MARK.write_text(json.dumps({"reviewed": datetime.now(timezone.utc).timestamp()}), encoding="utf-8")
        print("Marked: reviewed up to now.")
        return 0
    talks, found = review(data_dir() / "conversations", since)
    if not talks:
        print("Arnold: no conversation since the last review of recurring limitations. docs/PRIORITIES.md is up to date.")
        return 0
    counts = Counter(kind for kind, _m in found)
    print(f"Arnold: {talks} conversation(s) with something new since the last review of recurring limitations.")
    for kind, n in counts.most_common():
        print(f"  {n:3} x {LABELS[kind]}")
    if "--read" in args:
        for kind, m in found[-60:]:
            text = " ".join(str(m.get("content") or "").split())[:240]
            print(f"[{str(m.get('ts'))[:16]}] {kind}: {text if m.get('role') in ('user', 'task') else ''} "
                  f"{({k: m[k] for k in ('tokens_per_s', 'first_token_s', 'thought_s') if m.get(k) is not None}) if m.get('role') == 'assistant' else ''}".rstrip())
    else:
        print("Before other work, use the skill recurring-limits: it turns these counts into the order of docs/PRIORITIES.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
