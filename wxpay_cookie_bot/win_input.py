from __future__ import annotations

import time
from dataclasses import dataclass

from wxpay_cookie_bot.deps import Dependency, require, require_windows


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)

    def center(self) -> tuple[int, int]:
        return (self.left + self.width // 2, self.top + self.height // 2)


def set_clipboard_text(text: str) -> None:
    require_windows()
    win32clipboard = require(Dependency("win32clipboard", "pywin32"))
    win32con = require(Dependency("win32con", "pywin32"))

    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
    finally:
        win32clipboard.CloseClipboard()


def set_clipboard_image_from_file(image_path: str) -> None:
    require_windows()
    pil_image = require(Dependency("PIL.Image", "pillow"))
    win32clipboard = require(Dependency("win32clipboard", "pywin32"))
    win32con = require(Dependency("win32con", "pywin32"))

    image = pil_image.open(image_path)
    if image.mode != "RGB":
        image = image.convert("RGB")

    from io import BytesIO

    output = BytesIO()
    image.save(output, "BMP")
    bmp_data = output.getvalue()
    output.close()

    dib_data = bmp_data[14:]  # strip BMP header to get CF_DIB data

    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_DIB, dib_data)
    finally:
        win32clipboard.CloseClipboard()


def _key_down(vk: int) -> None:
    win32api = require(Dependency("win32api", "pywin32"))
    win32api.keybd_event(vk, 0, 0, 0)
    time.sleep(0.02)


def _key_up(vk: int) -> None:
    win32api = require(Dependency("win32api", "pywin32"))
    win32con = require(Dependency("win32con", "pywin32"))
    win32api.keybd_event(vk, 0, win32con.KEYEVENTF_KEYUP, 0)
    time.sleep(0.02)


def press_enter() -> None:
    win32con = require(Dependency("win32con", "pywin32"))
    _key_down(win32con.VK_RETURN)
    _key_up(win32con.VK_RETURN)


def press_esc(times: int = 1) -> None:
    win32con = require(Dependency("win32con", "pywin32"))
    for _ in range(max(1, times)):
        _key_down(win32con.VK_ESCAPE)
        _key_up(win32con.VK_ESCAPE)
        time.sleep(0.05)


def press_ctrl_v() -> None:
    win32con = require(Dependency("win32con", "pywin32"))
    _key_down(win32con.VK_CONTROL)
    _key_down(ord("V"))
    _key_up(ord("V"))
    _key_up(win32con.VK_CONTROL)


def mouse_left_click(x: int, y: int, double: bool = False) -> None:
    win32api = require(Dependency("win32api", "pywin32"))
    win32con = require(Dependency("win32con", "pywin32"))

    win32api.SetCursorPos((int(x), int(y)))
    time.sleep(0.02)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    if double:
        time.sleep(0.05)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def mouse_right_click(x: int, y: int) -> None:
    win32api = require(Dependency("win32api", "pywin32"))
    win32con = require(Dependency("win32con", "pywin32"))

    win32api.SetCursorPos((int(x), int(y)))
    time.sleep(0.02)
    win32api.mouse_event(win32con.MOUSEEVENTF_RIGHTDOWN, 0, 0, 0, 0)
    win32api.mouse_event(win32con.MOUSEEVENTF_RIGHTUP, 0, 0, 0, 0)


def mouse_wheel(delta: int, times: int = 1) -> None:
    win32api = require(Dependency("win32api", "pywin32"))
    win32con = require(Dependency("win32con", "pywin32"))
    for _ in range(max(1, times)):
        win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL, 0, 0, int(delta), 0)
        time.sleep(0.05)


def get_foreground_window_rect() -> Rect:
    win32gui = require(Dependency("win32gui", "pywin32"))
    hwnd = win32gui.GetForegroundWindow()
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    return Rect(left=int(left), top=int(top), right=int(right), bottom=int(bottom))


def find_wechat_main_hwnd() -> int:
    win32gui = require(Dependency("win32gui", "pywin32"))
    hwnd = win32gui.FindWindow("WeChatMainWndForPC", None)
    return int(hwnd or 0)


def activate_window(hwnd: int) -> None:
    win32gui = require(Dependency("win32gui", "pywin32"))
    win32con = require(Dependency("win32con", "pywin32"))
    if not hwnd:
        return
    try:
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    except Exception:
        pass
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass
