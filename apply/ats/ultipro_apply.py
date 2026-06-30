#!/usr/bin/env python3
"""
End-to-end UKG UltiPro application over CDP.

Examples:
  python ultipro_apply.py --job-dir resume/job-exports/onestream-software-engineer-i

  python ultipro_apply.py \\
      --apply-url "https://recruiting.ultipro.com/.../OpportunityApply?opportunityId=..." \\
      --resume resume/job-exports/foo/resume-ats.pdf \\
      --cover-letter resume/job-exports/foo/cover-letter-ats.pdf \\
      --password-file resume/job-exports/foo/account-credentials.txt
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from cdp_focus import focus_page
from job_browser import close_browser, connect_browser, ensure_chrome, parse_password_file, uk_sign_in_if_needed
from ultipro import apply_on_current_page, is_submitted

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CDP = "http://127.0.0.1:9222"
DEFAULT_PROFILE = SCRIPT_DIR / "applicant-profile.json"


def load_job_dir(job_dir: Path) -> dict:
    creds = job_dir / "account-credentials.txt"
    if not creds.is_file():
        raise SystemExit(f"Missing {creds}")

    text = creds.read_text()
    apply_url = None
    for line in text.splitlines():
        if line.lower().startswith("url:"):
            apply_url = line.split(":", 1)[1].strip()

    if not apply_url:
        raise SystemExit(f"No apply URL in {creds}")

    resume = job_dir / "resume-ats.pdf"
    cover = job_dir / "cover-letter-ats.pdf"

    return {
        "apply_url": apply_url,
        "password_file": creds,
        "resume": resume if resume.is_file() else None,
        "cover": cover if cover.is_file() else None,
    }


def pick_page(browser, page_url: str | None):
    pages = [p for ctx in browser.contexts for p in ctx.pages]
    if page_url:
        for page in pages:
            if page_url.lower() in page.url.lower():
                return page
    if len(pages) == 1:
        return pages[0]
    urls = "\n  ".join(p.url for p in pages)
    raise SystemExit(f"Pass --page-url. Open tabs:\n  {urls}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply to a UKG UltiPro job via CDP")
    parser.add_argument("--cdp", default=DEFAULT_CDP)
    parser.add_argument("--job-dir", type=Path, help="Job export folder with credentials + PDFs")
    parser.add_argument("--apply-url")
    parser.add_argument("--resume")
    parser.add_argument("--cover-letter")
    parser.add_argument("--password-file")
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--page-url", default="OpportunityApply")
    parser.add_argument("--no-submit", action="store_true", help="Fill only, do not click Submit")
    args = parser.parse_args()

    apply_url = args.apply_url
    resume = Path(args.resume) if args.resume else None
    cover = Path(args.cover_letter) if args.cover_letter else None
    password_file = Path(args.password_file) if args.password_file else None

    if args.job_dir:
        job = load_job_dir(args.job_dir.resolve())
        apply_url = apply_url or job["apply_url"]
        resume = resume or job["resume"]
        cover = cover or job["cover"]
        password_file = password_file or job["password_file"]

    if not apply_url:
        parser.error("Provide --job-dir or --apply-url")

    profile = json.loads(args.profile.read_text())
    if password_file:
        email, password = parse_password_file(password_file)
    else:
        email = password = None

    ensure_chrome(args.cdp)
    browser = connect_browser(args.cdp)
    try:
        try:
            page = pick_page(browser, args.page_url)
        except SystemExit:
            page = browser.contexts[0].pages[0] if browser.contexts[0].pages else browser.contexts[0].new_page()

        if apply_url not in page.url:
            page.goto(apply_url, wait_until="domcontentloaded")
            page.wait_for_timeout(1500)

        uk_sign_in_if_needed(page, email, password)

        if apply_url not in page.url:
            page.goto(apply_url, wait_until="domcontentloaded")
            page.wait_for_timeout(1500)
            uk_sign_in_if_needed(page, email, password)

        focus_page(page)
        ok = apply_on_current_page(
            page,
            profile,
            resume_pdf=resume,
            cover_pdf=cover,
            submit=not args.no_submit,
        )
        if ok:
            print(f"Submitted: {page.url}")
        else:
            print(f"Not confirmed submitted. Current URL: {page.url}")
            print("See ULTIPRO_PLAYBOOK.md — check for document-save modal or validation errors.")
    finally:
        close_browser(browser)


if __name__ == "__main__":
    main()
