"""The interface's own letters: Hubot Sans for words, JetBrains Mono for code.

Both come with Arnold (``assets/fonts``, SIL Open Font License 1.1, unchanged files) and are read
for this program only: nothing is installed in Windows. The visual page embeds the same two, so a
diagram and the window around it speak in one voice. Where a file is missing or unreadable the
system's letters take its place; nothing else changes.
"""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtGui import QFontDatabase

FOLDER = Path(__file__).resolve().parent / "assets" / "fonts"
WORDS = "Hubot Sans"
CODE = "JetBrains Mono"
FILES = {WORDS: ("HubotSans-Regular.ttf", "HubotSans-Medium.ttf", "HubotSans-SemiBold.ttf", "HubotSans-Bold.ttf",
                 "HubotSans-Italic.ttf"),
         CODE: ("JetBrainsMono-Regular.ttf", "JetBrainsMono-SemiBold.ttf")}

log = logging.getLogger(__name__)
_read: dict[str, int] = {}                     # file -> what Qt calls it


def install(folder: Path = FOLDER) -> list[str]:
    """Make the letters known to Qt (once per process); the families that are there."""
    for files in FILES.values():
        for name in files:
            if name in _read:
                continue
            path = folder / name
            number = QFontDatabase.addApplicationFontFromData(path.read_bytes()) if path.is_file() else -1
            if number < 0:
                log.warning("Typeface file not usable: %s", name)
                continue
            _read[name] = number
    return [family for family, files in FILES.items() if files[0] in _read]
