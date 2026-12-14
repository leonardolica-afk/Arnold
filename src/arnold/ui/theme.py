"""Arnold's dark theme: one palette and one stylesheet for the whole app.

Colours are the ones the original dark UI used (#1a1a1a window, #2b2b2b
navigation, #3c3c3c borders, #2a82da primary blue, #10a37f accent green).
Widgets opt into variants through dynamic properties instead of per-widget
stylesheets, e.g. ``button.setProperty("variant", "primary")``. Only
properties Qt style sheets actually support are used.
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

BG = "#1a1a1a"
SURFACE = "#212121"
SURFACE_2 = "#252525"
NAV = "#2b2b2b"
BORDER = "#3c3c3c"
TEXT = "#e8e8e8"
TEXT_2 = "#c8c8c8"
MUTED = "#a0a0a0"
FAINT = "#777777"
PRIMARY = "#2a82da"
PRIMARY_HOVER = "#3892ea"
ACCENT = "#10a37f"
ACCENT_HOVER = "#128c6e"
DANGER = "#c53030"
DANGER_HOVER = "#9b2c2c"
WARN = "#d69e2e"

STATE_COLORS = {"ok": ACCENT, "warn": WARN, "bad": DANGER, "busy": PRIMARY, "idle": FAINT, "unknown": FAINT}

STYLESHEET = f"""
QWidget {{ color: {TEXT_2}; font-size: 13px; }}
QMainWindow, QWidget#page {{ background: {BG}; }}
QWidget#nav {{ background: {NAV}; border-right: 1px solid {BORDER}; }}
QLabel#brand {{ color: {TEXT}; font-size: 18px; font-weight: bold; padding: 4px 8px 12px 8px; }}
QPushButton#navButton {{ background: transparent; color: {MUTED}; border: none; border-left: 3px solid transparent;
    text-align: left; padding: 10px 14px; font-size: 14px; }}
QPushButton#navButton:hover {{ color: {TEXT}; background: #323232; }}
QPushButton#navButton:checked {{ color: #ffffff; background: {SURFACE}; border-left: 3px solid {ACCENT}; }}
QLabel[role="title"] {{ color: {TEXT_2}; font-size: 22px; font-weight: bold; }}
QLabel[role="subtitle"] {{ color: {TEXT_2}; font-size: 15px; font-weight: bold; }}
QLabel[role="muted"] {{ color: {MUTED}; }}
QLabel[role="faint"] {{ color: {FAINT}; font-size: 12px; }}
QLabel[role="error"] {{ color: #ff8a8a; }}
QLabel[role="pill"] {{ border-radius: 9px; padding: 2px 10px; color: #ffffff; background: {FAINT}; }}
QLabel[role="pill"][state="ok"] {{ background: {ACCENT}; }}
QLabel[role="pill"][state="warn"] {{ background: {WARN}; color: #1a1a1a; }}
QLabel[role="pill"][state="bad"] {{ background: {DANGER}; }}
QLabel[role="pill"][state="busy"] {{ background: {PRIMARY}; }}
QFrame#card, QFrame[role="card"] {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 8px; }}
QFrame[role="card"][selected="true"] {{ border: 1px solid {PRIMARY}; }}
QFrame[role="bubble"] {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 8px; }}
QFrame[role="bubble"][sender="user"] {{ background: #1f2d3d; border-color: #2c4560; }}
QFrame[role="bubble"][sender="notice"] {{ background: #2d1f1f; border-color: #5a2d2d; }}
QFrame[role="bubble"][sender="task"] {{ background: #1f2d27; border-color: #2d5a47; }}
QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {SURFACE_2}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 4px; padding: 5px 7px;
    selection-background-color: {PRIMARY}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {PRIMARY}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {FAINT}; }}
QComboBox QAbstractItemView {{ background: {SURFACE_2}; color: {TEXT}; selection-background-color: {PRIMARY};
    border: 1px solid {BORDER}; }}
QPushButton {{ background: #353535; color: {TEXT_2}; border: 1px solid {BORDER}; border-radius: 4px; padding: 6px 14px; }}
QPushButton:hover {{ background: #3f3f3f; color: #ffffff; }}
QPushButton:disabled {{ background: #2c2c2c; color: {FAINT}; border-color: #333333; }}
QPushButton[variant="primary"] {{ background: {PRIMARY}; color: #ffffff; border: none; font-weight: bold; }}
QPushButton[variant="primary"]:hover {{ background: {PRIMARY_HOVER}; }}
QPushButton[variant="accent"] {{ background: {ACCENT}; color: #ffffff; border: none; font-weight: bold; }}
QPushButton[variant="accent"]:hover {{ background: {ACCENT_HOVER}; }}
QPushButton[variant="danger"] {{ background: {DANGER}; color: #ffffff; border: none; }}
QPushButton[variant="danger"]:hover {{ background: {DANGER_HOVER}; }}
QPushButton[variant="link"] {{ background: transparent; border: none; color: {PRIMARY}; padding: 2px 4px; }}
QPushButton[variant="primary"]:disabled, QPushButton[variant="accent"]:disabled,
QPushButton[variant="danger"]:disabled {{ background: #2c2c2c; color: {FAINT}; }}
QCheckBox, QRadioButton {{ color: {TEXT_2}; spacing: 8px; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 6px; top: -1px; background: {BG}; }}
QTabBar::tab {{ background: {NAV}; color: {MUTED}; padding: 8px 18px; border: 1px solid {BORDER};
    border-bottom: none; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }}
QTabBar::tab:selected {{ background: {BG}; color: #ffffff; }}
QListWidget, QTreeWidget, QTableWidget {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 6px;
    color: {TEXT_2}; outline: 0; alternate-background-color: {SURFACE_2}; }}
QListWidget::item {{ padding: 6px; border-bottom: 1px solid #2a2a2a; }}
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected {{ background: #2f3f52; color: #ffffff; }}
QHeaderView::section {{ background: {NAV}; color: {MUTED}; border: none; border-right: 1px solid {BORDER}; padding: 5px; }}
QProgressBar {{ background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 4px; text-align: center; color: {TEXT}; }}
QProgressBar::chunk {{ background: {PRIMARY}; border-radius: 3px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget#scrollBody {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #444444; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: #444444; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QGroupBox {{ color: {TEXT_2}; font-weight: bold; border: 1px solid {BORDER}; border-radius: 8px;
    margin-top: 14px; padding: 14px 10px 10px 10px; background: {SURFACE}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; }}
QStatusBar {{ background: {NAV}; color: {MUTED}; border-top: 1px solid {BORDER}; }}
QStatusBar QLabel {{ color: {MUTED}; padding: 0 8px; }}
QToolTip {{ background: {TEXT}; color: {BG}; border: none; padding: 4px; }}
QSplitter::handle {{ background: {BORDER}; }}
QMessageBox {{ background: {NAV}; }}
"""


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(SURFACE_2))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#2d2d2d"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(BG))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor("#353535"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(PRIMARY))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Link, QColor(PRIMARY))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(FAINT))
    app.setPalette(palette)
    font = QFont("Segoe UI", 10)
    app.setFont(font)
    app.setStyleSheet(STYLESHEET)


def repolish(widget) -> None:
    """Re-apply the stylesheet after changing a dynamic property."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
