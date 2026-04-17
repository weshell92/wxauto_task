from __future__ import annotations

import argparse
import logging
from pathlib import Path

from wxpay_cookie_bot.logging_util import setup_logging
from wxpay_cookie_bot.runner import RunConfig, run_batch
from wxpay_cookie_bot.wechat_ui import WeChatConfig


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wxpay_cookie_bot",
        description="WeChat Pay QR login automation + cookie export (Windows).",
    )
    parser.add_argument("--csv", required=True, type=Path, help="CSV file with company_name and merchant_id.")
    parser.add_argument("--out-dir", default=Path("cookies"), type=Path, help="Output dir for <merchant_id>.json")
    parser.add_argument(
        "--artifacts-dir",
        default=Path("artifacts"),
        type=Path,
        help="Dir for debug artifacts (QR images, screenshots, logs).",
    )
    parser.add_argument("--continue-on-error", action="store_true", help="Continue batch even if a row fails.")
    parser.add_argument("--headless", action="store_true", help="Run Chromium in headless mode (not recommended).")
    parser.add_argument("--qr-timeout", default=30, type=int, help="Seconds to wait for QR code.")
    parser.add_argument("--login-timeout", default=90, type=int, help="Seconds to wait for browser login success.")
    parser.add_argument("--match-threshold", default=0.75, type=float, help="Template matching threshold.")
    parser.add_argument("--max-scroll", default=20, type=int, help="Max scroll attempts when selecting items.")
    parser.add_argument("--min-scale", default=0.2, type=float, help="Min template scale for matching.")
    parser.add_argument("--max-scale", default=0.9, type=float, help="Max template scale for matching.")
    parser.add_argument("--scale-steps", default=12, type=int, help="How many scales to try for template matching.")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(debug=bool(args.debug))
    logger = logging.getLogger(__name__)

    wechat_cfg = WeChatConfig(
        match_threshold=float(args.match_threshold),
        max_scroll=int(args.max_scroll),
        min_scale=float(args.min_scale),
        max_scale=float(args.max_scale),
        scale_steps=int(args.scale_steps),
    )
    cfg = RunConfig(
        csv_path=Path(args.csv),
        out_dir=Path(args.out_dir),
        artifacts_dir=Path(args.artifacts_dir),
        continue_on_error=bool(args.continue_on_error),
        headless=bool(args.headless),
        qr_timeout_s=int(args.qr_timeout),
        login_timeout_s=int(args.login_timeout),
        wechat=wechat_cfg,
    )

    logger.info("CSV: %s", cfg.csv_path)
    logger.info("Out dir: %s", cfg.out_dir)
    logger.info("Artifacts dir: %s", cfg.artifacts_dir)
    return run_batch(cfg)

