from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from wxpay_cookie_bot.browser import capture_login_qr, wait_for_login
from wxpay_cookie_bot.deps import Dependency, MissingDependencyError, require
from wxpay_cookie_bot.input_csv import MerchantRecord, read_merchants_csv
from wxpay_cookie_bot.wechat_ui import WeChatAutomator, WeChatConfig

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunConfig:
    csv_path: Path
    out_dir: Path
    artifacts_dir: Path
    continue_on_error: bool
    headless: bool
    qr_timeout_s: int
    login_timeout_s: int
    wechat: WeChatConfig


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _make_merchant_artifacts_dir(base_dir: Path, merchant_id: str) -> Path:
    safe_id = "".join(ch for ch in str(merchant_id) if ch.isalnum() or ch in ("-", "_"))
    run_dir = base_dir / f"{safe_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


def _write_cookie_json(out_path: Path, payload: dict) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def run_batch(config: RunConfig) -> int:
    records = read_merchants_csv(config.csv_path)
    if not records:
        logger.warning("No merchant rows found in CSV: %s", config.csv_path)
        return 0

    config.out_dir.mkdir(parents=True, exist_ok=True)
    config.artifacts_dir.mkdir(parents=True, exist_ok=True)

    playwright_api = require(Dependency("playwright.sync_api", "playwright"))
    sync_playwright = playwright_api.sync_playwright

    wechat = WeChatAutomator(config=config.wechat, artifacts_dir=config.artifacts_dir)

    failures = 0
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=config.headless)
        try:
            for record in records:
                ok = _run_one(browser, wechat, record, config)
                if not ok:
                    failures += 1
                    if not config.continue_on_error:
                        return 2
        finally:
            browser.close()

    return 0 if failures == 0 else 2


def _run_one(browser, wechat: WeChatAutomator, record: MerchantRecord, config: RunConfig) -> bool:
    merchant_artifacts = _make_merchant_artifacts_dir(config.artifacts_dir, record.merchant_id)
    logger.info("Processing row %s: %s / %s", record.row_number, record.company_name, record.merchant_id)
    logger.info("Artifacts: %s", merchant_artifacts)

    context = browser.new_context(locale="zh-CN", viewport={"width": 1280, "height": 720})
    page = context.new_page()
    start_url = "https://pay.weixin.qq.com/"

    try:
        page.goto(start_url, wait_until="domcontentloaded")
        page.wait_for_timeout(800)

        captured = capture_login_qr(page, merchant_artifacts, qr_timeout_s=config.qr_timeout_s)
        logger.info("QR captured: %s", captured.send_png_path)
        if captured.decoded_text:
            logger.debug("QR decoded text: %s", captured.decoded_text)

        wechat.login_via_qr(
            qr_image_path=captured.send_png_path,
            company_name=record.company_name,
            merchant_id=record.merchant_id,
        )

        login_success = wait_for_login(page, login_timeout_s=config.login_timeout_s)

        all_cookies = context.cookies()
        pay_cookies = context.cookies([start_url])
        payload = {
            "merchant_id": record.merchant_id,
            "company_name": record.company_name,
            "saved_at": _now_iso(),
            "login_success": bool(login_success),
            "page_url": page.url,
            "cookie_count_pay": len(pay_cookies),
            "cookie_count_all": len(all_cookies),
            "cookies": pay_cookies,
        }
        out_path = config.out_dir / f"{record.merchant_id}.json"
        _write_cookie_json(out_path, payload)
        logger.info("Saved cookies: %s", out_path)
        return True
    except (MissingDependencyError, Exception) as exc:
        logger.exception("Failed merchant %s: %s", record.merchant_id, exc)
        try:
            page.screenshot(path=str(merchant_artifacts / "page_error.png"), full_page=True)
        except Exception:
            pass
        try:
            (merchant_artifacts / "error.txt").write_text(str(exc), encoding="utf-8")
        except Exception:
            pass
        return False
    finally:
        try:
            context.close()
        except Exception:
            pass

