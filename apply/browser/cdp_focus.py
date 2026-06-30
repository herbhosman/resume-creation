"""Control whether CDP automation activates the Chrome window (macOS Spaces steal focus)."""

from __future__ import annotations

import os

from playwright.sync_api import Page


def should_steal_focus() -> bool:
    """Return True only when JOB_BROWSER_STEAL_FOCUS is explicitly enabled."""
    return os.environ.get("JOB_BROWSER_STEAL_FOCUS", "").lower() in ("1", "true", "yes", "on")


def focus_page(page: Page) -> None:
    """Bring the page to front only if the user opted in via JOB_BROWSER_STEAL_FOCUS=1."""
    if should_steal_focus():
        page.bring_to_front()
