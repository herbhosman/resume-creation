#!/usr/bin/env python3
"""Legacy entry point — use ultipro_apply.py for new UltiPro applications."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

from cdp_focus import focus_page
from job_browser import close_browser, connect_browser, ensure_chrome
from ultipro import apply_on_current_page, is_submitted

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CDP = "http://127.0.0.1:9222"


def pick_page(browser, page_url: str | None):
    pages = [p for ctx in browser.contexts for p in ctx.pages]
    if page_url:
        for page in pages:
            if page_url.lower() in page.url.lower():
                return page
    if len(pages) == 1:
        return pages[0]
    raise SystemExit("Pass --page-url to select the application tab.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill/submit current UltiPro apply tab (see ultipro_apply.py)")
    parser.add_argument("--cdp", default=DEFAULT_CDP)
    parser.add_argument("--page-url", default="OpportunityApply")
    parser.add_argument("--profile", default="applicant-profile.json")
    parser.add_argument("--resume")
    parser.add_argument("--cover-letter")
    parser.add_argument("--no-submit", action="store_true")
    args = parser.parse_args()

    profile = json.loads(Path(args.profile).read_text())
    resume = Path(args.resume).resolve() if args.resume else None
    cover = Path(args.cover_letter).resolve() if args.cover_letter else None

    ensure_chrome(args.cdp)
    browser = connect_browser(args.cdp)
    try:
        page = pick_page(browser, args.page_url)
        focus_page(page)
        ok = apply_on_current_page(
            page,
            profile,
            resume_pdf=resume,
            cover_pdf=cover,
            submit=not args.no_submit,
        )
        print("Submitted." if ok else f"Done (check page): {page.url}")
    finally:
        close_browser(browser)


if __name__ == "__main__":
    main()
