"""Windows: Arnold's header replaces the title bar while the frame stays native.

The window keeps its real Win32 frame styles (thick frame, caption, min/max box, system menu),
so resizing from every edge, Aero Snap, Win+arrow keys, the maximize animation, the system
menu (Alt+Space or right-click on the header) and the DWM shadow and rounded corners all stay
the operating system's. Only two messages are answered:

WM_NCCALCSIZE   the client area covers the whole window (the caption is drawn by Arnold);
                when maximized it is inset by the frame thickness so nothing is cut off.
WM_NCHITTEST    resize borders at the edges; HTCAPTION over empty header space (drag, snap,
                double-click to maximize). Everything else is ordinary client input.

Any failure leaves the native title bar in place (``ui.native_title_bar`` forces it).
"""
from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes
from typing import Callable, Optional

from PySide6.QtCore import Qt

log = logging.getLogger(__name__)

WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
HTCLIENT, HTCAPTION = 1, 2
HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT, HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = 10, 11, 12, 13, 14, 15, 16, 17
GWL_STYLE = -16
WS_THICKFRAME, WS_CAPTION, WS_SYSMENU = 0x00040000, 0x00C00000, 0x00080000
WS_MAXIMIZEBOX, WS_MINIMIZEBOX = 0x00010000, 0x00020000
SWP_FRAMECHANGED, SWP_NOMOVE, SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 0x20, 0x2, 0x1, 0x4, 0x10
SM_CXSIZEFRAME, SM_CYSIZEFRAME, SM_CXPADDEDBORDER = 32, 33, 92
DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND = 33, 2
DWMWA_USE_IMMERSIVE_DARK_MODE = 20


class MARGINS(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int), ("right", ctypes.c_int), ("top", ctypes.c_int), ("bottom", ctypes.c_int)]


class NCCALCSIZE_PARAMS(ctypes.Structure):  # noqa: N801 - Win32 name
    _fields_ = [("rgrc", wintypes.RECT * 3), ("lppos", ctypes.c_void_p)]


def prepare_composition(parent):
    """Make the window GPU-composited from its first frame, before it is shown.

    The visual answers are a web view, which Qt composites through the GPU (RHI). Adding the
    first such widget to a window that is already on screen makes Qt switch the window from
    raster to RHI composition by destroying and re-creating its native window: the window
    vanishes for a moment and loses its frame styles (a white border, no move/resize when not
    maximized). A hidden, 1 px ``QQuickWidget`` created now gives the window that composition
    from the start (same backend as the web view), so the web view later attaches without a
    re-creation. It starts no Chromium. Only on the real Windows platform; returns the widget
    (or None when not needed or not available)."""
    if not supported():
        return None
    try:
        from . import visual_host

        if not visual_host.available():
            return None
        from PySide6.QtQuickWidgets import QQuickWidget
    except ImportError:
        return None
    widget = QQuickWidget(parent)
    widget.setObjectName("compositionAnchor")
    widget.setGeometry(0, 0, 1, 1)
    widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    widget.hide()
    return widget


def supported() -> bool:
    if sys.platform != "win32":
        return False
    from PySide6.QtGui import QGuiApplication

    return QGuiApplication.platformName() == "windows"


class NativeFrame:
    """Installs the frame behaviour on ``window``; ``is_caption(x, y)`` gets logical client coords."""

    def __init__(self, window, is_caption: Callable[[float, float], bool], border: int = 6) -> None:
        self.window = window
        self.is_caption = is_caption
        self.border = border
        self.active = False
        self._user32 = ctypes.windll.user32
        self._user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        self._user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        self._user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        self._user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]

    def install(self) -> bool:
        try:
            hwnd = int(self.window.winId())
            u = self._user32
            style = u.GetWindowLongPtrW(hwnd, GWL_STYLE)
            u.SetWindowLongPtrW(hwnd, GWL_STYLE,
                                style | WS_THICKFRAME | WS_CAPTION | WS_SYSMENU | WS_MAXIMIZEBOX | WS_MINIMIZEBOX)
            try:
                dwm = ctypes.windll.dwmapi
                margins = MARGINS(0, 0, 1, 0)                    # keeps the DWM shadow
                dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
                pref = ctypes.c_int(DWMWCP_ROUND)
                dwm.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(pref), 4)
                dark = ctypes.c_int(1)
                dwm.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark), 4)
            except (OSError, AttributeError):
                pass
            u.SetWindowPos(hwnd, None, 0, 0, 0, 0,
                           SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
            self.active = True
        except Exception:  # noqa: BLE001 - the native title bar stays
            log.exception("custom frame not installed")
            self.active = False
        return self.active

    def _frame_thickness(self) -> tuple[int, int]:
        u = self._user32
        pad = u.GetSystemMetrics(SM_CXPADDEDBORDER)
        return u.GetSystemMetrics(SM_CXSIZEFRAME) + pad, u.GetSystemMetrics(SM_CYSIZEFRAME) + pad

    def handle(self, message) -> Optional[int]:
        """Return a result for the messages we answer, None to let Qt handle the rest."""
        if not self.active:
            return None
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == WM_NCCALCSIZE and msg.wParam:
            if self.window.isMaximized():
                params = NCCALCSIZE_PARAMS.from_address(msg.lParam)
                fx, fy = self._frame_thickness()
                r = params.rgrc[0]
                r.left += fx
                r.right -= fx
                r.top += fy
                r.bottom -= fy
            return 0
        if msg.message == WM_NCHITTEST:
            x = ctypes.c_short(msg.lParam & 0xFFFF).value
            y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
            rect = wintypes.RECT()
            self._user32.GetWindowRect(msg.hWnd, ctypes.byref(rect))
            dpr = self.window.devicePixelRatioF() or 1.0
            b = int(self.border * dpr)
            if not self.window.isMaximized() and not self.window.isFullScreen():
                left, right = x < rect.left + b, x >= rect.right - b
                top, bottom = y < rect.top + b, y >= rect.bottom - b
                if top and left:
                    return HTTOPLEFT
                if top and right:
                    return HTTOPRIGHT
                if bottom and left:
                    return HTBOTTOMLEFT
                if bottom and right:
                    return HTBOTTOMRIGHT
                if left:
                    return HTLEFT
                if right:
                    return HTRIGHT
                if top:
                    return HTTOP
                if bottom:
                    return HTBOTTOM
            point = wintypes.POINT(x, y)
            self._user32.ScreenToClient(msg.hWnd, ctypes.byref(point))   # physical client pixels
            if self.is_caption(point.x / dpr, point.y / dpr):
                return HTCAPTION
            return None
        return None
