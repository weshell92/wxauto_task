from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

from wxpay_cookie_bot.deps import Dependency, require, require_windows
from wxpay_cookie_bot.win_input import (
    Rect,
    activate_window,
    find_wechat_main_hwnd,
    get_foreground_window_rect,
    mouse_left_click,
    mouse_right_click,
    mouse_wheel,
    press_ctrl_v,
    press_enter,
    press_esc,
    set_clipboard_image_from_file,
    set_clipboard_text,
)

logger = logging.getLogger(__name__)


class WeChatAutomationError(RuntimeError):
    pass


@dataclass(frozen=True)
class WeChatConfig:
    match_threshold: float = 0.75
    max_scroll: int = 20
    min_scale: float = 0.2
    max_scale: float = 0.9
    scale_steps: int = 12
    step_delay_s: float = 0.6


def _sleep(seconds: float) -> None:
    time.sleep(max(0.05, float(seconds)))


def _iter_controls(root_control, max_depth: int):
    queue: list[tuple[object, int]] = [(root_control, 0)]
    while queue:
        control, depth = queue.pop(0)
        yield control
        if depth >= max_depth:
            continue
        try:
            children = control.GetChildren()
        except Exception:
            children = []
        for child in children or []:
            queue.append((child, depth + 1))


def _control_rect(control) -> Rect | None:
    try:
        rect = control.BoundingRectangle
        return Rect(int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
    except Exception:
        return None


def _control_name(control) -> str:
    try:
        return str(control.Name or "")
    except Exception:
        return ""


def _click_control(control) -> None:
    rect = _control_rect(control)
    if not rect:
        raise WeChatAutomationError("Control has no bounding rect to click.")
    x, y = rect.center()
    mouse_left_click(x, y)


def _find_descendant_by_name_contains(
    root,
    needle: str,
    max_depth: int,
    prefer_control_type: str | None = None,
):
    needle = needle.strip()
    if not needle:
        return None
    needle_lower = needle.lower()
    best = None
    for control in _iter_controls(root, max_depth=max_depth):
        name = _control_name(control)
        if not name:
            continue
        if needle_lower in name.lower():
            if prefer_control_type:
                try:
                    if str(control.ControlTypeName) == prefer_control_type:
                        return control
                except Exception:
                    pass
            best = best or control
    return best


class WeChatAutomator:
    def __init__(self, config: WeChatConfig, artifacts_dir: Path | None = None):
        self._config = config
        self._artifacts_dir = Path(artifacts_dir) if artifacts_dir else None

    def _require_ready(self):
        require_windows()
        require(Dependency("uiautomation", "uiautomation"))

    def _get_wechat_window(self):
        auto = require(Dependency("uiautomation", "uiautomation"))
        hwnd = find_wechat_main_hwnd()
        if not hwnd:
            window = auto.WindowControl(ClassName="WeChatMainWndForPC")
            if not getattr(window, "Exists")(1, 1):
                raise WeChatAutomationError(
                    "WeChat PC window not found. Please open and login WeChat, and keep the main window visible."
                )
            return window

        activate_window(hwnd)
        try:
            return auto.ControlFromHandle(hwnd)
        except Exception:
            return auto.WindowControl(ClassName="WeChatMainWndForPC")

    def _open_file_transfer_assistant(self, window_control) -> None:
        # Prefer direct conversation list click by name
        target = _find_descendant_by_name_contains(
            window_control,
            "文件传输助手",
            max_depth=10,
            prefer_control_type="ListItemControl",
        )
        if target:
            _click_control(target)
            _sleep(self._config.step_delay_s)
            return

        # Fallback: search bar + paste text
        search_box = None
        for control in _iter_controls(window_control, max_depth=10):
            try:
                if str(control.ControlTypeName) != "EditControl":
                    continue
            except Exception:
                continue
            name = _control_name(control)
            if "搜索" in name or "Search" in name:
                search_box = control
                break

        if not search_box:
            raise WeChatAutomationError("Failed to locate WeChat search box to open 文件传输助手.")

        _click_control(search_box)
        _sleep(0.2)
        set_clipboard_text("文件传输助手")
        press_ctrl_v()
        _sleep(0.2)
        press_enter()
        _sleep(self._config.step_delay_s)

    def _focus_message_input(self, window_rect: Rect) -> None:
        # Coordinate-based: input is usually in bottom-right portion.
        x = int(window_rect.left + window_rect.width * 0.70)
        y = int(window_rect.top + window_rect.height * 0.88)
        mouse_left_click(x, y)
        _sleep(0.2)

    def _send_image_to_chat(self, image_path: Path, window_rect: Rect) -> None:
        set_clipboard_image_from_file(str(image_path))
        _sleep(0.1)
        self._focus_message_input(window_rect)
        press_ctrl_v()
        _sleep(0.2)
        press_enter()
        _sleep(self._config.step_delay_s)

    def _open_latest_image_preview(self, window_control, window_rect: Rect, template_image_path: Path) -> None:
        # First try: UIA find bottom-most image control in chat pane.
        image_controls = []
        for control in _iter_controls(window_control, max_depth=12):
            try:
                if str(control.ControlTypeName) != "ImageControl":
                    continue
            except Exception:
                continue
            rect = _control_rect(control)
            if not rect:
                continue
            # Roughly: right 2/3 area, avoid the left chat list.
            if rect.left < window_rect.left + int(window_rect.width * 0.28):
                continue
            if rect.top < window_rect.top + int(window_rect.height * 0.12):
                continue
            if rect.width < 60 or rect.height < 60:
                continue
            image_controls.append((rect.bottom, rect.width * rect.height, control))

        if image_controls:
            image_controls.sort(key=lambda item: (item[0], item[1]))
            _, _, newest = image_controls[-1]
            _click_control(newest)
            _sleep(self._config.step_delay_s)
            return

        # Fallback: template matching on the WeChat window screenshot.
        logger.info("UIA image search failed; falling back to template matching.")
        self._click_thumbnail_via_template(window_rect, template_image_path)
        _sleep(self._config.step_delay_s)

    def _click_thumbnail_via_template(self, window_rect: Rect, template_image_path: Path) -> None:
        cv2 = require(Dependency("cv2", "opencv-python"))
        numpy = require(Dependency("numpy", "numpy"))
        mss_mod = require(Dependency("mss", "mss"))
        mss = mss_mod.mss

        # Focus search region: right chat pane, bottom half.
        search_left = int(window_rect.left + window_rect.width * 0.25)
        search_top = int(window_rect.top + window_rect.height * 0.20)
        search_width = int(window_rect.width * 0.73)
        search_height = int(window_rect.height * 0.75)

        monitor = {"left": search_left, "top": search_top, "width": search_width, "height": search_height}
        with mss() as sct:
            grab = sct.grab(monitor)
            screenshot = numpy.array(grab)  # BGRA
            screenshot_bgr = screenshot[:, :, :3]

        template_bgr = cv2.imread(str(template_image_path), cv2.IMREAD_COLOR)
        if template_bgr is None:
            raise WeChatAutomationError(f"Failed to read template image: {template_image_path}")

        screenshot_gray = cv2.cvtColor(screenshot_bgr, cv2.COLOR_BGR2GRAY)
        template_gray = cv2.cvtColor(template_bgr, cv2.COLOR_BGR2GRAY)

        best = None  # (score, x, y, w, h)
        scales = []
        if self._config.scale_steps <= 1:
            scales = [1.0]
        else:
            span = self._config.max_scale - self._config.min_scale
            for index in range(self._config.scale_steps):
                scales.append(self._config.min_scale + span * index / (self._config.scale_steps - 1))

        for scale in scales:
            scaled_width = max(40, int(template_gray.shape[1] * scale))
            scaled_height = max(40, int(template_gray.shape[0] * scale))
            if scaled_width >= screenshot_gray.shape[1] or scaled_height >= screenshot_gray.shape[0]:
                continue
            scaled = cv2.resize(template_gray, (scaled_width, scaled_height), interpolation=cv2.INTER_AREA)
            result = cv2.matchTemplate(screenshot_gray, scaled, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, max_loc = cv2.minMaxLoc(result)
            score = float(max_val)
            if not best or score > best[0]:
                best = (score, max_loc[0], max_loc[1], scaled_width, scaled_height)

        if not best or best[0] < float(self._config.match_threshold):
            raise WeChatAutomationError(
                f"Template match score too low: {best[0] if best else 'none'} < {self._config.match_threshold}"
            )

        _, x, y, w, h = best
        click_x = search_left + x + w // 2
        click_y = search_top + y + h // 2
        mouse_left_click(click_x, click_y, double=True)

    def _click_context_menu_recognize_qr(self) -> None:
        auto = require(Dependency("uiautomation", "uiautomation"))
        root = auto.GetRootControl()

        target = None
        deadline = time.time() + 5.0
        while time.time() < deadline and not target:
            target = _find_descendant_by_name_contains(root, "识别图中二维码", max_depth=8)
            if not target:
                _sleep(0.15)

        if not target:
            # Looser: contain both words
            for control in _iter_controls(root, max_depth=8):
                name = _control_name(control)
                if "识别" in name and "二维码" in name:
                    target = control
                    break

        if not target:
            raise WeChatAutomationError("Failed to find context menu item: 识别图中二维码")

        _click_control(target)
        _sleep(self._config.step_delay_s)

    def _wait_and_select_text(self, window_control, text: str, max_scroll: int) -> None:
        for _ in range(max_scroll + 1):
            target = _find_descendant_by_name_contains(window_control, text, max_depth=12)
            if target:
                _click_control(target)
                _sleep(self._config.step_delay_s)
                return

            rect = _control_rect(window_control)
            if rect:
                x, y = rect.center()
                mouse_left_click(x, y)
                _sleep(0.05)
                mouse_wheel(delta=-120, times=4)  # wheel down
                _sleep(0.2)
            else:
                _sleep(0.2)

        raise WeChatAutomationError(f"Failed to select item by text after scrolling: {text}")

    def _wait_for_selector_window(self, company_name: str, merchant_id: str, timeout_s: int = 30):
        auto = require(Dependency("uiautomation", "uiautomation"))
        keywords = [
            "微信支付官网登录",
            "请选择登录商家",
            "选择登录收款商户号",
            company_name,
            merchant_id,
        ]
        deadline = time.time() + timeout_s
        root = auto.GetRootControl()

        while time.time() < deadline:
            windows = []
            try:
                windows = root.GetChildren()
            except Exception:
                windows = []
            for win in windows or []:
                try:
                    ctype = str(win.ControlTypeName)
                except Exception:
                    ctype = ""
                if ctype != "WindowControl":
                    continue
                for keyword in keywords:
                    if _find_descendant_by_name_contains(win, keyword, max_depth=10):
                        return win
            _sleep(0.3)

        raise WeChatAutomationError("Timed out waiting for merchant selector window.")

    def login_via_qr(
        self,
        qr_image_path: Path,
        company_name: str,
        merchant_id: str,
    ) -> None:
        self._require_ready()
        window = self._get_wechat_window()

        window_rect = _control_rect(window)
        if not window_rect:
            raise WeChatAutomationError("Failed to read WeChat main window rect.")

        self._open_file_transfer_assistant(window)
        self._send_image_to_chat(qr_image_path, window_rect)
        self._open_latest_image_preview(window, window_rect, qr_image_path)

        # Right-click the preview (foreground window center) and choose "识别图中二维码"
        fg_rect = get_foreground_window_rect()
        x, y = fg_rect.center()
        mouse_right_click(x, y)
        _sleep(0.3)
        self._click_context_menu_recognize_qr()

        # Select company and merchant_id in the (miniapp/webview) selector window
        selector_window = self._wait_for_selector_window(company_name, merchant_id, timeout_s=30)
        self._wait_and_select_text(selector_window, company_name, max_scroll=self._config.max_scroll)
        self._wait_and_select_text(selector_window, merchant_id, max_scroll=self._config.max_scroll)

        # Optional: click confirm/login/auth button if present
        for keyword in ("确认", "登录", "授权"):
            candidate = _find_descendant_by_name_contains(selector_window, keyword, max_depth=10)
            if candidate:
                try:
                    _click_control(candidate)
                    _sleep(0.5)
                    break
                except Exception:
                    pass

        # Try to close preview/menu overlays
        press_esc(times=2)

