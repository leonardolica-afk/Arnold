"""Arnold's visual system: palette, type, corners, spacing and one stylesheet for every page.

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
RAIL = "#0A0E12"                   # the frame around a page: rail and header are one piece
HEADER = "#0A0E12"
CHAT = "#101419"
CARD = "#141A20"                  # a card on the chat's surface
INPUT = "#171C22"
RAISED = "#1A2027"
PANEL = "#0C1116"                 # a group of rows, a list, a card on the canvas
BUTTON = "#1E252D"                # what is pressed, at rest
PRIMARY_FILL = "#254254"          # the one thing to press
SWITCH_ON = "#3F9CC4"
HAIRLINE = "#262D35"
HAIRLINE_SOFT = "#1B2128"
SELECTED = "#1C2A35"
SELECTED_EDGE = "#2C4658"
# text: pure white belongs to the name of a page (its H1) and to nothing else. All the rest is gray in four steps, soft on the
# near-black so that an hour of reading does not tire the eyes; size and weight say what comes first. TEXT and
# TEXT_2 keep a contrast of 5 and more on every surface, MUTED 4 and more, FAINT is for what is only looked for.
TITLE_INK = "#FFFFFF"             # the name of a page
TEXT = "#C0C5CA"                  # what is read: headings, values, replies
TEXT_2 = "#989EA4"                # what explains it
MUTED = "#82888F"                 # labels, notes
FAINT = "#666C73"                 # there when looked for
INK_ON_FILL = "#C9DCE6"           # words on the one button to press
# signals
FOCUS = "#9BDFFF"
CONNECTED = "#65D8E7"
WARN = "#E3B26A"
ERROR_TEXT = "#FF9C8A"
ERROR_SURFACE = "#221311"
ERROR_EDGE = "#5A2A24"
GOOD, BAD = "#5FD39A", "#FF8F8F"   # a state, always beside its word (the visuals use the same two)
GLOW = "#58B4DA"                  # what is lit: a filled bar, a chosen edge
USER_BUBBLE = "#1A222B"

# kept for pages written against the previous palette
BG, SURFACE, SURFACE_2, NAV, BORDER = CANVAS, CHAT, INPUT, RAIL, HAIRLINE
PRIMARY, ACCENT, DANGER = FOCUS, CONNECTED, ERROR_TEXT
STATE_COLORS = {"ok": CONNECTED, "warn": WARN, "bad": ERROR_TEXT, "busy": FOCUS, "idle": FAINT, "unknown": FAINT}

# type: Arnold's own letters first (typeface.py), then what the system has
FONT_FAMILIES = ["Hubot Sans", "Segoe UI Variable Text", "Segoe UI", "Inter", "Helvetica Neue", "Arial"]
MONO_FAMILIES = ["JetBrains Mono", "Cascadia Mono", "Consolas", "Courier New"]
MONO_CSS = ", ".join(f"'{name}'" for name in MONO_FAMILIES) + ", monospace"
TITLE, HEADING, LEAD, BODY, SMALL, TINY = 24, 18, 15, 14, 12, 11
# corners: four, and what lies inside another shape gets the next smaller one
R_MARK, R_CONTROL, R_CARD, R_SHEET = 6, 8, 12, 16
# distances: steps of four, wider the further apart two things are in meaning
GAP_XS, GAP_S, GAP_M, GAP_L, GAP_XL, GAP_XXL = 4, 8, 12, 16, 24, 32
PAGE = (32, 26, 32, 22)           # around every page: left, top, right, bottom

STYLESHEET = f"""
QWidget {{ color: {TEXT_2}; font-size: {BODY}px; }}
QMainWindow, QWidget#page, QWidget#shell {{ background: {CANVAS}; }}
QWidget#pageInner {{ background: transparent; }}
QLabel[role="title"] {{ color: {TITLE_INK}; font-size: {TITLE}px; font-weight: 600; letter-spacing: -0.3px; }}
QLabel[role="subtitle"] {{ color: {TEXT}; font-size: {HEADING}px; font-weight: 600; letter-spacing: -0.1px; }}
QLabel[role="heading"] {{ color: {TEXT}; font-size: {LEAD}px; font-weight: 500; }}
QLabel[role="section"] {{ color: {MUTED}; font-size: 13px; font-weight: 500; }}
QLabel[role="muted"] {{ color: {TEXT_2}; }}
QLabel[role="faint"] {{ color: {MUTED}; font-size: {SMALL}px; }}
QLabel[role="error"] {{ color: {ERROR_TEXT}; }}
QLabel[role="pill"] {{ border-radius: 10px; padding: 2px 9px; min-height: 16px; color: {TEXT_2}; background: {RAISED};
    border: none; font-size: {SMALL}px; font-weight: 500; }}
QLabel[role="pill"][state="ok"] {{ color: {CONNECTED}; background: #10262A; }}
QLabel[role="pill"][state="warn"] {{ color: {WARN}; background: #2A2215; }}
QLabel[role="pill"][state="bad"] {{ color: {ERROR_TEXT}; background: {ERROR_SURFACE}; }}
QLabel[role="pill"][state="busy"] {{ color: {FOCUS}; background: {SELECTED}; }}
QFrame#card, QFrame[role="card"] {{ background: {PANEL}; border: 1px solid {HAIRLINE_SOFT}; border-radius: {R_CARD}px; }}
QFrame[role="card"][selected="true"] {{ border: 1px solid {SELECTED_EDGE}; background: {SELECTED}; }}
QFrame[role="notice"] {{ background: {ERROR_SURFACE}; border: 1px solid {ERROR_EDGE}; border-radius: {R_CONTROL}px; }}
QFrame[role="taskcard"] {{ background: {INPUT}; border: 1px solid {HAIRLINE_SOFT}; border-radius: {R_CARD}px; }}
QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {INPUT}; color: {TEXT}; border: 1px solid {HAIRLINE}; border-radius: {R_CONTROL}px; padding: 7px 11px;
    selection-background-color: #2B4A5E; selection-color: {TEXT}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{ min-height: 18px; }}
QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover {{ border-color: #333C46; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus,
QDoubleSpinBox:focus {{ border-color: {FOCUS}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {FAINT}; }}
QComboBox {{ padding-right: 30px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; border: none; width: 24px;
    margin-right: 4px; border-radius: {R_MARK}px; }}
QSpinBox, QDoubleSpinBox {{ padding-right: 30px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right;
    width: 24px; height: 13px; margin: 4px 4px 0 0; border: none; border-radius: 4px; background: transparent; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right;
    width: 24px; height: 13px; margin: 0 4px 4px 0; border: none; border-radius: 4px; background: transparent; }}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::down-button:hover {{ background: #242C35; }}
QSpinBox::up-button:pressed, QDoubleSpinBox::up-button:pressed, QSpinBox::down-button:pressed,
QDoubleSpinBox::down-button:pressed {{ background: {SELECTED}; }}
QComboBox QAbstractItemView {{ background: {INPUT}; color: {TEXT}; selection-background-color: {SELECTED};
    border: 1px solid {HAIRLINE}; outline: 0; padding: 4px; }}
QPushButton {{ background: {BUTTON}; color: {TEXT}; border: 1px solid {BUTTON}; border-radius: {R_CONTROL}px;
    padding: 7px 15px; min-height: 18px; font-weight: 500; }}
QPushButton:hover {{ background: #28313B; border-color: #28313B; }}
QPushButton:pressed {{ background: #171D24; border-color: #171D24; }}
QPushButton:focus {{ border-color: {FOCUS}; }}
QPushButton:disabled {{ background: #10151A; color: {FAINT}; border-color: #10151A; }}
QPushButton[variant="primary"], QPushButton[variant="accent"] {{ background: {PRIMARY_FILL}; color: {INK_ON_FILL};
    border: 1px solid {PRIMARY_FILL}; }}
QPushButton[variant="primary"]:hover, QPushButton[variant="accent"]:hover {{ background: #2E5268; border-color: #2E5268; }}
QPushButton[variant="primary"]:pressed, QPushButton[variant="accent"]:pressed {{ background: #1B3240; border-color: #1B3240; }}
QPushButton[variant="primary"]:focus, QPushButton[variant="accent"]:focus {{ border-color: {FOCUS}; }}
QPushButton[variant="quiet"] {{ background: transparent; border-color: transparent; color: {TEXT_2}; }}
QPushButton[variant="quiet"]:hover {{ background: {BUTTON}; color: {TEXT}; }}
QPushButton[variant="danger"] {{ background: {ERROR_SURFACE}; color: {ERROR_TEXT}; border: 1px solid {ERROR_SURFACE}; }}
QPushButton[variant="danger"]:hover {{ background: #331C18; border-color: #331C18; }}
QPushButton[variant="link"] {{ background: transparent; border: none; color: {FOCUS}; padding: 2px 0; min-height: 0; }}
QPushButton[variant="link"]:hover {{ color: #C6ECFF; }}
QPushButton#recTile {{ background: {INPUT}; border: 1px solid {HAIRLINE_SOFT}; border-radius: {R_CONTROL}px; text-align: left;
    font-weight: 400; }}
QPushButton#recTile:hover {{ background: {RAISED}; border-color: {SELECTED_EDGE}; }}
QPushButton[variant="primary"]:disabled, QPushButton[variant="accent"]:disabled,
QPushButton[variant="danger"]:disabled {{ background: #10151A; color: {FAINT}; border-color: #10151A; }}
QToolButton {{ background: transparent; border: none; border-radius: {R_CONTROL}px; color: {TEXT_2}; padding: 4px; }}
QToolButton:hover {{ background: {RAISED}; color: {TEXT}; }}
QCheckBox, QRadioButton {{ color: {TEXT_2}; spacing: 10px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid #3A444F;
    background: {INPUT}; }}
QCheckBox::indicator:hover {{ border-color: #55626F; }}
QCheckBox::indicator:checked {{ background: {FOCUS}; border-color: {FOCUS}; }}
QCheckBox::indicator:checked:hover {{ background: #B8E8FF; border-color: #B8E8FF; }}
QCheckBox::indicator:disabled {{ background: #0F1318; border-color: {HAIRLINE_SOFT}; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {HAIRLINE_SOFT}; top: -1px; background: transparent; }}
QTabWidget::tab-bar {{ left: 0; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 9px 1px 10px 1px; border: none; font-weight: 500;
    border-bottom: 2px solid transparent; margin-right: 26px; }}
QTabBar::tab:hover {{ color: {TEXT_2}; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {FOCUS}; }}
QPlainTextEdit[readOnly="true"] {{ background: {PANEL}; border-color: {HAIRLINE_SOFT}; border-radius: {R_CARD}px; }}
QListWidget, QTreeWidget, QTableWidget {{ background: {PANEL}; border: 1px solid {HAIRLINE_SOFT}; border-radius: {R_CARD}px;
    color: {TEXT_2}; outline: 0; alternate-background-color: #0F141A; padding: 5px; }}
QListWidget::item {{ padding: 8px 10px; border-radius: {R_MARK}px; margin: 1px 0; }}
QTableWidget::item {{ padding: 4px 8px; }}
QListWidget::item:hover {{ background: #131A21; }}
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected {{ background: {SELECTED};
    color: {TEXT}; }}
QListWidget#sectionNav {{ background: transparent; border: none; padding: 0; }}
QListWidget#sectionNav::item {{ padding: 8px 12px; border-radius: {R_CONTROL}px; margin: 1px 0; }}
QHeaderView::section {{ background: transparent; color: {MUTED}; border: none; border-bottom: 1px solid {HAIRLINE_SOFT};
    padding: 8px 10px; font-size: {SMALL}px; font-weight: 500; }}
QHeaderView {{ background: transparent; border: none; }}
QProgressBar {{ background: {RAISED}; border: none; border-radius: 6px; text-align: center;
    color: {TEXT}; min-height: 12px; font-size: {TINY}px; }}
QProgressBar::chunk {{ background: #3A7FA0; border-radius: 6px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget#scrollBody {{ background: transparent; }}
QGroupBox {{ color: {TEXT}; font-size: {LEAD}px; font-weight: 600; border: 1px solid {HAIRLINE_SOFT}; border-radius: {R_CARD}px;
    margin-top: 32px; padding: 4px 0 4px 0; background: {PANEL}; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; left: 1px; top: 2px; padding: 0; color: {TEXT}; }}
QGroupBox[bare="true"] {{ margin-top: 0; }}
QGroupBox[attention="true"] {{ border: 1px solid {WARN}; background: #15130C; }}
QGroupBox[attention="true"]::title {{ color: {WARN}; }}
QToolTip {{ background: {INPUT}; color: {TEXT}; border: 1px solid {HAIRLINE}; padding: 6px 10px;
    border-radius: {R_CONTROL}px; }}
QMenu {{ background: #12171D; border: 1px solid {HAIRLINE}; border-radius: {R_CARD}px; padding: 5px; }}
QMenu::item {{ padding: 7px 20px 7px 10px; border-radius: {R_MARK}px; color: {TEXT_2}; }}
QMenu::item:selected {{ background: {SELECTED}; color: {TEXT}; }}
QMenu::item:disabled {{ color: {FAINT}; }}
QMenu::separator {{ height: 1px; background: {HAIRLINE}; margin: 5px 6px; }}
QSplitter::handle {{ background: {HAIRLINE_SOFT}; }}
QSplitter#gapSplit::handle {{ background: transparent; }}
QMessageBox, QDialog {{ background: #0E1216; }}
QSlider::groove:horizontal {{ height: 4px; background: {HAIRLINE}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: {TEXT}; }}
QSlider::sub-page:horizontal {{ background: #3A7FA0; border-radius: 2px; }}
QStatusBar {{ background: {RAIL}; color: {MUTED}; border-top: 1px solid {HAIRLINE_SOFT}; }}
"""


def ui_font(pixel_size: int = 14, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPixelSize(pixel_size)
    font.setWeight(weight)
    font.setFeature(QFont.Tag("ss01"), 1)      # as in the visuals; letters that do not know it ignore it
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
    from . import typeface
    from .polish import install

    typeface.install()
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
    app.setFont(ui_font(BODY))
    app.setStyleSheet(sheet)
    app.setProperty("arnoldThemeSheet", sheet)


def repolish(widget) -> None:
    """Re-apply the stylesheet after changing a dynamic property."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
