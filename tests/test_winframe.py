"""The native frame on Windows: the answers to WM_NCCALCSIZE and WM_NCHITTEST.

The messages are built in memory and handled with a fake user32 (no window, no real frame
change). The case that went wrong in use: maximize and restore were computed from Qt's
``isMaximized()``, which is still the old state while Windows asks for the new frame, so a
restored window showed the native frame and caption buttons under Arnold's header.
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Win32 window messages")

from arnold.ui import winframe as W  # noqa: E402

METRICS = {W.SM_CXSIZEFRAME: 4, W.SM_CYSIZEFRAME: 4, W.SM_CXPADDEDBORDER: 4}
WINDOW = wintypes.RECT(100, 50, 1700, 950)              # the restored window, physical pixels


class FakeUser32:
    def __init__(self, zoomed: bool, dpi: int = 144) -> None:
        self.zoomed, self.dpi = zoomed, dpi

    def IsZoomed(self, hwnd):  # noqa: N802 - Win32 name
        return self.zoomed

    def GetDpiForWindow(self, hwnd):  # noqa: N802
        return self.dpi

    def GetSystemMetricsForDpi(self, index, dpi):  # noqa: N802
        return METRICS[index] * dpi // 96

    def GetSystemMetrics(self, index):  # noqa: N802
        return METRICS[index]

    def GetWindowRect(self, hwnd, prect):  # noqa: N802
        r = prect._obj
        r.left, r.top, r.right, r.bottom = WINDOW.left, WINDOW.top, WINDOW.right, WINDOW.bottom
        return True

    def ScreenToClient(self, hwnd, ppoint):  # noqa: N802
        p = ppoint._obj
        p.x, p.y = p.x - WINDOW.left, p.y - WINDOW.top
        return True

    def MonitorFromWindow(self, hwnd, flags):  # noqa: N802
        return 1

    def GetMonitorInfoW(self, monitor, pinfo):  # noqa: N802
        pinfo._obj.rcMonitor = wintypes.RECT(0, 0, 1920, 1080)
        return True


class FakeShell32:
    def __init__(self, autohide_edge=None) -> None:
        self.edge = autohide_edge

    def SHAppBarMessage(self, message, pdata):  # noqa: N802
        if message == W.ABM_GETSTATE:
            return W.ABS_AUTOHIDE if self.edge is not None else 0
        return 77 if pdata._obj.uEdge == self.edge else 0


class StaleQtWindow:
    """Qt's view lags behind: ``isMaximized()`` still answers the previous state."""

    def __init__(self, qt_maximized: bool) -> None:
        self.qt_maximized = qt_maximized

    def isMaximized(self):  # noqa: N802
        return self.qt_maximized

    def isFullScreen(self):  # noqa: N802
        return False

    def devicePixelRatioF(self):  # noqa: N802
        return 1.5


def frame(zoomed: bool, qt_maximized: bool, autohide_edge=None, caption=lambda x, y: y < 40) -> W.NativeFrame:
    f = W.NativeFrame(StaleQtWindow(qt_maximized), caption, user32=FakeUser32(zoomed),
                      shell32=FakeShell32(autohide_edge))
    f.active = True
    return f


def nccalcsize(f: W.NativeFrame, rect: tuple) -> tuple:
    params = W.NCCALCSIZE_PARAMS()
    params.rgrc[0] = wintypes.RECT(*rect)
    msg = wintypes.MSG()
    msg.hWnd, msg.message, msg.wParam, msg.lParam = 0x1234, W.WM_NCCALCSIZE, 1, ctypes.addressof(params)
    assert f.handle(ctypes.addressof(msg)) == 0
    r = params.rgrc[0]
    return r.left, r.top, r.right, r.bottom


def hittest(f: W.NativeFrame, x: int, y: int):
    msg = wintypes.MSG()
    msg.hWnd, msg.message = 0x1234, W.WM_NCHITTEST
    msg.lParam = (y & 0xFFFF) << 16 | (x & 0xFFFF)
    return f.handle(ctypes.addressof(msg))


def test_restoring_covers_the_whole_window_even_while_qt_still_says_maximized():
    # the old code inset this rect, and Windows drew its own caption buttons in the strip
    assert nccalcsize(frame(zoomed=False, qt_maximized=True), (100, 50, 1700, 950)) == (100, 50, 1700, 950)


def test_maximizing_insets_by_the_frame_of_the_windows_own_monitor():
    # a maximized window hangs over the monitor by its frame: 4 + 4 px at 96 dpi, 12 px at 144 dpi
    assert nccalcsize(frame(zoomed=True, qt_maximized=False), (-12, -12, 1932, 1092)) == (0, 0, 1920, 1080)


def test_an_auto_hide_taskbar_keeps_a_pixel_to_come_back():
    f = frame(zoomed=True, qt_maximized=True, autohide_edge=W.ABE_BOTTOM)
    assert nccalcsize(f, (-12, -12, 1932, 1092)) == (0, 0, 1920, 1079)


def test_resize_borders_only_when_the_window_is_really_restored():
    restored = frame(zoomed=False, qt_maximized=True)              # stale Qt state again
    assert hittest(restored, WINDOW.left + 2, WINDOW.top + 300) == W.HTLEFT
    assert hittest(restored, WINDOW.right - 2, WINDOW.bottom - 2) == W.HTBOTTOMRIGHT
    assert hittest(restored, WINDOW.left + 600, WINDOW.top + 30) == W.HTCAPTION   # empty header space
    assert hittest(restored, WINDOW.left + 600, WINDOW.top + 300) is None          # ordinary client input
    maximized = frame(zoomed=True, qt_maximized=False)
    assert hittest(maximized, WINDOW.left + 2, WINDOW.top + 300) is None         # no resizing when maximized
    assert hittest(maximized, WINDOW.left + 600, WINDOW.top + 2) == W.HTCAPTION
