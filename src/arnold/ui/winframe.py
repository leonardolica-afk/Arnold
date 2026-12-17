"""Windows: Arnold's header replaces the title bar while the frame stays native.

The window keeps its real Win32 frame styles (thick frame, caption, min/max box, system menu),
so resizing from every edge, Aero Snap, Win+arrow keys, the maximize animation, the system
menu (Alt+Space or right-click on the header) and the DWM shadow and rounded corners all stay
the operating system's. Only two messages are answered:

WM_NCCALCSIZE   the client area covers the whole window (the caption is drawn by Arnold);
                when maximized it is inset by the frame thickness so nothing is cut off.
                "Maximized" is the window's real state (``IsZoomed``): Qt's ``isMaximized()``
                changes only after WM_SIZE, which comes after this message, so on restore the
                old answer inset the client area and Windows painted its own frame and caption
                buttons in the strip (and on maximize the edges were cut off).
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
SWP_NOOWNERZORDER = 0x200
SM_CXSIZEFRAME, SM_CYSIZEFRAME, SM_CXPADDEDBORDER = 32, 33, 92
MONITOR_DEFAULTTONEAREST = 2
ABM_GETSTATE, ABM_GETAUTOHIDEBAREX, ABS_AUTOHIDE = 0x4, 0xB, 0x1
ABE_LEFT, ABE_TOP, ABE_RIGHT, ABE_BOTTOM = 0, 1, 2, 3
DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND = 33, 2
DWMWA_USE_IMMERSIVE_DARK_MODE = 20


class MARGINS(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int), ("right", ctypes.c_int), ("top", ctypes.c_int), ("bottom", ctypes.c_int)]


class NCCALCSIZE_PARAMS(ctypes.Structure):  # noqa: N801 - Win32 name
    _fields_ = [("rgrc", wintypes.RECT * 3), ("lppos", ctypes.c_void_p)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


class APPBARDATA(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uCallbackMessage", wintypes.UINT),
                ("uEdge", wintypes.UINT), ("rc", wintypes.RECT), ("lParam", wintypes.LPARAM)]


def _user32():
    """user32 with the signatures this module uses (64-bit handles must not be truncated)."""
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                               wintypes.UINT]
    u.SetWindowPos.restype = wintypes.BOOL
    u.IsZoomed.argtypes = [wintypes.HWND]
    u.IsZoomed.restype = wintypes.BOOL
    u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    u.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    u.MonitorFromWindow.restype = wintypes.HMONITOR
    u.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
    try:                                          # Windows 10 1607+: metrics of the window's own monitor
        u.GetDpiForWindow.argtypes = [wintypes.HWND]
        u.GetDpiForWindow.restype = wintypes.UINT
        u.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, wintypes.UINT]
        u.GetSystemMetricsForDpi.restype = ctypes.c_int
    except AttributeError:
        pass
    return u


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

    def __init__(self, window, is_caption: Callable[[float, float], bool], border: int = 6, user32=None,
                 shell32=None) -> None:
        self.window = window
        self.is_caption = is_caption
        self.border = border
        self.active = False
        self._user32 = user32 if user32 is not None else _user32()
        self._shell32 = shell32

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

    def refresh(self) -> None:
        """Ask Windows to compute the frame again (after a maximize or restore has settled)."""
        if not self.active:
            return
        try:
            self._user32.SetWindowPos(int(self.window.winId()), None, 0, 0, 0, 0,
                                      SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE |
                                      SWP_NOOWNERZORDER)
        except Exception:  # noqa: BLE001 - cosmetic
            log.debug("frame refresh failed", exc_info=True)

    def _zoomed(self, hwnd) -> bool:
        try:
            return bool(self._user32.IsZoomed(hwnd))
        except Exception:  # noqa: BLE001
            return self.window.isMaximized()

    def _frame_thickness(self, hwnd=None) -> tuple[int, int]:
        """The resize frame of the monitor the window is on (per-monitor DPI), in physical pixels."""
        u = self._user32
        try:
            dpi = int(u.GetDpiForWindow(hwnd)) if hwnd else 0
            if dpi > 0:
                pad = u.GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi)
                return (u.GetSystemMetricsForDpi(SM_CXSIZEFRAME, dpi) + pad,
                        u.GetSystemMetricsForDpi(SM_CYSIZEFRAME, dpi) + pad)
        except (AttributeError, OSError):
            pass                                      # older Windows: the system DPI metrics
        pad = u.GetSystemMetrics(SM_CXPADDEDBORDER)
        return u.GetSystemMetrics(SM_CXSIZEFRAME) + pad, u.GetSystemMetrics(SM_CYSIZEFRAME) + pad

    def _autohide_edges(self, hwnd) -> list[int]:
        """Edges of this window's monitor that have an auto-hide taskbar."""
        try:
            shell = self._shell32 if self._shell32 is not None else ctypes.windll.shell32
            abd = APPBARDATA()
            abd.cbSize = ctypes.sizeof(APPBARDATA)
            if not shell.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(abd)) & ABS_AUTOHIDE:
                return []
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(MONITORINFO)
            monitor = self._user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
            if not monitor or not self._user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                return []
            edges = []
            for edge in (ABE_LEFT, ABE_TOP, ABE_RIGHT, ABE_BOTTOM):
                abd.uEdge = edge
                abd.rc = info.rcMonitor
                if shell.SHAppBarMessage(ABM_GETAUTOHIDEBAREX, ctypes.byref(abd)):
                    edges.append(edge)
            return edges
        except Exception:  # noqa: BLE001 - only a convenience
            return []

    def handle(self, message) -> Optional[int]:
        """Return a result for the messages we answer, None to let Qt handle the rest."""
        if not self.active:
            return None
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == WM_NCCALCSIZE and msg.wParam:
            if self._zoomed(msg.hWnd):
                params = NCCALCSIZE_PARAMS.from_address(msg.lParam)
                fx, fy = self._frame_thickness(msg.hWnd)
                r = params.rgrc[0]
                r.left += fx
                r.right -= fx
                r.top += fy
                r.bottom -= fy
                # A window that covers the whole monitor counts as full screen and an auto-hide
                # taskbar would never come up again: leave it one pixel row on its edge.
                for edge in self._autohide_edges(msg.hWnd):
                    if edge == ABE_BOTTOM:
                        r.bottom -= 1
                    elif edge == ABE_TOP:
                        r.top += 1
                    elif edge == ABE_LEFT:
                        r.left += 1
                    else:
                        r.right -= 1
            return 0
        if msg.message == WM_NCHITTEST:
            x = ctypes.c_short(msg.lParam & 0xFFFF).value
            y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
            rect = wintypes.RECT()
            self._user32.GetWindowRect(msg.hWnd, ctypes.byref(rect))
            dpr = self.window.devicePixelRatioF() or 1.0
            b = int(self.border * dpr)
            if not self._zoomed(msg.hWnd) and not self.window.isFullScreen():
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
