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
QFrame#card, QFrame[role="card"] {{ background: {CHAT}; border: 1px solid {HAIRLINE}; border-radius: 12px; }}
QFrame[role="card"][selected="true"] {{ border: 1px solid {SELECTED_EDGE}; background: {SELECTED}; }}
QFrame[role="notice"] {{ background: {ERROR_SURFACE}; border: 1px solid {ERROR_EDGE}; border-radius: 10px; }}
QFrame[role="taskcard"] {{ background: {INPUT}; border: 1px solid {HAIRLINE}; border-radius: 12px; }}
QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {INPUT}; color: {TEXT}; border: 1px solid {HAIRLINE}; border-radius: 8px; padding: 6px 9px;
    selection-background-color: #2B4A5E; selection-color: {TEXT}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus,
QDoubleSpinBox:focus {{ border-color: {FOCUS}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {FAINT}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {INPUT}; color: {TEXT}; selection-background-color: {SELECTED};
    border: 1px solid {HAIRLINE}; outline: 0; padding: 4px; }}
QPushButton {{ background: {INPUT}; color: {TEXT}; border: 1px solid {HAIRLINE}; border-radius: 8px;
    padding: 6px 14px; }}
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
QPushButton[variant="primary"]:disabled, QPushButton[variant="accent"]:disabled,
QPushButton[variant="danger"]:disabled {{ background: #0F1318; color: {FAINT}; border-color: {HAIRLINE_SOFT}; }}
QToolButton {{ background: transparent; border: none; border-radius: 8px; color: {TEXT_2}; padding: 4px; }}
QToolButton:hover {{ background: {RAISED}; color: {TEXT}; }}
QCheckBox, QRadioButton {{ color: {TEXT_2}; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid #3A444F;
    background: {INPUT}; }}
QCheckBox::indicator:checked {{ background: {SELECTED_EDGE}; border-color: {FOCUS}; }}
QTabWidget::pane {{ border: 1px solid {HAIRLINE}; border-radius: 10px; top: -1px; background: {CANVAS}; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 8px 16px; border: none;
    border-bottom: 2px solid transparent; margin-right: 4px; }}
QTabBar::tab:hover {{ color: {TEXT_2}; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {FOCUS}; }}
QListWidget, QTreeWidget, QTableWidget {{ background: {RAIL}; border: 1px solid {HAIRLINE}; border-radius: 10px;
    color: {TEXT_2}; outline: 0; alternate-background-color: #0F141A; padding: 2px; }}
QListWidget::item {{ padding: 7px 8px; border-radius: 6px; margin: 1px 2px; }}
QListWidget::item:hover {{ background: #121820; }}
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected {{ background: {SELECTED};
    color: {TEXT}; }}
QHeaderView::section {{ background: {RAIL}; color: {MUTED}; border: none; border-bottom: 1px solid {HAIRLINE};
    padding: 6px; }}
QProgressBar {{ background: {INPUT}; border: 1px solid {HAIRLINE}; border-radius: 6px; text-align: center;
    color: {TEXT}; min-height: 14px; }}
QProgressBar::chunk {{ background: #3A7FA0; border-radius: 5px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget#scrollBody {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #29313A; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #37414C; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #29313A; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QGroupBox {{ color: {TEXT}; font-weight: 500; border: 1px solid {HAIRLINE}; border-radius: 12px;
    margin-top: 16px; padding: 16px 12px 12px 12px; background: #0B0F13; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 4px; color: {TEXT_2}; }}
QToolTip {{ background: {INPUT}; color: {TEXT}; border: 1px solid {HAIRLINE}; padding: 5px 8px;
    border-radius: 6px; }}
QMenu {{ background: #11161C; border: 1px solid {HAIRLINE}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 18px 7px 12px; border-radius: 6px; color: {TEXT_2}; }}
QMenu::item:selected {{ background: {SELECTED}; color: {TEXT}; }}
QMenu::item:disabled {{ color: {FAINT}; }}
QMenu::separator {{ height: 1px; background: {HAIRLINE}; margin: 5px 8px; }}
QSplitter::handle {{ background: {HAIRLINE}; }}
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


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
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
    app.setStyleSheet(STYLESHEET)


def repolish(widget) -> None:
    """Re-apply the stylesheet after changing a dynamic property."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
