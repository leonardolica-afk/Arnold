"""Model-family emblems: the family's monochrome logo (assets/brands, lobe-icons, MIT; see NOTICE.txt)
in light silver on a dark-glass badge, larger than the UI icons around it.

The family comes from the model's names (repo id, file name, architecture). A family without a logo in the folder shows the
first letter of its name in the same silver: no logo is made up, and two such models can still be told apart.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from . import icons, theme

ASSETS = Path(__file__).resolve().with_name("assets") / "brands"
SILVER = "#D5DBE2"

# (logo file, pattern on the lower-cased names), first match wins: llava before llama, the model family
# before the publisher ("huihui-ai/Huihui-Qwen3..." is Qwen).
_RULES = [
    ("llava", r"llava"),
    ("qwen", r"qwen|qwq"),
    ("deepseek", r"deepseek"),
    ("gemma", r"gemma"),
    ("mistral", r"mistral|mixtral|devstral|magistral|codestral|ministral|pixtral"),
    ("nvidia", r"nemotron|nvidia"),
    ("nousresearch", r"hermes|nousresearch"),
    ("meta", r"llama|meta-llama|muse-?glimmer|meta-models"),
    ("microsoft", r"(?<![a-z])phi(?:-?\d|mo?e)?(?![a-z])|microsoft"),
    ("openai", r"gpt-oss|whisper|openai"),
    ("flux", r"(?<![a-z])flux"),
    ("stability", r"stable-?diffusion|sdxl|(?<![a-z])sd3|stabilityai|stablelm"),
    ("ibm", r"granite|ibm-"),
    ("cohere", r"command-?r|c4ai|(?<![a-z])aya(?![a-z])|cohere"),
    ("zhipu", r"(?<![a-z])glm|chatglm|zhipu|thudm"),
    ("internlm", r"internlm|internvl"),
    ("yi", r"01-ai|(?:^|[/_-])yi-"),
    ("kimi", r"kimi|moonshot"),
    ("minimax", r"minimax"),
    ("liquid", r"(?<![a-z])lfm\d|liquidai"),
    ("lg", r"exaone|lgai"),
    ("ai2", r"olmo|allenai|tulu"),
    ("xai", r"grok|xai-"),
    ("baichuan", r"baichuan"),
    ("hunyuan", r"hunyuan|tencent"),
    ("stepfun", r"stepfun|(?<![a-z])step-?\d"),
    ("skywork", r"skywork"),
    ("huggingface", r"smollm|huggingfacetb"),
    ("ai21", r"jamba|ai21"),
    ("arcee", r"arcee|(?<![a-z])afm-?\d|trinity"),
    ("apple", r"openelm|(?<![a-z])apple/"),
    ("baidu", r"ernie|baidu"),
    ("bytedance", r"seed-?oss|seed-?coder|bytedance|ui-tars"),
    ("dbrx", r"dbrx|databricks"),
    ("dolphin", r"dolphin"),
    ("deepcogito", r"cogito"),
    ("antgroup", r"inclusionai|(?<![a-z])(?:ling|ring)-(?:\d|mini|lite|flash|plus)"),
    ("kwaipilot", r"kwaipilot|kat-(?:coder|dev)"),
    ("lightricks", r"(?<![a-z])ltx|lightricks"),
    ("longcat", r"longcat"),
    ("menlo", r"(?<![a-z])jan-|menlo"),
    ("perplexity", r"r1-1776|perplexity"),
    ("reka", r"(?<![a-z])reka"),
    ("rwkv", r"rwkv"),
    ("sakana", r"sakana|tinyswallow"),
    ("snowflake", r"arctic|snowflake"),
    ("tii", r"falcon|tiiuae"),
    ("upstage", r"(?<![a-z])solar|upstage"),
    ("xiaomimimo", r"(?<![a-z])mimo|xiaomi"),
    ("sensenova", r"sensenova"),
    ("fishaudio", r"fish-?(?:speech|audio)"),
    ("myshell", r"melo-?tts|openvoice|myshell"),
    ("suno", r"(?<![a-z])bark(?![a-z])|suno"),
    ("jina", r"(?<![a-z])jina"),
    ("codegeex", r"codegeex"),
    ("kolors", r"kolors"),
    ("briaai", r"(?<![a-z])bria"),
    ("bilibili", r"index-?tts|bilibili"),
    ("google", r"(?<![a-z])(?:flan|t5|embeddinggemma)(?![a-z])"),
    ("cerebras", r"cerebras"),
    ("essentialai", r"essentialai|(?<![a-z])rnj"),
]
_COMPILED = [(name, re.compile(rx)) for name, rx in _RULES]


@lru_cache(maxsize=2048)
def _first(text: str) -> Optional[str]:
    best = None
    for order, (name, rx) in enumerate(_COMPILED):
        m = rx.search(text)
        if m and (ASSETS / f"{name}.svg").exists() and (best is None or (m.start(), order) < best[:2]):
            best = (m.start(), order, name)
    return best[2] if best else None


def brand_for(model: dict) -> Optional[str]:
    """The logo name for a model (library entry, Hub result or pick), or None. The maker named first
    in the model's name wins ("DeepSeek-R1-Distill-Qwen-14B" is DeepSeek's, "Huihui-Qwen3" is Qwen);
    the architecture decides only when the name names no maker (a fine-tune keeps its base's
    architecture: "qwen2" says nothing about who made "DeepSeek-R1-Distill-Qwen")."""
    names = " ".join(str(model.get(k) or "") for k in ("id", "repo_id", "filename", "name")).lower()
    return _first(names) or _first(str(model.get("architecture") or "").lower())


def letter_for(model: dict) -> str:
    """What stands for a family without a logo: the first letter of its short name ("K" for Kokoro)."""
    from ..models.names import short_name

    name = str(model.get("filename") or model.get("id") or model.get("repo_id") or model.get("name") or "")
    return next((c.upper() for c in short_name(name) if c.isalnum()), "") if name else ""


def paint_mark(p: QPainter, model: dict, box: QRectF, color: str, dpr: float, share: float = 1.0) -> bool:
    """The family's logo or its letter inside ``box``; False when the model has no name at all."""
    brand = brand_for(model)
    pic = logo_pixmap(brand, max(1, round(box.width() * share)), color, dpr) if brand else None
    if pic is not None:
        side = pic.width() / pic.devicePixelRatio()
        p.drawPixmap(QPointF(box.center().x() - side / 2, box.center().y() - side / 2), pic)
        return True
    letter = letter_for(model)
    if letter:
        p.setFont(theme.ui_font(max(9, round(box.height() * 0.84)), QFont.Weight.DemiBold))
        p.setPen(QColor(color))
        p.drawText(box.adjusted(-4, -4, 4, 4), Qt.AlignmentFlag.AlignCenter, letter)
    return bool(letter)


@lru_cache(maxsize=512)
def logo_pixmap(name: str, size: int, color: str = SILVER, dpr: float = 1.0) -> Optional[QPixmap]:
    """The logo rendered in one colour, alpha kept (cached per size and colour)."""
    from PySide6.QtSvg import QSvgRenderer

    path = ASSETS / f"{name}.svg"
    try:
        data = path.read_text(encoding="utf-8").replace("currentColor", "#FFFFFF")
    except OSError:
        return None
    renderer = QSvgRenderer(QByteArray(data.encode("utf-8")))
    if not renderer.isValid():
        return None
    px = max(1, int(round(size * dpr)))
    img = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(0, 0, px, px))
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(img.rect(), QColor(color))
    p.end()
    pm = QPixmap.fromImage(img)
    pm.setDevicePixelRatio(dpr)
    return pm


class BrandBadge(QWidget):
    """A rounded dark-glass tile with the family logo in silver (or the category icon in its colour)."""

    def __init__(self, model: dict, cat: str = "conversational", cat_color: str = theme.MUTED, size: int = 52,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.model, self.brand = model, brand_for(model)
        self.cat, self.cat_color = cat, cat_color
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        if self.brand:
            self.setToolTip(self.brand.title())

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.size()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        grad = QLinearGradient(r.topLeft(), r.bottomRight())
        grad.setColorAt(0.0, QColor(255, 255, 255, 16))
        grad.setColorAt(1.0, QColor(255, 255, 255, 4))
        p.setBrush(QColor("#0F141B"))
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        radius = r.width() * 0.26
        p.drawRoundedRect(r, radius, radius)
        p.setBrush(grad)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(r, radius, radius)
        side = int(r.width() * (0.56 if self.brand else 0.42))
        x = (self.width() - side) / 2
        y = (self.height() - side) / 2
        if paint_mark(p, self.model, QRectF(x, y, side, side), SILVER, self.devicePixelRatioF()):
            return
        from .kit import CategoryBadge

        icons.icon(CategoryBadge.ICONS.get(self.cat, "chat"), self.cat_color, side).paint(p, int(x), int(y), side, side)
