"""The chat pane (right of the stage): one conversation with the selected reasoning backend.

Shows which backend answers (local model / API profile / disabled), streams replies with a
Stop control, keeps conversation history and hosts browser-task proposals that the user
authorizes here. Errors are shown as errors; nothing here ever fabricates a reply.

Streamed text appears as fast as tokens arrive at reduced opacity (``T.text.unspoken_alpha``)
and rises to full opacity in step with the voice that speaks it (``SpeechDirector.heard_until``).
A reply is a column of blocks (``blocks.BlockView``): text with formulas in it, equations, tables, code.
Without a voice the text is simply shown at full opacity: nothing pretends to be spoken.
"""
from __future__ import annotations

import datetime as dt
import html
from typing import Callable, Optional

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QKeyEvent, QPainter, QPen, QTextOption
from PySide6.QtWidgets import (QComboBox, QFrame, QGraphicsEffect, QHBoxLayout, QInputDialog, QLabel, QMenu,
                               QMessageBox,
                               QPlainTextEdit, QSizePolicy, QToolTip, QVBoxLayout, QWidget)

from ..core import clock
from ..core import tasks as TS
from ..models.choices import choose, core_choices
from ..models.names import quant_of, short_name
from ..models.registry import display_name
from ..models.runtime import describe_placement
from ..visual import claims, planner, records
from ..visual.desk import kind_words
from ..visual.planner import CODE_VIEW_LINES
from ..visual.spec import VisualError, from_legacy_diagram
from . import at_work, mdlite, motion, theme, visual_sketch
from .animated import driver, ms, reduced_motion
from .at_work import AtWork
from ..knowledge import gate, mend, pictures
from .blocks import BlockView
from .chrome import IconButton
from .tuning import T
from .visual_cards import VisualStrip
from .widgets import (SHORT, Choice, OneLine, Pill, ScrollColumn, as_text, button, clear_layout, harmless, label, text_label)

SENDER_NAMES = {"notice": "Notice", "task": "Browser task"}


def _an(what: str) -> str:
    return f"{'an' if what[:1] in 'aeiou' else 'a'} {what}"


def _so_far(count: int, last: str) -> str:
    """"4 so far · Slope of a line": how much of a visual is written."""
    return " \u00b7 ".join(p for p in (f"{count} so far" if count else "", last[:40]) if p)


# -- small pieces ----------------------------------------------------------------------------------
class RiseEffect(QGraphicsEffect):
    """First appearance of a message: fade in while rising a few pixels (no layout change)."""

    def __init__(self, widget: QWidget) -> None:
        super().__init__(widget)
        self.t = 0.0
        self.lift = T.motion.message_lift

    def boundingRectFor(self, rect: QRectF) -> QRectF:  # noqa: N802
        return rect.adjusted(0, 0, 0, self.lift + 1)

    def draw(self, painter: QPainter) -> None:
        e = motion.RELEASE(self.t)
        painter.save()
        painter.setOpacity(e)
        painter.translate(0, self.lift * (1.0 - e))
        self.drawSource(painter)
        painter.restore()


def animate_in(widget: QWidget) -> None:
    """Fade in with a small lift over ``T.motion.message_ms`` (skipped under reduced motion)."""
    if reduced_motion():
        return
    effect = RiseEffect(widget)
    widget.setGraphicsEffect(effect)
    start = motion.clock()
    duration = ms(T.motion.message_ms)
    token = {"id": None}

    def tick(now: float) -> bool:
        try:
            effect.t = min(1.0, (now - start) / max(duration, 1e-3))
            effect.update()
            if effect.t >= 1.0:
                widget.setGraphicsEffect(None)           # nothing left to composite
                busy = False
            else:
                busy = True
        except RuntimeError:                             # deleted mid-flight
            busy = False
        if not busy:
            driver().unregister(token["id"])
        return busy

    token["id"] = driver().register(tick)
    driver().wake()


class Composer(QPlainTextEdit):
    submit = Signal()
    escape = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("composerInput")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().contentsChanged.connect(self._fit)
        self.setFont(theme.ui_font(14))
        self._fit()

    def _fit(self) -> None:
        """Grow with the text up to 8 lines, then scroll."""
        raw = int(self.document().size().height())       # lines, for a plain-text document layout
        lines = max(1, min(8, raw))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if raw > 8
                                        else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        fm = self.fontMetrics()
        self.setFixedHeight(int(lines * fm.lineSpacing() + 2 * self.document().documentMargin() + 6))

    def setPlaceholderText(self, text: str) -> None:  # noqa: N802 - Qt API
        self._placeholder = text
        self._fit_placeholder()

    def _fit_placeholder(self) -> None:
        """A narrow composer gets a short placeholder instead of one that wraps and clips."""
        full = getattr(self, "_placeholder", "")
        room = self.viewport().width() - 2 * int(self.document().documentMargin()) - 4
        text = full if self.fontMetrics().horizontalAdvance(full) <= room else "Message…"
        super().setPlaceholderText(text)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit_placeholder()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt API
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
                event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.submit.emit()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.escape.emit()
            return
        super().keyPressEvent(event)


class _ComposerFrame(QFrame):
    """The rounded composer surface (focus ring follows the text field)."""

    def __init__(self) -> None:
        super().__init__()
        self.focused = False

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setBrush(QColor(theme.INPUT))
        p.setPen(QPen(QColor(theme.SELECTED_EDGE if self.focused else theme.HAIRLINE), 1.0))
        p.drawRoundedRect(r, theme.R_CARD, theme.R_CARD)


class _Chip(QLabel):
    """A quiet clickable chip ("Jump to latest")."""

    clicked = Signal()

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"QLabel {{ color: {theme.FOCUS}; border: 1px solid {theme.SELECTED_EDGE};"
                           f" border-radius: 11px; padding: 2px 10px; font-size: 12px; }}"
                           f" QLabel:hover {{ background: {theme.SELECTED}; }}")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(e)


OFFERS = {"note": "Note this", "draw": "Draw it"}      # what a reply may offer when it was not sure that this was ordered
ALL_VERSIONS = "all"                             # the link that opens the page of all versions
NOT_RELATED = "unrelated"                        # the link under a reply that had something earlier in mind
PLACE_MS = 800                                   # so long an opened chat is held at the message it was opened for


# -- messages -----------------------------------------------------------------------------------------
class MessageBubble(QFrame):
    """One message. User: a right-aligned bubble. Arnold: unboxed text under a small name.
    Notices and browser tasks: quiet cards with their actions."""

    authorize = Signal(str)
    reject = Signal(str)
    watch = Signal(str)
    show_visual = Signal(str, str, int)   # message id, visual id, board view (-1: as a whole)
    repeat = Signal(str)             # message id: speak this reply again
    regenerate = Signal(str)         # message id: ask the question of this reply again
    debug_copy = Signal(str)         # message id: copy the whole conversation with a debug header
    act = Signal(str, str)           # message id, action id (a button on a reply: "Enable Web Search")
    keep = Signal(str, str)          # message id, visual id: it is wanted in a note
    picture = Signal(str, str)       # a picture of the vault inside the reply was clicked: its name, its words
    note = Signal(str, str)          # a note of the owner's vault and its heading: open it
    earlier_chat = Signal(str, str)  # another conversation and the message in it that this reply was told from: open it
    picked = Signal(str)             # one of the choices under the reply: what it says in the chat ("" = open the page of all versions)
    unrelated = Signal(str)          # message id: the earlier chats it had in mind do not belong to it
    offered = Signal(str)            # message id: the note or the drawing it offered is wanted
    thoughts = Signal(str)           # message id: show the chain of thought behind this reply

    def __init__(self, message: dict, assistant_name: str, chat_title: Callable[[str], str] = lambda _ident: "") -> None:
        super().__init__()
        self.chat_title = chat_title
        self.message_id = message["id"]
        self.role = message.get("role", "assistant")
        self.setProperty("role", "message")
        self._assistant_name = assistant_name
        self._buttons: list = []
        self._rendered = None
        self._legacy = ("", None)        # an older ```diagram block of this reply, read once
        self.has_thoughts: Optional[Callable[[], bool]] = None
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.surface = QFrame()
        box = QVBoxLayout(self.surface)
        box.setSpacing(4)
        self.header = OneLine("", "faint", Qt.TextElideMode.ElideRight)      # a model's name can be longer than the chat is wide
        # the Conversational Cortex's line on a slow turn: plain text (model output), apart from the reply
        self.opener = text_label("")
        self.opener.setWordWrap(True)
        self.opener.setTextFormat(Qt.TextFormat.PlainText)
        self.opener.setStyleSheet(f"color: {theme.MUTED}; font-style: italic;")
        self.opener.hide()
        if self.role == "assistant":
            self.body = BlockView(theme.TEXT, 15, 13, T.text.unspoken_alpha)
            self.body.picture.connect(self.picture)
        else:
            self.body = text_label("")
            self.body.setWordWrap(True)
            self.body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse |
                                              Qt.TextInteractionFlag.LinksAccessibleByMouse)
            self.body.setOpenExternalLinks(False)
            self.body.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.at_work = AtWork()          # until the first word: what Arnold is doing, for how long
        self.at_work.hide()
        self.footer = label("", "faint")
        self.visuals = VisualStrip()
        self.visuals.opened.connect(lambda vid, panel: self.show_visual.emit(self.message_id, vid, panel))
        self.visuals.keep.connect(lambda vid: self.keep.emit(self.message_id, vid))
        self.sources = text_label("")
        self.sources.setWordWrap(True)
        self.sources.setTextFormat(Qt.TextFormat.RichText)
        self.sources.setOpenExternalLinks(True)          # the user clicks: their own browser opens it
        self.sources.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse |
                                             Qt.TextInteractionFlag.TextSelectableByMouse)
        self.sources.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
        self.sources.hide()
        self.notes = text_label("")          # the owner's notes this reply was given: a click opens one
        self.notes.setWordWrap(True)
        self.notes.setTextFormat(Qt.TextFormat.RichText)
        self.notes.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
        self.notes.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
        self.notes.linkActivated.connect(self._open_note)
        self.notes.hide()
        self._note_refs: list[dict] = []
        self.earlier = text_label("")        # the earlier conversations it was given quotes of: a click opens one at that place
        self.earlier.setWordWrap(True)
        self.earlier.setTextFormat(Qt.TextFormat.RichText)
        self.earlier.setTextInteractionFlags(self.notes.textInteractionFlags())
        self.earlier.setStyleSheet(self.notes.styleSheet())
        self.earlier.linkActivated.connect(self._open_earlier)
        self.earlier.hide()
        self._earlier_refs: list[dict] = []
        self.choices = text_label("")        # another version to tell, another name to look for: a click says it
        self.choices.setWordWrap(True)
        self.choices.setTextFormat(Qt.TextFormat.RichText)
        self.choices.setTextInteractionFlags(self.notes.textInteractionFlags())
        self.choices.setStyleSheet(self.notes.styleSheet())
        self.choices.linkActivated.connect(self._pick)
        self.choices.hide()
        self._said_by: list[str] = []
        self.offer = button("", None, lambda: self.offered.emit(self.message_id))      # "Note this", "Draw it": it was not sure that this was wanted
        self.offer.hide()
        box.addWidget(self.header)
        box.addWidget(self.opener)
        box.addWidget(self.at_work)
        box.addWidget(self.body)
        box.addWidget(self.sources)
        box.addWidget(self.notes)
        box.addWidget(self.earlier)
        box.addWidget(self.choices)
        box.addWidget(self.offer, 0, Qt.AlignmentFlag.AlignLeft)
        box.addWidget(self.visuals)
        box.addWidget(self.footer)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(6)
        box.addLayout(self.actions)
        self._content = message.get("content", "")
        self.tools = None
        if self.role == "assistant":           # hover row: copy, repeat (keeps its space when hidden)
            self.tools = QWidget()
            row = QHBoxLayout(self.tools)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(2)
            self.btn_copy = IconButton("copy", "Copy reply", size=QSize(28, 28))
            self.btn_repeat = IconButton("replay", "Repeat aloud from the start", size=QSize(28, 28))
            self.btn_regen = IconButton("regen", "Regenerate this reply", size=QSize(28, 28))
            self.btn_debug = IconButton("debug", "Copy full conversation (debug)", size=QSize(28, 28))
            self.btn_copy.clicked.connect(self._copy)
            self.btn_repeat.clicked.connect(lambda: self.repeat.emit(self.message_id))
            self.btn_regen.clicked.connect(lambda: self.regenerate.emit(self.message_id))
            self.btn_debug.clicked.connect(lambda: self.debug_copy.emit(self.message_id))
            self.btn_mind = IconButton("mind", "Show how I got here: the chain of thought", size=QSize(28, 28))
            self.btn_mind.clicked.connect(lambda: self.thoughts.emit(self.message_id))
            self.btn_keep = IconButton("image", "Keep the picture in a note", size=QSize(28, 28))
            self.btn_keep.clicked.connect(self._keep_shown)
            for b in (self.btn_copy, self.btn_repeat, self.btn_regen, self.btn_keep, self.btn_mind, self.btn_debug):
                row.addWidget(b)
            row.addStretch(1)
            policy = self.tools.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            self.tools.setSizePolicy(policy)
            self.tools.hide()
            box.addWidget(self.tools)
        if self.role == "user":
            self.surface.setObjectName("userBubble")
            self.surface.setStyleSheet(f"QFrame#userBubble {{ background: {theme.USER_BUBBLE}; "
                                       f"border: 1px solid {theme.HAIRLINE_SOFT}; border-radius: {theme.R_CARD}px; }}")
            box.setContentsMargins(14, 9, 14, 10)
            self.body.setTextFormat(Qt.TextFormat.PlainText)
            self.body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.header.hide()
            outer.addStretch(1)
            outer.addWidget(self.surface, 0)
            self.surface.setMaximumWidth(560)
            self.surface.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Minimum)
        elif self.role in ("notice", "task"):
            self.surface.setObjectName("noticeCard")
            edge = theme.HAIRLINE
            self.surface.setStyleSheet(f"QFrame#noticeCard {{ background: {theme.RAISED}; "
                                       f"border: 1px solid {edge}; border-radius: 12px; }}")
            box.setContentsMargins(12, 9, 12, 10)
            self.body.setTextFormat(Qt.TextFormat.MarkdownText)
            outer.addWidget(self.surface, 1)
        else:
            box.setContentsMargins(2, 2, 2, 4)
            outer.addWidget(self.surface, 1)
        self.update_from(message)

    # the spoken highlight: None = everything at full opacity
    def update_from(self, message: dict, heard: Optional[int] = None) -> None:
        role = self.role
        status = message.get("status", "ok")
        when = message.get("ts", "")[11:16]
        backend = message.get("backend", "")
        content = message.get("content", "")
        self._content = content
        if role == "assistant":
            name = self._assistant_name
            bits = [name, when] + ([backend] if backend else [])
            self.header.setText("  ·  ".join(b for b in bits if b))
            record = message.get("visual")
            code_view = isinstance(record, dict) and (record.get("spec") or {}).get("kind") == "code"
            key = (content, heard, status, code_view)
            if key != self._rendered:
                self._rendered = key
                waiting = status == "streaming" and not content
                self.at_work.setVisible(waiting)
                self.body.setVisible(not waiting)
                if waiting:
                    self.at_work.refresh()
                self.body.set_color(theme.ERROR_TEXT if status == "error" else theme.TEXT)
                # long code is in the view: the bubble keeps its first lines (short code stays whole)
                self.body.limit_code(CODE_VIEW_LINES if code_view else 0, "the whole code is in the view")
                # imaginary "[Screen shows …]" blocks are hidden (same offsets)
                self.body.set_text(content if status == "error" else claims.mask(content), status == "streaming")
                self.body.set_heard(None if status == "error" else heard)
            self.visuals.set_visuals(self._shown_visuals(message, status))    # reopening one asks no model
            self._set_sources(message.get("sources") or [])
            self._set_notes(message.get("knowledge") or [] if content else [])
            self._set_earlier(message.get("past") or [] if content else [])
            self._set_choices(message.get("picks") or {} if content else {})
            offer = OFFERS.get(str(message.get("offer") or ""), "") if status == "ok" and not (message.get("offer") == "draw" and record) else ""
            asked = (message.get("mend") or {}).get("places") or [] if status == "ok" and message.get("offer") == "mend" else []
            offer = mend.button(asked) if asked else offer
            self.offer.setToolTip(as_text("\n\n".join(f"{p[0].rsplit('/', 1)[-1].removesuffix('.md')}\nnow: {gate.plain(p[1])}\nthen: {gate.plain(p[2])}" for p in asked[:6])))
            self.offer.setText(offer)
            self.offer.setVisible(bool(offer))
            lines = [str(x) for x in (message.get("opener_lines") or []) if str(x).strip()]
            opener = "\n".join(lines) or str(message.get("opener") or "")     # one line each, as they were said
            self.opener.setText(opener)
            self.opener.setVisible(bool(opener))
        elif role == "task":
            self.header.setText(f"{SENDER_NAMES['task']}  ·  {when}")
            self.body.setText(f"**Goal:** {harmless(content)}" + (f"\n\n{message['plan']}" if message.get("plan") else ""))
        elif role == "notice":
            self.header.setText(f"{SENDER_NAMES['notice']}  ·  {when}")
            self.body.setText(harmless(content))
            if status == "error":
                self.surface.setStyleSheet(f"QFrame#noticeCard {{ background: {theme.ERROR_SURFACE}; "
                                           f"border: 1px solid {theme.ERROR_EDGE}; border-radius: 12px; }}")
        else:
            self.body.setText(content)
        footer = []
        if role == "assistant":
            if message.get("searching"):
                footer.append(f"searching the web for “{message['searching'][:60]}”…")
            elif status == "streaming" and content:
                footer.append("writing…")
            if message.get("search_error"):
                footer.append(f"web search failed: {message['search_error']}")
            if status == "stopped":
                footer.append("stopped by you (partial answer, not used as context)")
            elif status == "error":
                footer.append(f"request failed ({message.get('error_kind') or 'error'})")
            if message.get("by") == "cortex":
                footer.append("quick reply · Conversational Cortex")
            elif message.get("opener"):
                took = message.get("opener_s")
                footer.append("first take by the Conversational Cortex"
                              + (f" · {took:.1f} s" if took is not None else ""))
            if (message.get("thought_s") or 0) >= 1 and status != "error":
                footer.append(f"thought for {at_work.clock(max(2, message['thought_s']))}"
                              + (", then asked to answer" if message.get("thinking_cut") else ""))
            if message.get("first_token_s") is not None and status != "error":
                footer.append(f"first token {message['first_token_s']:.1f} s")
            if message.get("elapsed_s") is not None and status != "error":
                footer.append(f"total {message['elapsed_s']:.1f} s")
            if message.get("tokens_per_s"):
                footer.append(f"{message['tokens_per_s']} tok/s")
            if message.get("finish_reason") == "length":
                footer.append("cut off at the max-token limit")
            if message.get("dropped_context"):
                footer.append(f"{message['dropped_context']} older messages left out to fit the context window")
        elif role == "user":
            if status in ("unsent", "failed"):
                footer.append("not answered")
            if message.get("via") == "voice":
                footer.append("spoken")
        elif role == "task":
            footer.append(f"status: {status}")
        self.footer.setText("  ·  ".join(footer))
        self.footer.setVisible(bool(footer))
        if role == "user":
            self.footer.setAlignment(Qt.AlignmentFlag.AlignRight)
        actions = message.get("actions") if role == "assistant" else None
        if actions and status == "ok" and not self._buttons:
            for i, a in enumerate(actions[:3]):    # "Enable Web Search", "Answer without searching"
                self._add_button(str(a.get("label", ""))[:40], "accent" if i == 0 else None,
                                 lambda _c=False, aid=str(a.get("id", "")): self.act.emit(self.message_id, aid))
            self.actions.addStretch(1)
        if role == "task":
            clear_layout(self.actions)
            self._buttons = []
            task_id = message.get("task_id", "")
            if status == TS.PROPOSED:
                self._add_button("Authorize and run", "accent", lambda: self.authorize.emit(task_id))
                self._add_button("Reject", None, lambda: self.reject.emit(task_id))
            if status in (TS.AUTHORIZED, TS.RUNNING, TS.SUCCEEDED, TS.FAILED, TS.CANCELLED):
                self._add_button("Watch in Browser", "link", lambda: self.watch.emit(task_id))
            self.actions.addStretch(1)

        if role == "user":
            self._fit_bubble()

    def _shown_visuals(self, message: dict, status: str) -> list[dict]:
        """The reply's visuals for its cards, in order; an older reply's ```diagram block counts as one."""
        found = records.of(message)
        content = message.get("content", "")
        if found or status == "streaming" or "```diagram" not in content:
            return found
        if self._legacy[0] != content:
            blocks = mdlite.extract_diagrams(content)
            try:
                self._legacy = (content, from_legacy_diagram(blocks[-1]) if blocks else None)
            except VisualError:
                self._legacy = (content, None)
        return [{"id": "legacy", "rev": 1, "spec": self._legacy[1]}] if self._legacy[1] else []

    def _set_sources(self, sources: list) -> None:
        from html import escape
        from urllib.parse import urlsplit

        rows = []
        for i, src in enumerate(sources[:10], 1):
            url = str(src.get("url", ""))
            if not url.startswith(("http://", "https://")):
                continue
            host = (urlsplit(url).hostname or "").removeprefix("www.")
            title = escape(str(src.get("title", "")).strip()[:90] or host)
            rows.append(f'[{i}] <a href="{escape(url, quote=True)}" style="color:{theme.FOCUS}; '
                        f'text-decoration:none">{title}</a> <span style="color:{theme.FAINT}">{escape(host)}</span>')
        self.sources.setText("Sources<br>" + "<br>".join(rows) if rows else "")
        self.sources.setVisible(bool(rows))

    def _set_notes(self, refs: list) -> None:
        """"From your notes: Career (Goals), Skills (inferred, may be outdated)": what the reply was given, not a claim that it
        used every word of it."""
        from html import escape

        self._note_refs, rows, seen = [], [], set()
        for ref in refs:
            path = str(ref.get("path", "")) if isinstance(ref, dict) else ""
            if not path or path in seen:
                continue
            seen.add(path)
            doubts = [w for w in ({"inferred": "inferred", "dated": "dated", "mixed": "partly inferred"}.get(str(ref.get("sure", "")), ""), "may be outdated" if ref.get("stale") else "") if w]
            rows.append(f'<a href="{len(self._note_refs)}" style="color:{theme.FOCUS}; text-decoration:none">{escape(str(ref.get("name") or path)[:60])}</a>'
                        + (f' <span style="color:{theme.FAINT}">({", ".join(doubts)})</span>' if doubts else ""))
            self._note_refs.append(ref)
        self.notes.setText("From your notes: " + ", ".join(rows) if rows else "")
        self.notes.setVisible(bool(rows))

    def _set_choices(self, picks: dict) -> None:
        """"Tell me more about 0.109 · 0.108", "Or did you mean: ...": a click says it in the chat."""
        items = [i for i in picks.get("items") or [] if isinstance(i, dict) and i.get("label") and i.get("say")]
        self._said_by = [str(i["say"]) for i in items]
        link = f'<a href="{{}}" style="color:{theme.FOCUS}; text-decoration:none">{{}}</a>'
        rows = [link.format(n, html.escape(str(i["label"])[:60])) for n, i in enumerate(items)] + ([link.format(ALL_VERSIONS, "everything in Arnold Updates")] if picks.get("page") == "updates" else [])
        self.choices.setText(f"{html.escape(str(picks.get('lead', '')))} " + "  ·  ".join(rows) if rows else "")
        self.choices.setVisible(bool(rows))

    def _pick(self, link: str) -> None:
        if link == ALL_VERSIONS:
            self.picked.emit("")
        elif link.isdigit() and int(link) < len(self._said_by):
            self.picked.emit(self._said_by[int(link)])

    def _set_earlier(self, refs: list) -> None:
        """"From earlier chats: A present for Ada (24 December)". The title is read now and not kept with the reply: a chat that was
        deleted or taken off the record since has none to show."""
        if refs == self._earlier_refs:
            return                               # (this runs with every word of a reply)
        self._earlier_refs, rows = [dict(r) for r in refs if isinstance(r, dict)], []
        by_itself, seen = any(r.get("unasked") for r in self._earlier_refs), set()
        for n, ref in enumerate(self._earlier_refs):
            if ref.get("unrelated") or ref.get("conversation_id") in seen:
                continue
            seen.add(ref.get("conversation_id"))
            title = self.chat_title(str(ref.get("conversation_id", "")))
            try:
                day = clock.day_of(dt.datetime.fromisoformat(str(ref.get("day", "")))).split(" ", 1)[1]
            except ValueError:
                day = ""
            link = f'<a href="{n}" style="color:{theme.FOCUS}; text-decoration:none">{html.escape(title[:60])}</a>' if title else "a chat that is gone"
            rows.append(link + (f' <span style="color:{theme.FAINT}">({day})</span>' if day else ""))
        words = "Related: " if by_itself else "From earlier chats: "      # (what nobody asked for was beside the message; whether the reply used it is seen in the reply)
        no = f' \u00b7 <a href="{NOT_RELATED}" style="color:{theme.FAINT}; text-decoration:none">Not relevant</a>' if by_itself else ""
        self.earlier.setText(words + ", ".join(rows) + no if rows else "")
        self.earlier.setVisible(bool(rows))

    def _open_earlier(self, link: str) -> None:
        if link == NOT_RELATED:
            self.unrelated.emit(self.message_id)
            return
        if link.isdigit() and int(link) < len(self._earlier_refs):
            ref = self._earlier_refs[int(link)]
            self.earlier_chat.emit(str(ref.get("conversation_id", "")), str(ref.get("message_id", "")))

    def _keep_shown(self) -> None:
        """The visual on the stage when it is one of this reply's, else its first one."""
        cards = self.visuals.cards
        vid = next((v for v, c in cards.items() if c.on_screen), next(iter(cards), ""))
        if vid:
            self.keep.emit(self.message_id, vid)

    def _open_note(self, link: str) -> None:
        if link.isdigit() and int(link) < len(self._note_refs):
            ref = self._note_refs[int(link)]
            self.note.emit(str(ref.get("path", "")), str(ref.get("heading", "")))

    # -- hover tools (Arnold's replies) -----------------------------------------------------------
    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        if self.tools is not None and self._content.strip():
            self.btn_keep.setVisible(bool(self.visuals.cards))
            self.btn_mind.setVisible(self.has_thoughts is not None and self.has_thoughts())
            self.tools.show()

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        if self.tools is not None:
            self.tools.hide()

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(claims.strip(self._content))
        self.btn_copy.setToolTip("Copied")
        QTimer.singleShot(1500, self.btn_copy, lambda: self.btn_copy.setToolTip("Copy reply"))

    def _add_button(self, text: str, variant: Optional[str], callback) -> None:
        b = button(text, variant, callback)
        self._buttons.append(b)
        self.actions.addWidget(b)

    def fit_to(self, available: int) -> None:
        """The transcript's usable width changed (the pane, never this bubble, decides it: a
        width taken from the bubble itself kept the old, wider size and clipped the column)."""
        self._available = available
        if self.role == "user":
            self._fit_bubble()

    def _fit_bubble(self) -> None:
        """A user bubble is as wide as its longest line, up to ~80 % of the pane."""
        avail = getattr(self, "_available", 0)
        if avail <= 0:
            return
        m = self.surface.layout().contentsMargins()
        limit = max(60, min(560 - m.left() - m.right(), int(avail * 0.8) - m.left() - m.right()))
        fm = self.body.fontMetrics()
        widest = max((fm.horizontalAdvance(line) for line in (self.body.text() or " ").split("\n")), default=0)
        width = min(widest + 4, limit)
        if self.body.width() != width:
            self.body.setFixedWidth(width)


# -- the pane -------------------------------------------------------------------------------------------
class ChatPage(QWidget):
    repeat_requested = Signal(str)           # message id: speak it again
    open_browser = Signal(str)   # task id
    open_models = Signal()
    close_requested = Signal()
    visual_requested = Signal(str, str, int)  # message id, visual id, board view: a card was clicked
    mic_requested = Signal()
    keep_requested = Signal(str, str)         # message id, visual id: it goes into a note
    picture_requested = Signal(str, str)      # a picture of the vault inside a reply: its path, its words
    updates_requested = Signal()              # the page with every version of Arnold
    note_requested = Signal(str, str)         # a note this reply was given, its heading
    thoughts_requested = Signal(str)          # message id: show the way to this reply

    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("chatPane")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#chatPane {{ background: {theme.CHAT}; }}")
        self.s = services
        self.session = services.chat
        self.director = getattr(services, "speech", None)
        self._place = ""                         # the message an opened chat is held at while it is laid out
        self._bubbles: dict[str, MessageBubble] = {}
        self._dirty: set[str] = set()
        self._render_timer = QTimer(self)
        self._render_timer.setInterval(40)
        self._render_timer.timeout.connect(self._flush)
        self._heard_timer = QTimer(self)
        self._heard_timer.setInterval(45)
        self._heard_timer.timeout.connect(self._update_heard)
        self._heard_last: dict[str, Optional[int]] = {}
        self.submit = self.session.send      # replaced by the VisualController (adds visual context)
        self._drawing = ""                   # the reply a visual is being drawn for
        self._written = ""                   # how far it has come, in words
        self._globe_mode = "off"             # the web search mode the globe was last set for
        self._on_screen = ("", "", -1)       # message id, visual id, board view of the visual on the stage

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 14, 18, 16)
        outer.setSpacing(8)

        # title row: Chat ........ history, new, close (back in compact mode)
        self.btn_back = IconButton("back", "Back to Arnold (Esc)", size=QSize(32, 32))
        self.btn_back.hide()
        self.btn_back.clicked.connect(self.close_requested.emit)
        self.title = text_label("Chat")
        self.title.setFont(theme.ui_font(20, QFont.Weight.Medium))
        self.title.setStyleSheet(f"color: {theme.TEXT};")
        self.btn_history = IconButton("history", "History", size=QSize(32, 32))
        self.btn_history.clicked.connect(self._show_history)
        self.btn_new = IconButton("plus", "New chat", size=QSize(32, 32))
        self.btn_new.clicked.connect(lambda: self._new_chat())      # (the click's own "checked" took the chat out of its project)
        self.btn_close = IconButton("close", "Close chat (Esc)", size=QSize(32, 32))
        self.btn_close.clicked.connect(self.close_requested.emit)
        top = QHBoxLayout()
        top.setSpacing(4)
        top.addWidget(self.btn_back)
        top.addWidget(self.title)
        top.addStretch(1)
        for b in (self.btn_history, self.btn_new, self.btn_close):
            top.addWidget(b)
        outer.addLayout(top)

        # backend row: selector, status, load
        self.selector = Choice()
        self.selector.setMinimumWidth(110)
        self.selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selector.setMinimumContentsLength(8)
        self.selector.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.selector.activated.connect(self._on_selector)
        self.selector.setToolTip("Which model answers")
        self.status = Pill("", "idle")
        self.btn_load = button("Load", "primary", self._load_selected, "Load the selected local model")
        self.btn_load.hide()
        backend = QHBoxLayout()
        backend.setSpacing(6)
        backend.addWidget(self.selector, 1)
        backend.addWidget(self.status)
        backend.addWidget(self.btn_load)
        outer.addLayout(backend)
        self.status_detail = label("", "faint", rich=True)       # rich: "Open Models" is a link; names escaped
        self.status_detail.linkActivated.connect(lambda _href: self.open_models.emit())   # "Open Models"
        outer.addWidget(self.status_detail)
        rule = QFrame()
        rule.setFixedHeight(1)
        rule.setStyleSheet(f"background: {theme.HAIRLINE_SOFT};")
        outer.addWidget(rule)

        self.transcript = ScrollColumn(spacing=14)
        self.transcript.setStyleSheet("QScrollArea { background: transparent; border: none; }"
                                      " QWidget#scrollBody { background: transparent; }")
        self.transcript.box.setContentsMargins(0, 8, 6, 8)
        outer.addWidget(self.transcript, 1)
        self.jump = _Chip("Jump to latest")
        self.jump.hide()
        self.jump.clicked.connect(self._to_latest)
        outer.addWidget(self.jump, 0, Qt.AlignmentFlag.AlignHCenter)
        self.transcript.verticalScrollBar().valueChanged.connect(self._on_scroll)
        self.transcript.verticalScrollBar().rangeChanged.connect(self._on_range)
        self.transcript.width_changed.connect(self._fit_bubbles)
        self._follow = True

        # composer: [text ............ mic  browser  send/stop]
        self.composer = _ComposerFrame()
        comp = QHBoxLayout(self.composer)
        comp.setContentsMargins(12, 6, 8, 6)
        comp.setSpacing(4)
        self.input = Composer()
        self.input.setPlaceholderText("Message Arnold…")
        self.input.setTabChangesFocus(True)
        self.input.setStyleSheet(f"QPlainTextEdit {{ background: transparent; color: {theme.TEXT}; border: none; padding: 0px; }}")
        self.input.submit.connect(self._send)
        self.input.escape.connect(self._on_escape)
        self.input.installEventFilter(self)
        self.btn_mic = IconButton("mic", "Talk (Ctrl+Space)", size=QSize(34, 34))
        self.btn_mic.clicked.connect(self.mic_requested.emit)
        self.btn_browse = IconButton("browser", "Run this message as a browser task (you authorize it first)",
                                     size=QSize(34, 34))
        self.btn_browse.clicked.connect(self._propose_task)
        self.btn_search = IconButton("globe", "Search the web for this message", size=QSize(34, 34))
        self.btn_search.setCheckable(True)
        self.btn_search.toggled.connect(self._on_search_toggle)
        self.btn_send = IconButton("send", "Send (Enter)", size=QSize(34, 34))
        self.btn_send.clicked.connect(self._send)
        self.btn_stop = IconButton("stop", "Stop (Esc)", size=QSize(34, 34))
        self.btn_stop.clicked.connect(self._stop)
        self.btn_stop.hide()
        comp.addWidget(self.input, 1, Qt.AlignmentFlag.AlignVCenter)
        for b in (self.btn_mic, self.btn_search, self.btn_browse, self.btn_send, self.btn_stop):
            comp.addWidget(b, 0, Qt.AlignmentFlag.AlignBottom)
        outer.addWidget(self.composer)

        self.session.conversation_changed.connect(self._rebuild)
        self.session.message_added.connect(self._add_message)
        self.session.message_updated.connect(self._mark_dirty)
        self.session.busy_changed.connect(self._on_busy)
        self.session.visual_busy.connect(self._on_drawing)
        self.session.composer.written.connect(self._on_written)
        self.session.desk.changed.connect(self._say_pending)
        self.session.turn_ended.connect(self._reset_globe)      # also a turn answered at once, which is never busy
        self.s.runtime.state_changed.connect(lambda _s: self.refresh_backend())
        self.s.registry.changed.connect(self.refresh_backend)
        self.s.config.subscribe(self._on_config)
        if self.director is not None:
            self.director.heard_changed.connect(self._mark_dirty)
            self.director.speech_started.connect(lambda *_: self._heard_timer.start())
        self.refresh_backend()
        self._update_search_button()
        if hasattr(self.s, "web_search_changed"):
            self.s.web_search_changed.connect(self._update_search_button)
        self._rebuild()

    # -- compact mode ------------------------------------------------------------------------------
    def set_compact(self, compact: bool) -> None:
        self.btn_back.setVisible(compact)
        self.btn_close.setVisible(not compact)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self.input and event.type() in (event.Type.FocusIn, event.Type.FocusOut):
            self.composer.focused = self.input.hasFocus()
            self.composer.update()
        return super().eventFilter(obj, event)

    # -- backend selector ---------------------------------------------------------------------------
    def _on_config(self, key: str) -> None:
        if key.startswith("reasoning.") or key.startswith("identity"):
            self.refresh_backend()
        if key.startswith("search"):
            self._update_search_button()

    def refresh_backend(self) -> None:
        self.selector.blockSignals(True)
        self.selector.clear()
        selected = 0
        for choice in core_choices(self.s.config, self.s.registry):     # the Overview's CORE lists the same
            self.selector.addItem(choice.label, choice)
            if choice.kind == "off":
                self.selector.setItemData(self.selector.count() - 1, "No model", SHORT)
            elif choice.kind == "local":
                e = self.s.registry.get(choice.ident)
                self.selector.setItemData(self.selector.count() - 1, f"{short_name(display_name(e))} · {quant_of(e)}".rstrip(" ·"), SHORT)
            if choice.current:
                selected = self.selector.count() - 1
        self.selector.setCurrentIndex(selected)
        self.selector.blockSignals(False)
        self._update_status()

    def _load_selected(self) -> None:
        ok, message = self.s.load_local_model(self.s.config.get("reasoning.local.model_key", ""))
        if not ok:
            QMessageBox.warning(self, "Local model", as_text(message))
        self.refresh_backend()

    @staticmethod
    def _models_link(text: str) -> str:
        return f'<a href="models" style="color:{theme.FOCUS}; text-decoration:none;">{text}</a>'

    def _update_status(self) -> None:
        mode = self.s.config.get("reasoning.mode", "disabled")
        rt = self.s.runtime
        self.btn_load.setVisible(mode == "local" and rt.state not in ("starting", "loading", "ready", "stopping"))
        if mode == "disabled":
            self.status.set("Disabled", "idle")
            self.status_detail.setText("Reasoning is off. Choose a local model or an API profile to chat: "
                                       + self._models_link("Open Models"))
        elif mode == "local":
            entry = self.s.registry.get(self.s.config.get("reasoning.local.model_key", ""))
            whole = display_name(rt.model) if rt.model else (display_name(entry) if entry else "")
            name = short_name(whole) if whole else "no model"           # the whole one is a hover away
            self.status_detail.setToolTip(as_text(whole))
            state = rt.state
            if state == "ready":
                self.status.set("Ready", "ok")
                info = f"{name} on this computer · context {rt.n_ctx or '?'} tokens · loaded in {rt.load_seconds}s"
                placement = describe_placement(rt.load_info)
                if placement:
                    info += f" · {placement}"
                self.status_detail.setText(html.escape(info + " · nothing leaves this machine"))
            elif state in ("starting", "loading"):
                self.status.set("Loading", "busy")
                self.status_detail.setText(html.escape(f"Loading {name}…"))
            elif state == "failed":
                self.status.set("Failed", "bad")
                self.status_detail.setText(f"{html.escape(str(rt.error))}  ({self._models_link('Models')} → Downloaded "
                                           "to retry)")
            else:
                self.status.set("Not loaded", "warn")
                auto = self.s.config.get("general.autoload_model", True)
                self.status_detail.setText(html.escape(
                    f"{name} is not loaded. Press Load" + (" (the last model also loads at start-up; "
                                                           "Settings → General)." if auto else ".")))
        else:
            profile = self.s.config.active_api_profile()
            if profile:
                remembered = self.s.credentials.get(profile["id"], profile.get("base_url", ""))
                self.status.set("API · remote" if "localhost" not in profile.get("base_url", "") and
                                "127.0.0.1" not in profile.get("base_url", "") else "API · local server", "ok")
                share = "shared" if self.s.config.get("privacy.share_profile_with_api") else "not shared"
                self.status_detail.setText(html.escape(
                    f"{profile['name']} · {profile.get('base_url')} · model {profile.get('model')} · "
                    f"key {'available' if remembered else 'missing'} · your private profile is {share}"))
            else:
                self.status.set("API · no profile", "bad")
                self.status_detail.setText(html.escape("Add an API profile in Settings → Reasoning."))

    def _on_selector(self, index: int) -> None:
        choice = self.selector.itemData(index)
        ok, message = choose(self.s, "core", choice)
        if not ok:
            QMessageBox.warning(self, "Local model" if choice.kind == "local" else "Model", as_text(message))
        self.refresh_backend()

    # -- transcript ------------------------------------------------------------------------------------
    def _heard(self, message_id: str) -> Optional[int]:
        if self.director is None:
            return None
        return self.director.heard_until(message_id)

    def _rebuild(self) -> None:
        self._update_title()
        self.transcript.clear()
        self._bubbles.clear()
        conv = self.session.conversation
        if not conv.messages:
            hint = label("Off the record: nothing said here is remembered, learned or summed up. The chat stays in History until you "
                         "delete it." if conv.private else f"Talk or type to {self.s.brain.name}. Conversations stay on this computer and can be "
                         "reopened from History.", "muted")
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.transcript.add(hint)
        for message in conv.messages:
            self._add_message(message, scroll=False, animate=False)
        self._follow = True
        QTimer.singleShot(0, self._to_latest)

    # -- reply tools -------------------------------------------------------------------------------
    def _regenerate(self, message_id: str) -> None:
        text = self.session.prepare_regenerate(message_id)
        if not text:
            QToolTip.showText(QCursor.pos(), "Only Arnold's latest reply can be regenerated, when nothing is running.")
            return
        self.session.send(text)

    def _copy_debug(self, message_id: str) -> None:
        from ..core.debuglog import conversation_debug

        QGuiApplication.clipboard().setText(conversation_debug(self.s, self.session.conversation))
        QToolTip.showText(QCursor.pos(), "Copied the full conversation with a debug header")

    def _act(self, message_id: str, action: str) -> None:
        if not self.session.act(message_id, action):
            QToolTip.showText(QCursor.pos(), "That button only works on the latest reply, when nothing is running.")

    def _vault_picture(self, name: str):
        """The file of a picture a reply names. Only the vault is looked in: a reply can name no other file."""
        vault = getattr(self.s, "knowledge", None)
        if vault is None or not vault.ready:
            return None
        rel = pictures.where(vault.files, name)
        return vault.files.full(rel) if rel else None

    def _open_picture(self, name: str, words: str) -> None:
        rel = pictures.where(self.s.knowledge.files, name) if self._vault_picture(name) is not None else ""
        if rel:
            self.picture_requested.emit(rel, words)

    def _add_message(self, message: dict, scroll: bool = True, animate: bool = True) -> None:
        if not self._bubbles:
            self.transcript.clear()
        bubble = MessageBubble(message, self.s.brain.name, self._chat_title)
        bubble.earlier_chat.connect(self._open_earlier)
        bubble.unrelated.connect(self.session.not_related)
        bubble.offered.connect(self.session.take_offer)
        bubble.picked.connect(self._pick)
        bubble.authorize.connect(self._authorize_task)
        bubble.reject.connect(self._reject_task)
        bubble.watch.connect(self.open_browser.emit)
        bubble.show_visual.connect(self._request_visual)
        bubble.repeat.connect(self.repeat_requested.emit)
        bubble.regenerate.connect(self._regenerate)
        bubble.debug_copy.connect(self._copy_debug)
        bubble.act.connect(self._act)
        bubble.note.connect(self.note_requested.emit)
        bubble.keep.connect(self.keep_requested.emit)
        if message.get("role") == "assistant":
            bubble.body.look_in(self._vault_picture)
            bubble.picture.connect(self._open_picture)
            heard = self._heard(message["id"])
            if heard is not None:
                bubble.update_from(message, heard)
            bubble.at_work.doing = self.session.doing
            bubble.at_work.follow.connect(lambda mid=message["id"]: self.thoughts_requested.emit(mid))
            bubble.thoughts.connect(self.thoughts_requested.emit)
            bubble.has_thoughts = lambda mid=message["id"]: getattr(self.s, "mind", None) is not None and self.s.mind.of(mid) is not None
            bubble.at_work.can_answer = lambda: self.session.can_answer_now
            bubble.at_work.answer_now.connect(self.session.answer_now)
        self._bubbles[message["id"]] = bubble
        if message.get("role") == "assistant":
            bubble.visuals.dismissed.connect(lambda mid=message["id"]: self._dismiss_piece(mid))
            self._say_pending(message["id"])
        if message["id"] == self._on_screen[0]:
            bubble.visuals.set_on_screen(*self._on_screen[1:])
        bubble.fit_to(self._transcript_width())
        self.transcript.add(bubble)
        if animate and self.isVisible():
            animate_in(bubble)          # first appearance only: never on rebuild or reopen
        if scroll and self._follow:
            QTimer.singleShot(0, self._to_latest)

    def _chat_title(self, conversation_id: str) -> str:
        """The title of another chat; "" when it was deleted or is off the record."""
        chat = self.session.store.load(conversation_id) if conversation_id else None
        return "" if chat is None or chat.private else chat.title

    def _pick(self, say: str) -> None:
        if say:
            self.session.send(say)
        else:
            self.updates_requested.emit()

    def _open_earlier(self, conversation_id: str, message_id: str) -> None:
        """Open the chat a reply was told from, at the message it was told from."""
        if conversation_id != self.session.conversation.id and not (self._chat_title(conversation_id) and self.session.open(conversation_id)):
            QToolTip.showText(QCursor.pos(), "That chat is no longer there.")
            return
        self._follow, self._place = False, message_id       # (opening a chat goes to its end)
        QTimer.singleShot(0, lambda: self._show_message(message_id))
        QTimer.singleShot(PLACE_MS, self._stay)

    def _stay(self) -> None:
        self._place = ""

    def _show_message(self, message_id: str) -> None:
        bubble = self._bubbles.get(message_id)
        if bubble is not None:
            self.transcript.verticalScrollBar().setValue(max(0, bubble.y() - 8))

    def _transcript_width(self) -> int:
        m = self.transcript.box.contentsMargins()
        return self.transcript.viewport().width() - m.left() - m.right()

    def _fit_bubbles(self, _width: int = 0) -> None:
        avail = self._transcript_width()
        for bubble in self._bubbles.values():
            bubble.fit_to(avail)

    def _mark_dirty(self, message_id: str) -> None:
        self._dirty.add(message_id)
        if not self._render_timer.isActive():
            self._render_timer.start()

    def _flush(self) -> None:
        for message_id in list(self._dirty):
            bubble = self._bubbles.get(message_id)
            message = self.session.conversation.find(message_id)
            if bubble is not None and message is not None:
                bubble.update_from(message, self._heard(message_id) if bubble.role == "assistant" else None)
        self._dirty.clear()
        self._render_timer.stop()

    def _update_heard(self) -> None:
        """While a reply is being spoken, raise its text to full opacity in step with the voice."""
        d = self.director
        if d is None or d.utterance is None or d.utterance.finished:
            self._heard_timer.stop()
            if d is not None and d.utterance is not None:
                self._mark_dirty(d.utterance.message_id)
            return
        mid = d.utterance.message_id
        heard = d.heard_until(mid)
        if heard != self._heard_last.get(mid):
            self._heard_last[mid] = heard
            self._mark_dirty(mid)

    def _on_scroll(self, value: int) -> None:
        bar = self.transcript.verticalScrollBar()
        self._follow = abs(value - self._latest_value(bar.maximum())) <= T.layout.follow_tail_px
        self.jump.setVisible(not self._follow and self.session.busy)

    def _on_range(self, _lo: int, hi: int) -> None:
        if self._follow:
            self.transcript.verticalScrollBar().setValue(self._latest_value(hi))
        elif self._place:                        # the messages above it are still finding their height
            self._show_message(self._place)
        else:
            self.jump.setVisible(self.session.busy)

    def _latest_value(self, end: int) -> int:
        """Where following the conversation stops: the end, unless the latest reply is taller than the
        view; then its start, so it is read from the top instead of scrolled past while it streams."""
        if not self._bubbles:
            return end
        last = next(reversed(self._bubbles.values()))
        if last.role != "assistant" or last.parent() is None:
            return end
        return max(0, min(end, last.y() - 8))

    def _to_latest(self) -> None:
        bar = self.transcript.verticalScrollBar()
        bar.setValue(self._latest_value(bar.maximum()))

    def _request_visual(self, message_id: str, visual_id: str, panel: int) -> None:
        if self.session.conversation.find(message_id) is not None:
            self.visual_requested.emit(message_id, visual_id, panel)

    def set_on_screen(self, message_id: str, visual_id: str = "", panel: int = -1) -> None:
        """Which visual the stage shows: its card is lit (none with an empty id)."""
        before, self._on_screen = self._on_screen, (message_id, visual_id, panel)
        for mid in {before[0], message_id}:
            bubble = self._bubbles.get(mid)
            if bubble is not None:
                bubble.visuals.set_on_screen(*((visual_id, panel) if mid == message_id else ("", -1)))

    # -- actions ------------------------------------------------------------------------------------------
    def _send(self) -> None:
        if self.session.busy:
            return
        text = self.input.toPlainText().strip()
        if not text:
            return
        self.input.clear()
        self._follow = True
        self.submit(text)

    def _stop(self) -> None:
        self.session.stop()
        if self.director is not None:
            self.director.stop_speaking()

    def _on_escape(self) -> None:
        if self.session.busy or (self.director is not None and self.director.active):
            self._stop()
        else:
            self.close_requested.emit()

    def _on_busy(self, busy: bool) -> None:
        if busy:
            self._reset_globe()
        self.btn_send.setVisible(not busy)
        self.btn_stop.setVisible(busy)
        self.btn_browse.setEnabled(not busy)
        self.selector.setEnabled(not busy)
        if not busy:
            self._flush()
            self.jump.hide()

    def _on_drawing(self, busy: bool) -> None:
        """A visual for a reply is being drawn (or its pictures looked up): it has a card already."""
        message_id, type_id = self.session.visual_work() if busy else (self._drawing, "")
        if busy and self._drawing not in ("", message_id) and self._drawing in self._bubbles:
            self._bubbles[self._drawing].visuals.set_pending()
        self._drawing = message_id if busy else ""
        self._written = ""
        self._say_pending(message_id)

    def _on_written(self, message_id: str, count: int, last: str) -> None:
        """How far the visual being drawn has come."""
        if message_id == self._drawing:
            self._written = _so_far(count, last)
            self._say_pending(message_id)

    def _say_pending(self, message_id: str = "") -> None:
        """The card of a reply's visual that is on its way: the one being drawn now, else the one being prepared in the
        background ("" = of every reply)."""
        for mid in [message_id] if message_id else list(self._bubbles):
            bubble = self._bubbles.get(mid)
            if bubble is None:
                continue
            if mid == self._drawing:
                type_id = self.session.visual_work()[1]
                if type_id == "pictures":
                    bubble.visuals.set_pending("Looking for pictures…", "Wikimedia Commons")
                else:
                    form = visual_sketch.type_name(type_id) or "Choosing the best form"
                    bubble.visuals.set_pending("Drawing a visual…", f"{form} · {self._written}" if self._written else form)
                continue
            piece = self.session.desk.of_message(mid)
            if piece is None:
                bubble.visuals.set_pending()
                continue
            what = kind_words(piece.type_id)
            if piece.state == "working":
                bubble.visuals.set_pending(f"Preparing {_an(what)}", _so_far(piece.written, piece.last) or "In the background", True)
            else:
                bubble.visuals.set_pending(f"Next: {_an(what)}", "In the background, when the model is free", True)

    def _dismiss_piece(self, message_id: str) -> None:
        piece = self.session.desk.of_message(message_id)
        if piece is not None:
            self.session.desk.cancel(piece.id)

    def _on_search_toggle(self, on: bool) -> None:
        self._tell_globe()
        self.btn_search.active_tint = theme.FOCUS if on else None
        self.btn_search.update()

    def _update_search_button(self, *_args) -> None:
        mode = self.session._search_mode()          # the header switch, then Settings → Web search
        self.btn_search.setVisible(mode != "off")
        self.btn_search.setToolTip("Search the web for this message" if mode == "ask" else
                                   "Use web search in this message (on whenever Web search is on)")
        if mode != self._globe_mode:                # just switched on: the globe is on with it
            self._globe_mode = mode
            self.btn_search.setChecked(mode == "auto")
        self._tell_globe()

    def _reset_globe(self) -> None:
        """The globe applies to one message; then it is as it was: on with Web search, off when it asks for a search."""
        self.btn_search.setChecked(self.session._search_mode() == "auto")

    def _tell_globe(self) -> None:
        """With Web search on, the globe says whether this message may use it; in "only when I press the globe" it asks
        for a search."""
        mode, on = self.session._search_mode(), self.btn_search.isChecked()
        self.session.globe = on if mode == "auto" else None
        self.session.search_next = on and mode == "ask"

    def _new_chat(self, project_id: Optional[str] = None, private: bool = False) -> None:
        self.session.new_conversation(project_id, private)
        self.input.setFocus()

    def _off_record(self) -> None:
        if QMessageBox.question(self, "Off the record", "Take this chat off the record? What Arnold remembered from it is forgotten, and nothing "
                                "more is kept. The chat stays in History until you delete it. This cannot be undone.") == QMessageBox.StandardButton.Yes:
            self.session.go_off_record()

    def _show_history(self) -> None:
        menu = QMenu(self)
        self._fill_history(menu)
        menu.exec(self.btn_history.mapToGlobal(self.btn_history.rect().bottomLeft()))

    def _fill_history(self, menu: QMenu) -> None:
        """Projects (each a submenu with its chats), then chats without a project, then actions."""
        store = getattr(self.s, "projects", None)
        items = self.s.conversations.list()
        projects = store.list() if store is not None else []
        current = self.session.conversation

        def add_chat(target: QMenu, item: dict) -> None:
            when = item["updated"][:16].replace("T", " ")
            mark = "• " if item["id"] == current.id else ""
            quiet = "  ·  off the record" if item.get("private") else ""
            action = target.addAction(f"{mark}{item['title'][:48]}  —  {when}{quiet}")
            action.triggered.connect(lambda _c=False, cid=item["id"]: self.session.open(cid))

        if store is not None:
            head = menu.addAction("Projects")
            head.setEnabled(False)
            for project in projects:
                sub = menu.addMenu(project["name"])
                sub.addAction("New chat in this project").triggered.connect(
                    lambda _c=False, pid=project["id"]: self._new_chat(pid))
                chats = [i for i in items if i.get("project") == project["id"]][:30]
                if chats:
                    sub.addSeparator()
                for item in chats:
                    add_chat(sub, item)
                sub.addSeparator()
                sub.addAction("Rename…").triggered.connect(lambda _c=False, p=project: self._rename_project(p))
                sub.addAction("Instructions…").triggered.connect(
                    lambda _c=False, p=project: self._edit_instructions(p))
                sub.addAction("Delete project…").triggered.connect(lambda _c=False, p=project: self._delete_project(p))
            menu.addAction("New project…").triggered.connect(self._new_project)
            menu.addSeparator()
            head = menu.addAction("Recent chats")
            head.setEnabled(False)
        loose = [i for i in items if not i.get("project") or (store is not None and store.get(i["project"]) is None)]
        if not loose:
            menu.addAction("No saved conversations").setEnabled(False)
        for item in loose[:25]:
            add_chat(menu, item)
        menu.addSeparator()
        if store is not None and projects:
            move = menu.addMenu("Move this chat to")
            for project in projects:
                act = move.addAction(project["name"])
                act.setCheckable(True)
                act.setChecked(current.project == project["id"])
                act.triggered.connect(lambda _c=False, pid=project["id"]: self.session.move_to_project(pid))
            move.addSeparator()
            none = move.addAction("No project")
            none.setCheckable(True)
            none.setChecked(not current.project)
            none.triggered.connect(lambda _c=False: self.session.move_to_project(""))
        menu.addAction("New chat off the record").triggered.connect(lambda _c=False: self._new_chat(private=True))
        if not current.private:
            menu.addAction("Take this chat off the record…").triggered.connect(self._off_record)
        menu.addSeparator()
        menu.addAction("Delete this conversation").triggered.connect(self._delete_current)

    def _new_project(self) -> None:
        name, ok = QInputDialog.getText(self, "New project", "Project name:")
        if not ok or not name.strip():
            return
        try:
            project = self.s.projects.create(name)
        except ValueError as exc:
            QMessageBox.warning(self, "New project", as_text(str(exc)))
            return
        if self.session.conversation.messages:
            self._new_chat(project["id"])
        else:
            self.session.move_to_project(project["id"])

    def _rename_project(self, project: dict) -> None:
        name, ok = QInputDialog.getText(self, "Rename project", "Project name:", text=project["name"])
        if ok and name.strip():
            try:
                self.s.projects.update(project["id"], name=name)
            except ValueError as exc:
                QMessageBox.warning(self, "Rename project", as_text(str(exc)))
            self._update_title()

    def _edit_instructions(self, project: dict) -> None:
        text, ok = QInputDialog.getMultiLineText(
            self, f"Instructions · {project['name']}",
            "Arnold follows these in every chat of this project (sent to the model that answers):",
            project.get("instructions", ""))
        if ok:
            self.s.projects.update(project["id"], instructions=text)

    def _delete_project(self, project: dict) -> None:
        if QMessageBox.question(self, "Delete project",
                                f'Delete the project "{project["name"]}"? Its chats are kept, without a project.'
                                ) == QMessageBox.StandardButton.Yes:
            self.session.delete_project(project["id"])

    def _update_title(self) -> None:
        project = self.session.project
        name = "" if project is None else project["name"]
        quiet = " · off the record" if self.session.conversation.private else ""
        room = 12 if quiet else 22
        self.title.setText("Chat" + (f" · {name if len(name) <= room else name[:room - 1] + '…'}" if name else "") + quiet)
        self.title.setToolTip("" if project is None else as_text(f"Project: {project['name']}"))

    def _delete_current(self) -> None:
        if QMessageBox.question(self, "Delete conversation",
                                "Delete the current conversation from this computer?") == QMessageBox.StandardButton.Yes:
            self.session.delete_current()

    def _propose_task(self) -> None:
        text = self.input.toPlainText().strip()
        if not text:
            QMessageBox.information(self, "Browser task", "Type the goal of the browser task first, e.g. "
                                    "\"Find the latest Python release on python.org\".")
            return
        self.input.clear()
        self.session.propose_browser_task(text)

    def _authorize_task(self, task_id: str) -> None:
        ok, message = self.s.browser.authorize(task_id)
        if not ok:
            QMessageBox.warning(self, "Browser task", as_text(message))
            return
        self.open_browser.emit(task_id)

    def _reject_task(self, task_id: str) -> None:
        self.s.tasks.update(task_id, status=TS.REJECTED, error="Rejected by the user.")
