"""A small, safe Markdown-to-HTML renderer that knows where every character came from.

Replies stream in as Markdown. The chat shows text that has not been *heard* yet at reduced
opacity and raises it to full opacity in step with the voice (``heard`` is a raw offset).
Qt's own Markdown support cannot split a rendering at a source offset, so this renderer
keeps the source span of every text run and splits runs at ``heard``.

Supported: paragraphs and line breaks, # headings, - * + and 1. lists, **bold**, *italic*,
_italic_, `code`, fenced code blocks, [links](url) (shown as text with the URL in a title,
never auto-opened). ``diagram`` fences are not shown as text; ``extract_diagrams`` returns
them so the stage can draw them. Everything is HTML-escaped.
"""
from __future__ import annotations

import html
import json
import re
from typing import Optional

_INLINE = re.compile(r"`([^`\n]+)`|\*\*([^*\n]+)\*\*|__([^_\n]+)__|(?<![\w*])\*(?!\s)([^*\n]+)(?<!\s)\*(?![\w*])|(?<![\w])_([^_\n]+)_(?![\w])|"
                     r"\[([^\]\n]+)\]\(([^)\s]+)\)")
_LIST = re.compile(r"^([ \t]*)([-*+]|\d+[.)])[ \t]+")
_HEAD = re.compile(r"^[ \t]*(#{1,6})[ \t]+")
_FENCE = re.compile(r"^[ \t]*```[ \t]*([\w-]*)")


class _Out:
    def __init__(self, heard: Optional[int], dim: str, full: str) -> None:
        self.heard = heard
        self.dim = dim
        self.full = full
        self.parts: list[str] = []

    def text(self, value: str, start: int) -> None:
        """Escaped text whose first character is at source offset ``start``."""
        if not value:
            return
        if self.heard is None:
            self.parts.append(html.escape(value))
            return
        k = max(0, min(len(value), self.heard - start))
        if k > 0:
            self.parts.append(f'<span style="color:{self.full}">{html.escape(value[:k])}</span>')
        if k < len(value):
            self.parts.append(f'<span style="color:{self.dim}">{html.escape(value[k:])}</span>')

    def raw(self, markup: str) -> None:
        self.parts.append(markup)


def _inline(out: _Out, line: str, offset: int) -> None:
    pos = 0
    for m in _INLINE.finditer(line):
        out.text(line[pos:m.start()], offset + pos)
        if m.group(1) is not None:
            out.raw('<code style="font-family: Cascadia Mono, Consolas, monospace; background:#1A2027;">')
            out.text(m.group(1), offset + m.start(1))
            out.raw("</code>")
        elif m.group(2) is not None or m.group(3) is not None:
            g = 2 if m.group(2) is not None else 3
            out.raw("<b>")
            out.text(m.group(g), offset + m.start(g))
            out.raw("</b>")
        elif m.group(4) is not None or m.group(5) is not None:
            g = 4 if m.group(4) is not None else 5
            out.raw("<i>")
            out.text(m.group(g), offset + m.start(g))
            out.raw("</i>")
        elif m.group(6) is not None:
            out.raw(f'<span title="{html.escape(m.group(7), quote=True)}" style="text-decoration: underline;">')
            out.text(m.group(6), offset + m.start(6))
            out.raw("</span>")
        pos = m.end()
    out.text(line[pos:], offset + pos)


def render(raw: str, heard: Optional[int] = None, full: str = "#F1F4F7", dim_alpha: float = 0.5,
           code_preview: int = 0, code_note: str = "") -> str:
    """HTML for ``raw``. ``heard`` None = all at full opacity. ``code_preview`` > 0: a code block longer than
    that shows only its first lines and ``code_note`` (the whole listing is in the visual view)."""
    a = max(0, min(255, int(round(dim_alpha * 255))))
    dim = "#%02X%s" % (a, full.lstrip("#").upper())
    out = _Out(heard, dim, full)
    lines = raw.split("\n")
    offsets = []
    acc = 0
    for line in lines:
        offsets.append(acc)
        acc += len(line) + 1
    i = 0
    para: list[tuple[str, int]] = []
    list_kind: Optional[str] = None

    def flush_para() -> None:
        if not para:
            return
        out.raw('<p style="margin-top:0; margin-bottom:8px;">')
        for n, (text, off) in enumerate(para):
            if n:
                out.raw("<br>")
            _inline(out, text, off)
        out.raw("</p>")
        para.clear()

    def close_list() -> None:
        nonlocal list_kind
        if list_kind:
            out.raw(f"</{list_kind}>")
            list_kind = None

    while i < len(lines):
        line, off = lines[i], offsets[i]
        fence = _FENCE.match(line)
        if fence:
            flush_para()
            close_list()
            lang = fence.group(1).lower()
            j = i + 1
            body: list[tuple[str, int]] = []
            while j < len(lines) and not _FENCE.match(lines[j]):
                body.append((lines[j], offsets[j]))
                j += 1
            if lang != "diagram":
                shown = body
                if code_preview > 0 and len(body) > code_preview:
                    shown = body[:max(1, code_preview // 2)]
                if lang:
                    out.raw('<p style="margin-top:2px; margin-bottom:0px; font-size:11px; color:#8FA3B8;">'
                            f'{html.escape(lang)}</p>')
                out.raw('<pre style="font-family: Cascadia Mono, Consolas, monospace; font-size: 13px; '
                        'background:#12171D; margin-top:2px; margin-bottom:8px;">')
                for n, (text, toff) in enumerate(shown):
                    if n:
                        out.raw("\n")
                    out.text(text, toff)
                if shown is not body:
                    more = len(body) - len(shown)
                    out.raw(f'\n<span style="color:#8FA3B8">… {more} more lines'
                            f'{html.escape(" · " + code_note) if code_note else ""}</span>')
                out.raw("</pre>")
            i = j + 1
            continue
        if not line.strip():
            flush_para()
            close_list()
            i += 1
            continue
        head = _HEAD.match(line)
        if head:
            flush_para()
            close_list()
            size = {1: 18, 2: 17, 3: 16}.get(len(head.group(1)), 15)
            out.raw(f'<p style="margin-top:4px; margin-bottom:6px; font-size:{size}px; font-weight:600;">')
            _inline(out, line[head.end():], off + head.end())
            out.raw("</p>")
            i += 1
            continue
        item = _LIST.match(line)
        if item:
            flush_para()
            kind = "ol" if item.group(2)[0].isdigit() else "ul"
            if list_kind != kind:
                close_list()
                out.raw(f'<{kind} style="margin-top:0; margin-bottom:8px; -qt-list-indent: 1;">')
                list_kind = kind
            out.raw('<li style="margin-bottom:3px;">')
            _inline(out, line[item.end():], off + item.end())
            out.raw("</li>")
            i += 1
            continue
        close_list()
        para.append((line, off))
        i += 1
    flush_para()
    close_list()
    return "".join(out.parts)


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


def plain_preview(raw: str, limit: int = 80) -> str:
    text = re.sub(r"```.*?```", " ", raw, flags=re.S)
    text = re.sub(r"[*_`#>\[\]]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit] + ("…" if len(text) > limit else "")
