#!/usr/bin/env python3
"""
Upload a file on a job application page without using the OS file picker.

Works across most ATS sites (UKG UltiPro, Workday, Greenhouse, Lever, etc.)
by either intercepting the file-chooser event after a button click, or by
setting files directly on a hidden <input type="file">.

Examples:
  # Resume at top of UKG UltiPro apply page
  python playwright_upload.py \\
      --button "Upload Resume" \\
      --file resume/job-exports/onestream-software-engineer-i/resume-ats.pdf

  # Cover letter / attachment lower on the same page (second matching button)
  python playwright_upload.py \\
      --button "Upload a file" \\
      --button-index 1 \\
      --file resume/job-exports/onestream-software-engineer-i/cover-letter-ats.pdf

  # Direct file input (0 = first on page, 1 = second, etc.)
  python playwright_upload.py --file-input 0 --file resume-ats.pdf

  # Attach to Chrome you already have open (must start Chrome with remote debugging)
  python playwright_upload.py --cdp http://127.0.0.1:9222 \\
      --page-url "ultipro.com" \\
      --button "Upload Resume" \\
      --file resume-ats.pdf

  # See what upload controls exist on the current page
  python playwright_upload.py --url "https://..." --list-uploads

One-time setup:
  pip install playwright
  playwright install chromium
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from playwright.sync_api import (
    Browser,
    Locator,
    Page,
    Playwright,
    sync_playwright,
)


def resolve_file(path: str) -> Path:
    file_path = Path(path).expanduser().resolve()
    if not file_path.is_file():
        raise SystemExit(f"File not found: {file_path}")
    return file_path


def pick_page(browser: Browser, page_url: str | None) -> Page:
    contexts = browser.contexts
    pages: list[Page] = []
    for context in contexts:
        pages.extend(context.pages)

    if not pages:
        raise SystemExit(
            "No open browser tabs found. Open the application page first, "
            "or pass --url to navigate in a new tab."
        )

    if page_url:
        needle = page_url.lower()
        for page in pages:
            if needle in page.url.lower():
                return page
        open_urls = "\n  ".join(page.url for page in pages)
        raise SystemExit(
            f"No tab URL contains {page_url!r}. Open tabs:\n  {open_urls}"
        )

    if len(pages) == 1:
        return pages[0]

    open_urls = "\n  ".join(page.url for page in pages)
    raise SystemExit(
        "Multiple tabs are open. Pass --page-url with a unique substring.\n"
        f"Open tabs:\n  {open_urls}"
    )


def button_locator(page: Page, label: str, index: int, exact: bool) -> Locator:
    pattern = re.compile(re.escape(label), re.IGNORECASE) if not exact else None
    candidates = [
        page.get_by_role("button", name=pattern or label, exact=exact),
        page.get_by_role("link", name=pattern or label, exact=exact),
        page.locator(f"button:has-text('{label}')"),
        page.locator(f"[role='button']:has-text('{label}')"),
        page.locator(f"label:has-text('{label}')"),
    ]

    for candidate in candidates:
        count = candidate.count()
        if count == 0:
            continue
        if index >= count:
            continue
        return candidate.nth(index)

    raise SystemExit(
        f"No upload button matched label={label!r} at index={index}. "
        "Run with --list-uploads to inspect the page."
    )


def file_input_locator(page: Page, index: int | None, selector: str | None) -> Locator:
    if selector:
        locator = page.locator(selector)
        if locator.count() == 0:
            raise SystemExit(f"No element matched file input selector: {selector!r}")
        return locator.first

    inputs = page.locator("input[type='file']")
    count = inputs.count()
    if count == 0:
        raise SystemExit(
            "No <input type='file'> elements on the page. "
            "Try --button instead, or run with --list-uploads."
        )
    if index is None:
        index = 0
    if index >= count:
        raise SystemExit(
            f"Requested --file-input {index}, but only {count} file input(s) exist."
        )
    return inputs.nth(index)


def file_input_near_button(button: Locator) -> Locator | None:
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


def upload_via_button(page: Page, label: str, index: int, exact: bool, file_path: Path) -> None:
    target = button_locator(page, label, index, exact)
    target.scroll_into_view_if_needed()

    nearby = file_input_near_button(target)
    if nearby and nearby.count() > 0:
        nearby.set_input_files(str(file_path))
        return

    with page.expect_file_chooser(timeout=10_000) as chooser_info:
        target.click()
    chooser = chooser_info.value
    chooser.set_files(str(file_path))


def upload_via_file_input(
    page: Page, index: int | None, selector: str | None, file_path: Path
) -> None:
    target = file_input_locator(page, index, selector)
    target.set_input_files(str(file_path))


def list_upload_controls(page: Page) -> None:
    print(f"Page: {page.url}\n")

    file_inputs = page.locator("input[type='file']")
    input_count = file_inputs.count()
    print(f"File inputs ({input_count}):")
    for i in range(input_count):
        input_el = file_inputs.nth(i)
        name = input_el.get_attribute("name") or ""
        aria = input_el.get_attribute("aria-label") or ""
        accept = input_el.get_attribute("accept") or ""
        visible = input_el.is_visible()
        print(f"  [{i}] visible={visible} name={name!r} aria-label={aria!r} accept={accept!r}")

    patterns = [
        "upload resume",
        "upload a file",
        "upload file",
        "attach",
        "choose file",
        "select file",
        "add document",
    ]
    print("\nLikely upload buttons/links:")
    seen: set[str] = set()
    for pattern in patterns:
        for role in ("button", "link"):
            matches = page.get_by_role(role, name=re.compile(pattern, re.IGNORECASE))
            for i in range(matches.count()):
                el = matches.nth(i)
                text = " ".join(el.inner_text().split())
                if not text or text in seen:
                    continue
                seen.add(text)
                print(f"  - {text!r}")


def connect_browser(playwright: Playwright, args: argparse.Namespace) -> tuple[Browser, bool]:
    if args.cdp:
        browser = playwright.chromium.connect_over_cdp(args.cdp)
        return browser, False

    launch_kwargs: dict = {"headless": not args.headed}
    if args.slow_mo:
        launch_kwargs["slow_mo"] = args.slow_mo

    if args.persist:
        context = playwright.chromium.launch_persistent_context(
            args.persist, headless=not args.headed, slow_mo=args.slow_mo or 0
        )
        if context.pages:
            page = context.pages[0]
        else:
            page = context.new_page()
        if args.url:
            page.goto(args.url, wait_until="domcontentloaded")
        browser = context.browser
        if browser is None:
            raise SystemExit("Persistent context did not expose a browser handle.")
        return browser, True

    browser = playwright.chromium.launch(**launch_kwargs)
    return browser, False


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Upload a file on a job application page via Playwright."
    )
    parser.add_argument("--file", "-f", help="Path to the file to upload")
    parser.add_argument(
        "--button",
        "-b",
        help="Accessible label or visible text of the upload button/link",
    )
    parser.add_argument(
        "--button-index",
        type=int,
        default=0,
        help="Which match to use when several buttons share similar text (default: 0)",
    )
    parser.add_argument(
        "--exact",
        action="store_true",
        help="Require an exact button label match instead of substring match",
    )
    parser.add_argument(
        "--file-input",
        type=int,
        help="Upload via the nth <input type='file'> on the page (0-based)",
    )
    parser.add_argument(
        "--file-input-selector",
        help="CSS selector for a specific <input type='file'>",
    )
    parser.add_argument("--url", help="Navigate to this URL before uploading")
    parser.add_argument(
        "--page-url",
        help="When attaching over CDP, pick the tab whose URL contains this text",
    )
    parser.add_argument(
        "--cdp",
        help="Connect to an existing Chromium browser, e.g. http://127.0.0.1:9222",
    )
    parser.add_argument(
        "--persist",
        help="Persistent browser profile directory (keeps logins between runs)",
    )
    parser.add_argument(
        "--headed",
        action="store_true",
        help="Show the browser window (default when not using --cdp)",
    )
    parser.add_argument("--slow-mo", type=int, default=0, help="Slow motion in ms")
    parser.add_argument(
        "--wait",
        type=float,
        default=2.0,
        help="Seconds to wait after upload for parsing/progress UI",
    )
    parser.add_argument(
        "--list-uploads",
        action="store_true",
        help="List file inputs and likely upload buttons, then exit",
    )
    args = parser.parse_args()

    if args.list_uploads:
        if not args.url and not args.cdp:
            raise SystemExit("--list-uploads requires --url or --cdp")
    elif not args.file:
        parser.error("--file is required unless using --list-uploads")
    elif not args.button and args.file_input is None and not args.file_input_selector:
        parser.error("Provide --button, --file-input, or --file-input-selector")

    file_path = resolve_file(args.file) if args.file else None

    with sync_playwright() as playwright:
        browser, using_persistent_context = connect_browser(playwright, args)

        try:
            if using_persistent_context:
                page = pick_page(browser, args.page_url)
            elif args.cdp:
                page = pick_page(browser, args.page_url)
            else:
                context = browser.new_context()
                page = context.new_page()
                if args.url:
                    page.goto(args.url, wait_until="domcontentloaded")
                elif not args.list_uploads:
                    raise SystemExit(
                        "Without --cdp, pass --url so the script can open the application page."
                    )

            page.wait_for_load_state("domcontentloaded")

            if args.list_uploads:
                list_upload_controls(page)
                return

            assert file_path is not None
            if args.file_input is not None or args.file_input_selector:
                upload_via_file_input(page, args.file_input, args.file_input_selector, file_path)
            else:
                assert args.button is not None
                upload_via_button(page, args.button, args.button_index, args.exact, file_path)

            page.wait_for_timeout(int(args.wait * 1000))
            print(f"Uploaded {file_path.name} successfully.")
        finally:
            if args.cdp:
                browser.close()
            elif using_persistent_context:
                browser.close()
            else:
                browser.close()


if __name__ == "__main__":
    main()
