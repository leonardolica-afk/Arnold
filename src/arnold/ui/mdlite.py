"""The ```diagram blocks of older replies: JSON inside the text, found here so that the stage can draw them.

(Until 0.65 this module also turned a whole reply into HTML. Now ``ui/blocks.py`` shows a reply as blocks, ``ui/prose.py`` its text.)
"""
from __future__ import annotations

import json
import re


def extract_diagrams(raw: str) -> list[dict]:
    """Complete ```diagram fences parsed as JSON (invalid ones are skipped)."""
    found = []
    for m in re.finditer(r"```[ \t]*diagram[ \t]*\n(.*?)\n[ \t]*```", raw, re.S | re.I):
        try:
            data = json.loads(m.group(1))
        except ValueError:
            continue
        if isinstance(data, dict):
            found.append(data)
    return found
