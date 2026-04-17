from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

from wxpay_cookie_bot.qr import decode_qr_from_png_bytes, regenerate_qr_png

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CapturedQr:
    raw_png_path: Path
    send_png_path: Path
    decoded_text: str | None


def capture_login_qr(page, artifacts_dir: Path, qr_timeout_s: int) -> CapturedQr:
    """
    Best-effort: scan the DOM for plausible QR elements (img/canvas), screenshot them,
    attempt to decode QR, and pick the best candidate.

    This avoids relying on brittle selectors that change frequently on pay.weixin.qq.com.
    """
    artifacts_dir = Path(artifacts_dir)
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    deadline = time.time() + max(1, int(qr_timeout_s))
    best_candidate: tuple[float, bytes, str | None] | None = None

    while time.time() < deadline:
        try:
            handles = page.locator("img, canvas").element_handles()
        except Exception:
            handles = []

        for handle in handles:
            try:
                box = handle.bounding_box()
            except Exception:
                box = None
            if not box:
                continue

            width = float(box.get("width", 0))
            height = float(box.get("height", 0))
            if width < 120 or height < 120 or width > 900 or height > 900:
                continue
            squareness = 1.0 - abs(width - height) / max(width, height)
            if squareness < 0.65:
                continue

            try:
                png_bytes = handle.screenshot(type="png")
            except Exception:
                continue

            decoded_text: str | None = None
            try:
                decoded_text = decode_qr_from_png_bytes(png_bytes).text
            except Exception:
                decoded_text = None

            score = (width * height) * squareness
            if decoded_text:
                score *= 10.0
                if "weixin" in decoded_text or "wx" in decoded_text:
                    score *= 1.2
                if "pay.weixin.qq.com" in decoded_text:
                    score *= 1.2

            if not best_candidate or score > best_candidate[0]:
                best_candidate = (score, png_bytes, decoded_text)

        if best_candidate:
            break

        try:
            page.wait_for_timeout(300)
        except Exception:
            time.sleep(0.3)

    if not best_candidate:
        raise RuntimeError("Failed to capture QR code from page within timeout.")

    _, raw_bytes, decoded_text = best_candidate
    raw_png_path = artifacts_dir / "qr_raw.png"
    raw_png_path.write_bytes(raw_bytes)

    send_png_path = raw_png_path
    if decoded_text:
        try:
            regen_path = artifacts_dir / "qr_regen.png"
            regenerate_qr_png(decoded_text, regen_path)
            send_png_path = regen_path
        except Exception as exc:
            logger.warning("QR decoded but failed to regenerate PNG: %s", exc)

    return CapturedQr(raw_png_path=raw_png_path, send_png_path=send_png_path, decoded_text=decoded_text)


def wait_for_login(page, login_timeout_s: int) -> bool:
    start_url = page.url
    deadline = time.time() + max(1, int(login_timeout_s))

    while time.time() < deadline:
        current_url = page.url
        if current_url != start_url and (
            "core" in current_url or "home" in current_url or "index" in current_url
        ):
            return True

        try:
            if page.locator("text=退出").first.is_visible(timeout=200):
                return True
        except Exception:
            pass

        time.sleep(1)
    return False

