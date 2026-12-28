"""Arnold's visual system: palette tokens, typography and one stylesheet for every page.

Palette from ``UI Kit/ARNOLD_UI.md`` section 03: near-black canvas, surfaces separated by
value before borders, 1 px hairlines, cool accents reserved for focus and genuine
connectivity, red only for Arnold's thinking light (never in the chrome). Widgets opt into
variants through dynamic properties (``button.setProperty("variant", "primary")``), never
per-widget stylesheets. Visualizer colours live in ``ui/tuning.py``.
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

# surfaces
CANVAS = "#06080B"
SOFT_CENTER = "#0C131B"
RAIL = "#0C1015"
HEADER = "#080B0F"
CHAT = "#101419"
CARD = "#141A20"                  # a card on the chat's surface
INPUT = "#171C22"
RAISED = "#1A2027"
HAIRLINE = "#262D35"
HAIRLINE_SOFT = "#1B2128"
SELECTED = "#1C2A35"
SELECTED_EDGE = "#2C4658"
# text
TEXT = "#F1F4F7"
TEXT_2 = "#AFB9C3"
MUTED = "#8A949E"
FAINT = "#646E78"
# signals
FOCUS = "#9BDFFF"
CONNECTED = "#65D8E7"
WARN = "#E3B26A"
ERROR_TEXT = "#FF9C8A"
ERROR_SURFACE = "#221311"
ERROR_EDGE = "#5A2A24"
USER_BUBBLE = "#1A222B"

# kept for pages written against the previous palette
BG, SURFACE, SURFACE_2, NAV, BORDER = CANVAS, CHAT, INPUT, RAIL, HAIRLINE
PRIMARY, ACCENT, DANGER = FOCUS, CONNECTED, ERROR_TEXT
STATE_COLORS = {"ok": CONNECTED, "warn": WARN, "bad": ERROR_TEXT, "busy": FOCUS, "idle": FAINT, "unknown": FAINT}

FONT_FAMILIES = ["Segoe UI Variable Text", "Segoe UI", "Inter", "Helvetica Neue", "Arial"]
MONO_FAMILIES = ["Cascadia Mono", "Consolas", "Courier New"]

STYLESHEET = f"""
QWidget {{ color: {TEXT_2}; font-size: 14px; }}
QMainWindow, QWidget#page, QWidget#shell {{ background: {CANVAS}; }}
QWidget#pageInner {{ background: transparent; }}
QLabel[role="title"] {{ color: {TEXT}; font-size: 22px; font-weight: 500; }}
QLabel[role="subtitle"] {{ color: {TEXT}; font-size: 16px; font-weight: 500; }}
QLabel[role="section"] {{ color: {MUTED}; font-size: 12px; font-weight: 500; letter-spacing: 0.4px; }}
QLabel[role="muted"] {{ color: {TEXT_2}; }}
QLabel[role="faint"] {{ color: {MUTED}; font-size: 12px; }}
QLabel[role="error"] {{ color: {ERROR_TEXT}; }}
QLabel[role="pill"] {{ border-radius: 10px; padding: 2px 10px; color: {TEXT_2}; background: {RAISED};
    border: 1px solid {HAIRLINE}; font-size: 12px; }}
QLabel[role="pill"][state="ok"] {{ color: {CONNECTED}; border-color: #23484D; }}
QLabel[role="pill"][state="warn"] {{ color: {WARN}; border-color: #4A3B22; }}
QLabel[role="pill"][state="bad"] {{ color: {ERROR_TEXT}; border-color: {ERROR_EDGE}; background: {ERROR_SURFACE}; }}
QLabel[role="pill"][state="busy"] {{ color: {FOCUS}; border-color: {SELECTED_EDGE}; }}
QFrame#card, QFrame[role="card"] {{ background: {CHAT}; border: 1px solid {HAIRLINE}; border-radius: 16px; }}
QFrame[role="card"][selected="true"] {{ border: 1px solid {SELECTED_EDGE}; background: {SELECTED}; }}
QFrame[role="notice"] {{ background: {ERROR_SURFACE}; border: 1px solid {ERROR_EDGE}; border-radius: 10px; }}
QFrame[role="taskcard"] {{ background: {INPUT}; border: 1px solid {HAIRLINE}; border-radius: 14px; }}
QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {INPUT}; color: {TEXT}; border: 1px solid {HAIRLINE}; border-radius: 10px; padding: 7px 11px;
    selection-background-color: #2B4A5E; selection-color: {TEXT}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus,
QDoubleSpinBox:focus {{ border-color: {FOCUS}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {FAINT}; }}
QComboBox {{ padding-right: 30px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; border: none; width: 26px;
    margin-right: 4px; border-radius: 7px; }}
QComboBox::drop-down:hover {{ background: {RAISED}; }}
QSpinBox, QDoubleSpinBox {{ padding-right: 30px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right;
    width: 24px; height: 13px; margin: 4px 4px 0 0; border: none; border-radius: 5px; background: transparent; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right;
    width: 24px; height: 13px; margin: 0 4px 4px 0; border: none; border-radius: 5px; background: transparent; }}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::down-button:hover {{ background: {RAISED}; }}
QSpinBox::up-button:pressed, QDoubleSpinBox::up-button:pressed, QSpinBox::down-button:pressed,
QDoubleSpinBox::down-button:pressed {{ background: {SELECTED}; }}
QComboBox QAbstractItemView {{ background: {INPUT}; color: {TEXT}; selection-background-color: {SELECTED};
    border: 1px solid {HAIRLINE}; outline: 0; padding: 4px; }}
QPushButton {{ background: {INPUT}; color: {TEXT}; border: 1px solid {HAIRLINE}; border-radius: 10px;
    padding: 7px 16px; }}
QPushButton:hover {{ background: {RAISED}; border-color: #313A44; }}
QPushButton:pressed {{ background: #13181E; }}
QPushButton:focus {{ border-color: {FOCUS}; }}
QPushButton:disabled {{ background: #0F1318; color: {FAINT}; border-color: {HAIRLINE_SOFT}; }}
QPushButton[variant="primary"], QPushButton[variant="accent"] {{ background: {SELECTED}; color: #E3F6FF;
    border: 1px solid {SELECTED_EDGE}; font-weight: 500; }}
QPushButton[variant="primary"]:hover, QPushButton[variant="accent"]:hover {{ background: #223443; }}
QPushButton[variant="danger"] {{ background: {ERROR_SURFACE}; color: {ERROR_TEXT}; border: 1px solid {ERROR_EDGE}; }}
QPushButton[variant="danger"]:hover {{ background: #2C1815; }}
QPushButton[variant="link"] {{ background: transparent; border: none; color: {FOCUS}; padding: 2px 4px; }}
QPushButton[variant="link"]:hover {{ color: #C6ECFF; }}
QPushButton#recTile {{ background: {INPUT}; border: 1px solid {HAIRLINE_SOFT}; border-radius: 12px; text-align: left; }}
QPushButton#recTile:hover {{ background: {RAISED}; border-color: {SELECTED_EDGE}; }}
QPushButton[variant="primary"]:disabled, QPushButton[variant="accent"]:disabled,
QPushButton[variant="danger"]:disabled {{ background: #0F1318; color: {FAINT}; border-color: {HAIRLINE_SOFT}; }}
QToolButton {{ background: transparent; border: none; border-radius: 10px; color: {TEXT_2}; padding: 4px; }}
QToolButton:hover {{ background: {RAISED}; color: {TEXT}; }}
QCheckBox, QRadioButton {{ color: {TEXT_2}; spacing: 10px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 6px; border: 1px solid #3A444F;
    background: {INPUT}; }}
QCheckBox::indicator:hover {{ border-color: #55626F; }}
QCheckBox::indicator:checked {{ background: {FOCUS}; border-color: {FOCUS}; }}
QCheckBox::indicator:checked:hover {{ background: #B8E8FF; border-color: #B8E8FF; }}
QCheckBox::indicator:disabled {{ background: #0F1318; border-color: {HAIRLINE_SOFT}; }}
QTabWidget::pane {{ border: 1px solid {HAIRLINE}; border-radius: 10px; top: -1px; background: {CANVAS}; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 8px 16px; border: none;
    border-bottom: 2px solid transparent; margin-right: 4px; }}
QTabBar::tab:hover {{ color: {TEXT_2}; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {FOCUS}; }}
QListWidget, QTreeWidget, QTableWidget {{ background: {RAIL}; border: 1px solid {HAIRLINE}; border-radius: 14px;
    color: {TEXT_2}; outline: 0; alternate-background-color: #0F141A; padding: 6px; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 9px; margin: 1px 2px; }}
QTableWidget::item {{ padding: 4px 8px; }}
QListWidget::item:hover {{ background: #121820; }}
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected {{ background: {SELECTED};
    color: {TEXT}; }}
QHeaderView::section {{ background: {RAIL}; color: {MUTED}; border: none; border-bottom: 1px solid {HAIRLINE};
    padding: 8px 10px; }}
QProgressBar {{ background: {INPUT}; border: 1px solid {HAIRLINE}; border-radius: 6px; text-align: center;
    color: {TEXT}; min-height: 14px; }}
QProgressBar::chunk {{ background: #3A7FA0; border-radius: 5px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget#scrollBody {{ background: transparent; }}
QGroupBox {{ color: {TEXT}; font-weight: 500; border: 1px solid {HAIRLINE}; border-radius: 16px;
    margin-top: 22px; padding: 24px 22px 20px 22px; background: #0B0F13; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 18px; padding: 0 6px; color: {TEXT_2}; }}
QGroupBox[attention="true"] {{ border: 1px solid #FBBF24; background: #15130C; }}
QGroupBox[attention="true"]::title {{ color: #FBBF24; }}
QToolTip {{ background: {INPUT}; color: {TEXT}; border: 1px solid {HAIRLINE}; padding: 6px 10px;
    border-radius: 8px; }}
QMenu {{ background: #11161C; border: 1px solid {HAIRLINE}; border-radius: 14px; padding: 6px; }}
QMenu::item {{ padding: 8px 20px 8px 12px; border-radius: 9px; color: {TEXT_2}; }}
QMenu::item:selected {{ background: {SELECTED}; color: {TEXT}; }}
QMenu::item:disabled {{ color: {FAINT}; }}
QMenu::separator {{ height: 1px; background: {HAIRLINE}; margin: 5px 8px; }}
QSplitter::handle {{ background: {HAIRLINE}; }}
QSplitter#gapSplit::handle {{ background: transparent; }}
QMessageBox, QDialog {{ background: #0E1216; }}
QSlider::groove:horizontal {{ height: 4px; background: {HAIRLINE}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: {TEXT_2}; }}
QSlider::sub-page:horizontal {{ background: #3A7FA0; border-radius: 2px; }}
QStatusBar {{ background: {RAIL}; color: {MUTED}; border-top: 1px solid {HAIRLINE}; }}
"""


def ui_font(pixel_size: int = 14, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPixelSize(pixel_size)
    font.setWeight(weight)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def mono_font(pixel_size: int = 13) -> QFont:
    """The letters of code: every one as wide as the next."""
    font = QFont()
    font.setFamilies(MONO_FAMILIES)
    font.setPixelSize(pixel_size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def number_font(pixel_size: int = 14, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """The same letters with digits of one width: a live value does not wobble and columns line up."""
    font = ui_font(pixel_size, weight)
    font.setFeature(QFont.Tag("tnum"), 1)
    return font


def glyph_rules() -> str:
    """Stylesheet rules that point at the generated SVG glyphs (minimal chevrons, the checkmark)."""
    from .polish import glyph_url

    return f"""
QComboBox::down-arrow {{ image: url({glyph_url("down.svg")}); width: 12px; height: 12px; }}
QComboBox::down-arrow:disabled {{ image: url({glyph_url("down-off.svg")}); }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({glyph_url("up.svg")}); width: 10px; height: 10px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({glyph_url("down.svg")}); width: 10px; height: 10px; }}
QSpinBox::up-arrow:disabled, QDoubleSpinBox::up-arrow:disabled, QSpinBox::up-arrow:off,
QDoubleSpinBox::up-arrow:off {{ image: url({glyph_url("up-off.svg")}); }}
QSpinBox::down-arrow:disabled, QDoubleSpinBox::down-arrow:disabled, QSpinBox::down-arrow:off,
QDoubleSpinBox::down-arrow:off {{ image: url({glyph_url("down-off.svg")}); }}
QCheckBox::indicator:checked {{ image: url({glyph_url("check.svg")}); }}
"""


def apply(app: QApplication) -> None:
    """Install the style, palette, font and stylesheet. Idempotent: setting a stylesheet re-polishes
    every existing widget (cost grows with the widget count), so an identical theme is not re-applied."""
    from .polish import install

    sheet = STYLESHEET + glyph_rules()
    if app.property("arnoldThemeSheet") == sheet:
        return
    install(app)                       # pill scrollbars that fade, wheel guard (idempotent)
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(CANVAS))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(INPUT))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#0F141A"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(INPUT))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor(INPUT))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#2B4A5E"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Link, QColor(FOCUS))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(FAINT))
    app.setPalette(palette)
    app.setFont(ui_font(14))
    app.setStyleSheet(sheet)
    app.setProperty("arnoldThemeSheet", sheet)


def repolish(widget) -> None:
    """Re-apply the stylesheet after changing a dynamic property."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
