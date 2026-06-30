#!/usr/bin/env python3
"""
CDP-based job application browser helper.

Starts Chrome with remote debugging (if needed), connects over CDP, opens the
apply page, signs in when required, and uploads files without a human file picker.

Examples:
  # One-shot resume upload on OneStream
  python job_browser.py upload \\
      --apply-url "https://recruiting.ultipro.com/ONE1018ONSO/JobBoard/.../OpportunityApply?opportunityId=..." \\
      --button "Upload Resume" \\
      --file resume/job-exports/onestream-software-engineer-i/resume-ats.pdf \\
      --email you@example.com \\
      --password-file resume/job-exports/onestream-software-engineer-i/account-credentials.txt

  # Cover letter (second upload button on same page)
  python job_browser.py upload \\
      --page-url "ultipro.com" \\
      --button "Upload a file" \\
      --button-index 1 \\
      --file resume/job-exports/onestream-software-engineer-i/cover-letter-ats.pdf

  # Just ensure Chrome is up and you are on the apply page
  python job_browser.py open --apply-url "https://..."
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import Browser, Page, sync_playwright

SCRIPT_DIR = Path(__file__).resolve().parent
LAUNCH_SCRIPT = SCRIPT_DIR / "launch_chrome_cdp.sh"
DEFAULT_CDP = "http://127.0.0.1:9222"


def ensure_chrome(cdp_url: str) -> None:
    if _cdp_alive(cdp_url):
        return
    if not LAUNCH_SCRIPT.is_file():
        raise SystemExit(f"Missing launcher script: {LAUNCH_SCRIPT}")
    subprocess.run(["bash", str(LAUNCH_SCRIPT)], check=True)
    for _ in range(30):
        if _cdp_alive(cdp_url):
            return
        time.sleep(0.5)
    raise SystemExit(f"Chrome CDP not available at {cdp_url}")


def _cdp_alive(cdp_url: str) -> bool:
    import urllib.request

    try:
        with urllib.request.urlopen(f"{cdp_url}/json/version", timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def connect_browser(cdp_url: str) -> Browser:
    playwright = sync_playwright().start()
    browser = playwright.chromium.connect_over_cdp(cdp_url)
    browser._playwright_ref = playwright  # type: ignore[attr-defined]
    return browser


def close_browser(browser: Browser) -> None:
    playwright = getattr(browser, "_playwright_ref", None)
    browser.close()
    if playwright:
        playwright.stop()


def pick_or_open_page(browser: Browser, apply_url: str | None, page_url: str | None) -> Page:
    pages: list[Page] = []
    for context in browser.contexts:
        pages.extend(context.pages)

    if page_url:
        needle = page_url.lower()
        for page in pages:
            if needle in page.url.lower():
                return page

    if apply_url:
        if pages:
            page = pages[0]
        else:
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            page = context.new_page()
        page.goto(apply_url, wait_until="domcontentloaded")
        page.wait_for_timeout(1500)
        return page

    if len(pages) == 1:
        return pages[0]

    urls = "\n  ".join(page.url for page in pages) or "(none)"
    raise SystemExit(
        "Could not pick a browser tab. Pass --apply-url or --page-url.\n"
        f"Open tabs:\n  {urls}"
    )


def parse_password_file(path: Path) -> tuple[str | None, str | None]:
    text = path.read_text()
    email = None
    password = None
    for line in text.splitlines():
        if line.lower().startswith("email:"):
            email = line.split(":", 1)[1].strip()
        elif line.lower().startswith("password:"):
            password = line.split(":", 1)[1].strip()
    return email, password


def uk_sign_in_if_needed(page: Page, email: str | None, password: str | None) -> None:
    url = page.url.lower()
    if "signin" not in url and "login" not in url and "auth" not in url:
        return
    if not email or not password:
        raise SystemExit(
            "Sign-in page detected but no credentials provided. "
            "Pass --email/--password or --password-file."
        )

    page.wait_for_load_state("domcontentloaded")

    email_box = page.locator(
        "input[name='username'], input[type='email'], "
        "input[autocomplete='email'], input[autocomplete='username']"
    ).first
    password_box = page.locator("input[type='password']").first

    if email_box.count() == 0 or password_box.count() == 0:
        raise SystemExit(f"Could not find login fields on {page.url}")

    email_box.fill(email)
    password_box.fill(password)

    submit = page.get_by_role(
        "button",
        name=re.compile(r"sign in|log in|continue|next", re.IGNORECASE),
    )
    if submit.count() == 0:
        submit = page.locator("button[type='submit'], input[type='submit']")
    submit.first.click()
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2500)


def button_locator(page: Page, label: str, index: int, exact: bool):
    pattern = re.compile(re.escape(label), re.IGNORECASE) if not exact else None
    candidates = [
        page.get_by_role("button", name=pattern or label, exact=exact),
        page.get_by_role("link", name=pattern or label, exact=exact),
        page.locator(f"button:has-text('{label}')"),
        page.locator(f"[role='button']:has-text('{label}')"),
    ]
    for candidate in candidates:
        if candidate.count() > index:
            return candidate.nth(index)
    raise SystemExit(f"No upload button matched {label!r} at index {index}")


def file_input_near_button(button) -> object | None:
    scopes = [
        button.locator(
            "xpath=ancestor::*[count(.//input[@type='file']) > 0][1]//input[@type='file']"
        ),
        button.locator("xpath=ancestor-or-self::*//input[@type='file']"),
    ]
    for scope in scopes:
        if scope.count() > 0:
            return scope.first
    return None


def upload_file(
    page: Page,
    file_path: Path,
    button: str | None,
    button_index: int,
    exact: bool,
    file_input: int | None,
) -> None:
    file_path = file_path.resolve()
    if not file_path.is_file():
        raise SystemExit(f"File not found: {file_path}")

    page.wait_for_load_state("domcontentloaded")

    if file_input is not None:
        inputs = page.locator("input[type='file']")
        if inputs.count() <= file_input:
            raise SystemExit(f"Only {inputs.count()} file input(s); requested index {file_input}")
        inputs.nth(file_input).set_input_files(str(file_path))
    else:
        if not button:
            raise SystemExit("Provide --button or --file-input")
        target = button_locator(page, button, button_index, exact)
        target.scroll_into_view_if_needed()
        nearby = file_input_near_button(target)
        if nearby and nearby.count() > 0:
            nearby.set_input_files(str(file_path))
        else:
            with page.expect_file_chooser(timeout=10_000) as chooser_info:
                target.click()
            chooser_info.value.set_files(str(file_path))

    page.wait_for_timeout(3000)
    print(f"Uploaded {file_path.name} on {page.url}")


def cmd_open(args: argparse.Namespace) -> None:
    ensure_chrome(args.cdp)
    browser = connect_browser(args.cdp)
    try:
        page = pick_or_open_page(browser, args.apply_url, args.page_url)
        email = args.email
        password = args.password
        if args.password_file:
            file_email, file_password = parse_password_file(Path(args.password_file))
            email = email or file_email
            password = password or file_password
        uk_sign_in_if_needed(page, email, password)
        print(f"Ready: {page.url}")
    finally:
        close_browser(browser)


def cmd_upload(args: argparse.Namespace) -> None:
    ensure_chrome(args.cdp)
    browser = connect_browser(args.cdp)
    try:
        page = pick_or_open_page(browser, args.apply_url, args.page_url)
        email = args.email
        password = args.password
        if args.password_file:
            file_email, file_password = parse_password_file(Path(args.password_file))
            email = email or file_email
            password = password or file_password
        uk_sign_in_if_needed(page, email, password)

        if args.apply_url and args.apply_url not in page.url:
            page.goto(args.apply_url, wait_until="domcontentloaded")
            page.wait_for_timeout(1500)
            uk_sign_in_if_needed(page, email, password)

        upload_file(
            page,
            Path(args.file),
            args.button,
            args.button_index,
            args.exact,
            args.file_input,
        )
    finally:
        close_browser(browser)


def add_shared_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--cdp", default=DEFAULT_CDP)
    parser.add_argument("--apply-url")
    parser.add_argument("--page-url")
    parser.add_argument("--email")
    parser.add_argument("--password")
    parser.add_argument("--password-file")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="CDP job browser helper")
    add_shared_args(parser)

    sub = parser.add_subparsers(dest="command", required=True)

    open_cmd = sub.add_parser("open", help="Launch/connect Chrome and open the apply page")
    add_shared_args(open_cmd)
    open_cmd.set_defaults(func=cmd_open)

    upload_cmd = sub.add_parser("upload", help="Open/sign in and upload a file")
    add_shared_args(upload_cmd)
    upload_cmd.add_argument("--file", "-f", required=True)
    upload_cmd.add_argument("--button", "-b")
    upload_cmd.add_argument("--button-index", type=int, default=0)
    upload_cmd.add_argument("--exact", action="store_true")
    upload_cmd.add_argument("--file-input", type=int)
    upload_cmd.set_defaults(func=cmd_upload)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
