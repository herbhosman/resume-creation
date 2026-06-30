#!/usr/bin/env python3
"""Fill Ascensus Workday application through Review (no submit unless --submit)."""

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
JOB_DIR = resolve_exports_dir() / "ascensus-software-engineer"
RESUME_PDF = JOB_DIR / "Resume.pdf"
COVER_PDF = JOB_DIR / "Cover Letter.pdf"
CDP = CDP_URL
SALARY = "150000"
LINKEDIN = APPLICANT_LINKEDIN

JOBS = [
    {
        "title": "Freelance Software Engineer",
        "company": "Self-employed",
        "location": "Ventura, CA",
        "current": True,
        "start": ("01", "2023"),
        "end": None,
        "desc": "Python services, REST API integrations, AI agent workflow automation, and production debugging for contract clients.",
    },
    {
        "title": "Engineering Manager",
        "company": "Caesars Entertainment, Inc.",
        "location": "Remote",
        "current": False,
        "start": ("07", "2021"),
        "end": ("12", "2022"),
        "desc": "Hands-on engineering leadership for large digital customer experiences; production debugging and integration fixes.",
    },
    {
        "title": "Senior Software Engineer",
        "company": "Hoodoo Digital",
        "location": "Salt Lake City, UT",
        "current": False,
        "start": ("09", "2019"),
        "end": ("07", "2021"),
        "desc": "Java server-side components and REST integrations with post-launch support and cross-team troubleshooting.",
    },
    {
        "title": "Software Engineer",
        "company": "Pluralsight",
        "location": "South Jordan, UT",
        "current": False,
        "start": ("09", "2016"),
        "end": ("09", "2019"),
        "desc": "Marketing platform engineering with Salesforce, Marketo, and Adobe Target API integrations.",
    },
    {
        "title": "Software Engineer",
        "company": "Adobe",
        "location": "Lehi, UT",
        "current": False,
        "start": ("03", "2012"),
        "end": ("09", "2016"),
        "desc": "High-traffic web application development and commerce API integrations for global marketing properties.",
    },
]


def pick_page(browser):
    for ctx in browser.contexts:
        for pg in ctx.pages:
            if "ascensushr" in pg.url:
                return pg
    raise SystemExit("No Ascensus tab found in CDP Chrome")


def current_step(page: Page) -> tuple[int, int, str]:
    body = page.locator("body").inner_text()
    m = re.search(r"current step (\d+) of (\d+)", body, re.I)
    n, total = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    header = page.locator("[data-automation-id='pageHeaderTitle']")
    title = header.inner_text().strip() if header.count() else ""
    if not title:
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


def pick_button_dropdown(page: Page, field_id: str, option: str) -> None:
    wrap = page.locator(f"[data-automation-id='{field_id}']")
    if not wrap.count():
        return
    wrap.scroll_into_view_if_needed()
    wrap.locator("button").first.click(force=True)
    page.wait_for_timeout(700)
    opt = page.get_by_role("option", name=re.compile(re.escape(option), re.I))
    if opt.count() == 0:
        opt = page.get_by_role("option").filter(has_text=option)
    opt.first.click(force=True)
    page.wait_for_timeout(400)


def pick_radio_no(page: Page, field_id: str) -> None:
    wrap = page.locator(f"[data-automation-id='{field_id}']")
    no = wrap.get_by_role("radio", name=re.compile(r"^No$", re.I))
    if no.count():
        no.first.click(force=True)
    else:
        wrap.locator("input[type='radio'][value='false']").click(force=True)


def fill_job(page: Page, prefix: str, job: dict) -> None:
    page.locator(f"#{prefix}--jobTitle").fill(job["title"])
    page.locator(f"#{prefix}--companyName").fill(job["company"])
    page.locator(f"#{prefix}--location").fill(job["location"])
    sm, sy = job["start"]
    page.locator(f"#{prefix}--startDate-dateSectionMonth-input").fill(sm)
    page.locator(f"#{prefix}--startDate-dateSectionYear-input").fill(sy)
    cb = page.locator(f"#{prefix}--currentlyWorkHere")
    if job.get("current"):
        if not cb.is_checked():
            cb.click(force=True)
    elif cb.is_checked():
        cb.click(force=True)
        if job.get("end"):
            em, ey = job["end"]
            page.locator(f"#{prefix}--endDate-dateSectionMonth-input").fill(em)
            page.locator(f"#{prefix}--endDate-dateSectionYear-input").fill(ey)
    elif job.get("end"):
        em, ey = job["end"]
        page.locator(f"#{prefix}--endDate-dateSectionMonth-input").fill(em)
        page.locator(f"#{prefix}--endDate-dateSectionYear-input").fill(ey)
    if job.get("desc"):
        page.locator(f"#{prefix}--roleDescription").fill(job["desc"])


def ensure_work_entries(page: Page) -> None:
    while page.locator('[data-automation-id="formField-jobTitle"]').count() < len(JOBS):
        add = page.locator("[data-automation-id='add-button']").first
        add.scroll_into_view_if_needed()
        add.click(force=True)
        page.wait_for_timeout(1500)

    prefixes = page.evaluate(
        """() => [...document.querySelectorAll('input[id*="--jobTitle"]')].map(e => e.id.replace('--jobTitle',''))"""
    )
    for prefix, job in zip(prefixes, JOBS):
        title = page.locator(f"#{prefix}--jobTitle").input_value().strip()
        if not title:
            fill_job(page, prefix, job)
            page.wait_for_timeout(300)


def upload_files(page: Page) -> None:
    files = page.locator("input[type='file']")
    if not files.count():
        return
    if RESUME_PDF.exists():
        files.first.set_input_files(str(RESUME_PDF.resolve()))
        page.wait_for_timeout(2500)
    if files.count() > 1 and COVER_PDF.exists():
        files.nth(1).set_input_files(str(COVER_PDF.resolve()))
        page.wait_for_timeout(1500)
    elif COVER_PDF.exists():
        # Some Workday sites expose a second file input after resume upload.
        extra = page.locator("input[type='file']")
        if extra.count() > 1:
            extra.nth(1).set_input_files(str(COVER_PDF.resolve()))
            page.wait_for_timeout(1500)


def fill_education(page: Page) -> None:
    school = page.locator("#education-6--schoolName")
    if school.count() and not school.input_value().strip():
        school.fill("Brigham Young University")
    fos = page.locator("#education-6--fieldOfStudy")
    if fos.count() and not fos.input_value().strip():
        fos.fill("Information Systems")
    degree_btn = page.locator("#education-6--degree")
    if degree_btn.count() and "select one" in degree_btn.inner_text().lower():
        degree_btn.click(force=True)
        page.wait_for_timeout(700)
        for opt in ("Bachelor's", "Bachelors", "Bachelor of Science", "BS"):
            choice = page.get_by_role("option", name=re.compile(opt, re.I))
            if choice.count():
                choice.first.click(force=True)
                break
        page.wait_for_timeout(400)


def fill_experience(page: Page) -> None:
    upload_files(page)
    ensure_work_entries(page)
    fill_education(page)
    linkedin = page.locator("[data-automation-id='formField-linkedInAccount'] input")
    if linkedin.count() and not linkedin.first.input_value().strip():
        linkedin.first.fill(LINKEDIN)


def fill_question_fields(page: Page) -> None:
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
                elif "previously employed" in ll or "former" in ll or "worked for" in ll or "ascensus" in ll or "bisys" in ll:
                    pick_dropdown(page, aid, "No")
                elif "non-compete" in ll or "noncompete" in ll:
                    pick_dropdown(page, aid, "No")
                elif "related to" in ll and "employee" in ll:
                    pick_dropdown(page, aid, "No")
                elif "referred" in ll:
                    pick_dropdown(page, aid, "No")
                elif "government" in ll or "military" in ll:
                    pick_dropdown(page, aid, "No")
                elif "level" in ll or "seniority" in ll or "experience level" in ll:
                    for opt in ("Senior", "Experienced", "Mid-Senior", "10+ years"):
                        try:
                            pick_dropdown(page, aid, opt)
                            break
                        except Exception:
                            continue
                elif "salary" in ll and "range" in ll:
                    for opt in (
                        "$140,000 - $150,000",
                        "$125,000 - $150,000",
                        "$130,000 - $140,000",
                    ):
                        try:
                            pick_dropdown(page, aid, opt)
                            break
                        except Exception:
                            continue
                elif "hear" in ll:
                    pick_button_dropdown(page, aid, "LinkedIn")
                else:
                    print(f"  dropdown unresolved: {label[:80]} ({aid})")

        for inp in field.locator("input[type='text'], textarea").all():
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

        for cb in field.locator("input[type='checkbox']").all():
            if not cb.is_checked() and any(k in ll for k in ("agree", "certify", "terms", "acknowledge")):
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
    n, total, title = current_step(page)
    print(f"Handling {step_label(page)}")

    if title == "My Experience" or n == 2:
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
        print("Final step:", step_label(page))
        browser.close()


if __name__ == "__main__":
    main()
