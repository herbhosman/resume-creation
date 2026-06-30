"""Paylocity recruiting site helpers (2000recruiting.paylocity.com)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from playwright.sync_api import Page

from lib.config import (
    APPLICANT_ADDRESS_LINE1,
    APPLICANT_COUNTY,
    APPLICANT_EMAIL,
    APPLICANT_FIRST_NAME,
    APPLICANT_LAST_NAME,
    APPLICANT_LINKEDIN,
    APPLICANT_PHONE_DIGITS,
    APPLICANT_STATE,
    SALARY_EXPECTATION,
    START_DATE,
    primary_education,
)


def fid(page: Page, field_id: str):
    return page.locator(f'[id="{field_id}"]')


def fill_id(page: Page, field_id: str, value: str) -> None:
    loc = fid(page, field_id)
    if loc.count() == 0:
        return
    loc.scroll_into_view_if_needed()
    if loc.input_value().strip() != value.strip():
        loc.fill(value)


def pick_combo(page: Page, field_id: str, option: str) -> None:
    box = fid(page, field_id)
    if box.count() == 0:
        return
    txt = box.inner_text().strip()
    if option.lower() in txt.lower() and "--" not in txt:
        return
    box.click()
    page.wait_for_timeout(400)
    page.locator(f'[id="{field_id}__listbox"] [role="option"]', has_text=option).first.click()
    page.wait_for_timeout(400)


def set_state(page: Page, abbrev: str = "CA") -> None:
    page.locator("#public-site-address-us-state-select-wrapper").click()
    page.wait_for_selector(
        "#public-site-address-us-state-dropdown-list-container", state="visible"
    )
    row = page.locator(
        f"#public-site-address-us-state-dropdown-list-container [title='{abbrev}']"
    )
    if row.count():
        row.first.click()
    else:
        page.locator(
            f"#public-site-address-us-state-dropdown-list-container >> text={abbrev}"
        ).first.click()
    page.wait_for_timeout(400)


def click_next(page: Page) -> None:
    nxt = page.get_by_role("button", name=re.compile("Next", re.I))
    nxt.first.scroll_into_view_if_needed()
    nxt.first.click()
    page.wait_for_timeout(4500)


def fill_step1(page: Page, profile: dict, resume_pdf: Path, cover_pdf: Path) -> None:
    addr = profile["address"]
    body = page.inner_text("body")

    if "Resume.pdf" not in body and resume_pdf.name not in body:
        inp = (
            page.locator("#btn-resume")
            if page.locator("#btn-resume").count()
            else page.locator("#btn-forceResume")
        )
        inp.set_input_files(str(resume_pdf))
        page.wait_for_timeout(5000)

    if cover_pdf.name not in body:
        page.locator("#btn-coverLetter").set_input_files(str(cover_pdf))
        page.wait_for_timeout(2500)

    fill_id(page, "info.firstName", APPLICANT_FIRST_NAME)
    fill_id(page, "info.lastName", APPLICANT_LAST_NAME)
    fill_id(page, "info.email", APPLICANT_EMAIL)
    fill_id(page, "info.cellPhone", APPLICANT_PHONE_DIGITS)
    pick_combo(page, "info.smsOptedIn", "Yes")
    fill_id(page, "public-site-address-address-1", APPLICANT_ADDRESS_LINE1)
    fill_id(page, "public-site-address-city", addr["city"])
    fill_id(page, "public-site-address-county", APPLICANT_COUNTY)
    fill_id(page, "public-site-address-zip", addr["zip"])
    state_abbrev = APPLICANT_STATE if len(APPLICANT_STATE) == 2 else "CA"
    set_state(page, state_abbrev)
    d = fid(page, "info.dateAvailableToStart")
    d.click()
    d.fill(START_DATE)
    page.keyboard.press("Tab")
    page.wait_for_timeout(300)
    fill_id(page, "info.linkedIn", APPLICANT_LINKEDIN)
    fill_id(page, "info.desiredSalaryDescription", SALARY_EXPECTATION)
    page.locator('input[name="info.howDidYouHearAboutUs"][value="LinkedIn"]').check()
    pick_combo(page, "info.haveYouWorkedWithUsBefore", "No")

    edu = primary_education()
    fill_id(page, "educationHistory.name.0", edu.get("institution", "Example University"))
    fill_id(page, "educationHistory.areaOfStudy.0", edu.get("field", "Computer Science"))
    pick_combo(page, "educationHistory.didYouGraduate.0", edu.get("graduated", "Yes"))

    # Resume autofill may populate work history; ensure current role end handled.
    cw = fid(page, "workHistory.currentlyWorkingHere.0")
    if cw.count() and not cw.is_checked():
        cw.check()
