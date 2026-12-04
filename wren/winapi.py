"""Tiny Win32 helpers via ctypes (stdlib). Every function degrades to a safe default off Windows."""
from __future__ import annotations

import os
import sys

IS_WIN = sys.platform.startswith("win")

if IS_WIN:  # pragma: no cover - exercised in Windows CI
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    try:
        dwmapi = ctypes.WinDLL("dwmapi")
    except OSError:
        dwmapi = None
    try:  # crisp coordinates on high-DPI screens, matching Tk's
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass

    class RECT(ctypes.Structure):
        _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG), ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


def work_area(fallback: tuple[int, int]) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) of the desktop minus the taskbar."""
    if IS_WIN:
        r = RECT()
        if user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):  # SPI_GETWORKAREA
            return r.left, r.top, r.right, r.bottom
    w, h = fallback
    return 0, 0, w, h - 48


_SKIP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "TkTopLevel", "Windows.UI.Core.CoreWindow"}


def active_window_top(area: tuple[int, int, int, int]) -> tuple[int, int, int] | None:
    """(x0, x1, y) of the foreground window's top edge, or None (desktop, taskbar, our own windows,
    maximised/fullscreen windows, or any non-Windows OS)."""
    if not IS_WIN:
        return None
    hwnd = user32.GetForegroundWindow()
    if not hwnd or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == os.getpid():
        return None
    buf = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, buf, 64)
    if buf.value in _SKIP_CLASSES:
        return None
    r = RECT()
    ok = False
    if dwmapi is not None:  # visible frame, without the invisible resize borders
        ok = dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) == 0
    if not ok and not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    x0, y0, x1, y1 = area
    if r.top <= y0 + 2 or (r.right - r.left) < 200 or r.top > y1 - 80:  # maximised / tiny / off-screen
        return None
    return max(r.left, x0) + 6, min(r.right, x1) - 6, r.top


def click_through(widget) -> bool:
    """Let mouse clicks pass through a Tk window (used for the laser dot)."""
    if not IS_WIN:
        return False
    try:
        hwnd = user32.GetParent(widget.winfo_id()) or widget.winfo_id()
        GWL_EXSTYLE, WS_EX_LAYERED, WS_EX_TRANSPARENT = -20, 0x80000, 0x20
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT)
        return True
    except Exception:  # noqa: BLE001
        return False
