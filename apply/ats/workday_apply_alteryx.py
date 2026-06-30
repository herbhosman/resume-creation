#!/usr/bin/env python3
"""Fill Alteryx Workday application through Review (no submit unless --submit)."""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from playwright.sync_api import Page, sync_playwright

from lib.config import (
    APPLICANT_EMAIL,
    APPLICANT_FIRST_NAME,
    APPLICANT_LAST_NAME,
    APPLICANT_LINKEDIN,
    APPLICANT_NAME,
    APPLICANT_PHONE_DIGITS,
    CDP_URL,
)
from lib.paths import resolve_applicant_profile, resolve_exports_dir

SCRIPT_DIR = ROOT
PROFILE = json.loads(resolve_applicant_profile().read_text(encoding="utf-8"))
JOB_DIR = resolve_exports_dir() / "alteryx-software-engineer"
RESUME_PDF = JOB_DIR / "Resume.pdf"
COVER_PDF = JOB_DIR / "Cover Letter.pdf"
CDP = CDP_URL
SALARY = "133000"
LINKEDIN = APPLICANT_LINKEDIN

COMPANIES = [
    "Self-employed",
    "Caesars Entertainment, Inc.",
    "Hoodoo Digital",
    "Pluralsight",
    "Adobe",
    "Brigham Young University",
]


def pick_page(browser):
    for ctx in browser.contexts:
        for pg in ctx.pages:
            if "alteryx.wd108" in pg.url:
                return pg
    raise SystemExit("No Alteryx tab found in CDP Chrome")


def current_step(page: Page) -> tuple[int, int, str]:
    body = page.locator("body").inner_text()
    m = re.search(r"current step (\d+) of (\d+)", body, re.I)
    n, total = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    header = page.locator("[data-automation-id='pageHeaderTitle']")
    title = header.inner_text().strip() if header.count() else ""
    if not title:
        # Workday often repeats the active step name after the stepper list.
        names = [
            "My Information",
            "My Experience",
            "Application Questions 1 of 2",
            "Application Questions 2 of 2",
            "Voluntary Disclosures",
            "Self Identify",
            "Review",
        ]
        for name in names:
            if re.search(rf"^{re.escape(name)}$", body, re.M):
                title = name
                break
    return n, total, title


def step_label(page: Page) -> str:
    n, total, title = current_step(page)
    return f"step {n}/{total} — {title}" if title else f"step {n}/{total}"


def click_next(page: Page) -> None:
    btn = page.locator("[data-automation-id='pageFooterNextButton']")
    btn.scroll_into_view_if_needed()
    btn.click(force=True)
    page.wait_for_timeout(2500)


def pick_multiselect(page: Page, input_selector: str, option: str) -> None:
    inp = page.locator(input_selector)
    inp.click(force=True)
    inp.fill(option)
    page.wait_for_timeout(700)
    opt = page.get_by_role("option", name=option)
    if opt.count() == 0:
        opt = page.locator("[data-automation-id='promptOption']").filter(has_text=option)
    opt.first.click(force=True)
    page.wait_for_timeout(400)


def pick_dropdown(page: Page, field_id: str, option: str) -> None:
    wrap = page.locator(f"[data-automation-id='{field_id}']")
    wrap.scroll_into_view_if_needed()
    wrap.locator("button").first.click(force=True)
    page.wait_for_timeout(700)
    opt = page.get_by_role("option", name=option)
    if opt.count() == 0:
        opt = page.locator("[data-automation-id='promptOption']").filter(has_text=option)
    opt.first.click(force=True)
    page.wait_for_timeout(400)


def pick_radio_no(page: Page, field_id: str) -> None:
    wrap = page.locator(f"[data-automation-id='{field_id}']")
    no = wrap.get_by_role("radio", name=re.compile(r"^No$", re.I))
    if no.count():
        no.first.click(force=True)
    else:
        wrap.locator("input[type='radio'][value='false']").click(force=True)


def pick_state(page: Page, state: str) -> None:
    page.locator("#name--legalName--lastName").click(force=True)
    page.wait_for_timeout(200)
    page.locator("#address--countryRegion").click(force=True)
    page.wait_for_timeout(500)
    page.keyboard.type(state[:5], delay=40)
    page.wait_for_timeout(800)
    page.get_by_role("option", name=re.compile(state, re.I)).first.click(force=True)
    page.wait_for_timeout(400)


def fill_my_information(page: Page) -> None:
    # Clear wrong source selections, then pick Job Posting (closest to LinkedIn listing).
    for charm in page.locator("[data-automation-id='formField-source'] [data-automation-id='DELETE_charm']").all():
        charm.click(force=True)
        page.wait_for_timeout(250)
    pick_multiselect(page, "#source--source", "Job Posting")
    pick_radio_no(page, "formField-candidateIsPreviousWorker")
    page.locator("#name--legalName--firstName").fill(APPLICANT_FIRST_NAME)
    page.locator("#name--legalName--lastName").fill(APPLICANT_LAST_NAME)
    page.locator("#address--addressLine1").fill(PROFILE["address"]["line1"])
    page.locator("#address--city").fill(PROFILE["address"]["city"])
    pick_state(page, PROFILE["address"]["state"])
    page.locator("#address--postalCode").fill(PROFILE["address"]["zip"])
    pick_dropdown(page, "formField-phoneType", "Mobile")
    page.locator("#phoneNumber--phoneNumber").fill(APPLICANT_PHONE_DIGITS)


def fill_experience(page: Page) -> None:
    if page.locator("input[type='file']").count():
        page.locator("input[type='file']").first.set_input_files(str(RESUME_PDF.resolve()))
        page.wait_for_timeout(2000)

    linkedin = page.locator("[data-automation-id='formField-linkedInAccount'] input")
    if linkedin.count():
        linkedin.first.fill(LINKEDIN)

    companies = page.locator("[data-automation-id='formField-companyName'] input")
    for i in range(companies.count()):
        if not companies.nth(i).input_value().strip():
            if i < len(COMPANIES):
                companies.nth(i).fill(COMPANIES[i])


def fill_question_fields(page: Page) -> None:
    body = page.locator("body").inner_text()

    for field in page.locator("[data-automation-id^='formField-']").all():
        aid = field.get_attribute("data-automation-id") or ""
        label = field.inner_text().split("\n")[0][:120]
        ll = label.lower()

        if field.locator("button[aria-haspopup='listbox']").count():
            btn = field.locator("button[aria-haspopup='listbox']").first
            if "select one" in btn.inner_text().lower() or "0 items" in btn.inner_text().lower():
                if "authorized" in ll or "legally authorized" in ll:
                    pick_dropdown(page, aid, "Yes")
                elif "sponsor" in ll or "visa" in ll or "immigration" in ll:
                    pick_dropdown(page, aid, "No")
                elif "18" in ll:
                    pick_dropdown(page, aid, "Yes")
                elif "travel" in ll:
                    pick_dropdown(page, aid, "Less than 10%")
                elif "previously employed" in ll or "former" in ll or "worked for" in ll:
                    pick_dropdown(page, aid, "No")
                elif "non-compete" in ll or "noncompete" in ll:
                    pick_dropdown(page, aid, "No")
                elif "related to" in ll and "employee" in ll:
                    pick_dropdown(page, aid, "No")
                elif "referred" in ll:
                    pick_dropdown(page, aid, "No")
                elif "government" in ll or "military" in ll:
                    pick_dropdown(page, aid, "No")
                elif "salary" in ll and "range" in ll:
                    pick_dropdown(page, aid, "$130,000 - $140,000")
                elif "salary" in ll:
                    pick_dropdown(page, aid, "$130,000 - $140,000")
                elif "hear" in ll:
                    pick_dropdown(page, aid, "LinkedIn")
                elif "country" in ll and "phone" not in ll:
                    pass
                else:
                    print(f"  dropdown unresolved: {label[:80]} ({aid})")

        for inp in field.locator("input[type='text'], textarea").all():
            iid = inp.get_attribute("id") or ""
            if inp.input_value().strip():
                continue
            if "salary" in ll or "compensation" in ll or "pay" in ll:
                inp.fill(SALARY)
            elif "linkedin" in ll:
                inp.fill(LINKEDIN)
            elif "start" in ll and "date" in ll:
                inp.fill("07/01/2026")
            elif "available" in ll:
                inp.fill("07/01/2026")
            elif "hear" in ll and "other" in ll:
                inp.fill("LinkedIn")
            elif iid.startswith("primaryQuestionnaire"):
                if "salary" in ll or "compensation" in ll:
                    inp.fill(SALARY)
                elif "linkedin" in ll:
                    inp.fill(LINKEDIN)
                elif "date" in ll:
                    inp.fill("07/01/2026")

        for cb in field.locator("input[type='checkbox']").all():
            if not cb.is_checked():
                if any(k in ll for k in ("agree", "certify", "terms", "acknowledge")):
                    cb.check(force=True)


def fill_voluntary(page: Page) -> None:
    for field_id, option in [
        ("formField-gender", PROFILE["eeo"]["gender"]),
        ("formField-hispanicLatino", PROFILE["eeo"]["hispanic_origin"]),
        ("formField-ethnicity", PROFILE["eeo"]["race"]),
        ("formField-veteranStatus", PROFILE["eeo"]["veteran"]),
    ]:
        wrap = page.locator(f"[data-automation-id='{field_id}']")
        if not wrap.count():
            continue
        try:
            pick_dropdown(page, field_id, option)
        except Exception as exc:
            print(f"  voluntary {field_id}: {exc}")

    terms = page.locator("#termsAndConditions--acceptTermsAndAgreements")
    if terms.count() and not terms.is_checked():
        terms.check(force=True)


def fill_self_identify(page: Page) -> None:
    name = page.locator("#selfIdentifiedDisabilityData--name")
    if name.count() and not name.input_value().strip():
        name.fill(APPLICANT_NAME)

    for part, val in [
        ("dateSectionMonth-input", "06"),
        ("dateSectionDay-input", "22"),
        ("dateSectionYear-input", "2026"),
    ]:
        loc = page.locator(f"[id*='dateSignedOn-{part}']")
        if loc.count() and not loc.first.input_value().strip():
            loc.first.fill(val)

    disability = page.locator("[data-automation-id='formField-disabilityStatus']")
    if disability.count():
        opt = disability.get_by_text(PROFILE["eeo"]["disability"], exact=False)
        if opt.count():
            opt.first.click(force=True)
        else:
            cb = disability.locator("input[type='checkbox']").first
            if cb.count():
                cb.check(force=True)


def handle_step(page: Page) -> bool:
    """Fill the active step. Return False when at Review."""
    n, total, title = current_step(page)
    print(f"Handling {step_label(page)}")

    if title == "My Information" or (n == 1 and not title):
        fill_my_information(page)
    elif title == "My Experience" or n == 2:
        fill_experience(page)
    elif "Application Questions" in title or n in (3, 4):
        fill_question_fields(page)
    elif title == "Voluntary Disclosures" or n == 5:
        fill_voluntary(page)
    elif title == "Self Identify" or n == 6:
        fill_self_identify(page)
    elif title == "Review" or n == total:
        print("At Review — stopping before submit.")
        return False

    click_next(page)
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--submit", action="store_true")
    args = parser.parse_args()

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(CDP)
        page = pick_page(browser)

        for _ in range(12):
            body = page.locator("body").inner_text()
            if "Sign In" in body and page.locator("[data-automation-id='signInSubmitButton']").count():
                page.locator("[data-automation-id='email']").fill(APPLICANT_EMAIL)
                page.locator("[data-automation-id='password']").fill("AyApply2026!H7")
                page.locator("[data-automation-id='signInSubmitButton']").click(force=True)
                page.wait_for_timeout(4000)
                continue

            n, total, title = current_step(page)
            if title == "Review" or n == total:
                print(step_label(page))
                print("Ready for review.")
                break

            if not handle_step(page):
                break
            time.sleep(0.5)

        if args.submit:
            submit = page.locator("[data-automation-id='pageFooterNextButton']")
            if submit.count() and re.search(r"submit", submit.inner_text(), re.I):
                submit.click(force=True)
                page.wait_for_timeout(5000)
                print("Submitted:", page.url)

        print("Final URL:", page.url)
        browser.close()


if __name__ == "__main__":
    main()
