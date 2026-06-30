#!/usr/bin/env python3
"""Fill company-site job applications (Workday, Infor, generic ATS)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from playwright.sync_api import Page

from lib.config import (
    APPLICANT_EMAIL,
    APPLICANT_FIRST_NAME,
    APPLICANT_LAST_NAME,
    APPLICANT_LINKEDIN,
    APPLICANT_PHONE_DIGITS,
    APPLICANT_PREFERRED_NAME,
    SALARY_EXPECTATION,
    START_DATE,
    WORKDAY_PASSWORD,
    addr,
)
from lib.paths import resolve_applicant_profile

SCRIPT_DIR = ROOT
PROFILE = json.loads(resolve_applicant_profile().read_text(encoding="utf-8"))

EMAIL = APPLICANT_EMAIL
PHONE = APPLICANT_PHONE_DIGITS
LINKEDIN = APPLICANT_LINKEDIN
SALARY = SALARY_EXPECTATION


def _addr(key: str) -> str:
    return addr(key) or PROFILE.get("address", {}).get(key, "")


def detect_ats(url: str) -> str:
    u = url.lower()
    if "myworkdayjobs.com" in u or ".wd1." in u or ".wd5." in u or ".wd108." in u:
        return "workday"
    if "careers.infor.com" in u or "infor.com/postings" in u:
        return "infor"
    if "greenhouse.io" in u or "boards.greenhouse" in u:
        return "greenhouse"
    if "jobs.lever.co" in u:
        return "lever"
    return "generic"


def pick_radio_by_question(page: Page, question: str, answer: str) -> bool:
    return page.evaluate(
        """([question, answer]) => {
        const want = answer.trim().toLowerCase();
        const q = question.toLowerCase();
        for (const block of document.querySelectorAll('fieldset, section, div, li')) {
            const text = (block.innerText || '').toLowerCase();
            if (!text.includes(q) || text.length > 600) continue;
            for (const r of block.querySelectorAll('input[type="radio"]')) {
                const lbl = (r.labels?.[0]?.innerText || r.parentElement?.innerText || '').trim().toLowerCase();
                if (lbl === want || lbl.startsWith(want + '\\n')) {
                    r.click();
                    return true;
                }
            }
        }
        return false;
    }""",
        [question, answer],
    )


def click_combobox_option(page: Page, field_label: str, option: str) -> bool:
    try:
        wrap = page.locator("label, div, span").filter(has_text=re.compile(re.escape(field_label[:40]), re.I))
        if not wrap.count():
            return False
        wrap.first.click(force=True)
        page.wait_for_timeout(400)
        opt = page.get_by_role("option", name=re.compile(re.escape(option[:30]), re.I))
        if opt.count():
            opt.first.click(force=True)
            page.wait_for_timeout(400)
            return True
        page.keyboard.type(option[:20], delay=30)
        page.wait_for_timeout(500)
        page.get_by_role("option", name=re.compile(option[:20], re.I)).first.click(force=True)
        return True
    except Exception:
        return False


def fill_empty_inputs(page: Page) -> None:
    """Best-effort fill on unknown ATS pages."""
    mapping = [
        (r"first.?name|fname", APPLICANT_FIRST_NAME),
        (r"last.?name|lname|surname", APPLICANT_LAST_NAME),
        (r"preferred.?name", APPLICANT_PREFERRED_NAME),
        (r"email", EMAIL),
        (r"phone|mobile|tel", PHONE),
        (r"linkedin", LINKEDIN),
        (r"address.?1|street|addressline1", _addr("line1")),
        (r"city|town", _addr("city")),
        (r"zip|postal", _addr("zip")),
        (r"state|region", _addr("state")),
        (r"country", _addr("country")),
        (r"salary|compensation", SALARY),
        (r"start.?date|available", PROFILE.get("start_date", "2026-07-01")),
    ]
    for inp in page.locator("input[type='text'], input[type='email'], input[type='tel'], textarea").all():
        try:
            if not inp.is_visible() or inp.input_value().strip():
                continue
            blob = " ".join(
                filter(
                    None,
                    [
                        inp.get_attribute("name") or "",
                        inp.get_attribute("id") or "",
                        inp.get_attribute("placeholder") or "",
                        inp.get_attribute("aria-label") or "",
                    ],
                )
            ).lower()
            for pat, val in mapping:
                if re.search(pat, blob):
                    inp.fill(val)
                    break
        except Exception:
            continue


def click_progress(page: Page) -> bool:
    for pattern in (
        r"^Submit( Application)?$",
        r"^Continue$",
        r"^Next$",
        r"^Save and Continue$",
        r"^Review$",
        r"^Apply$",
    ):
        btn = page.get_by_role("button", name=re.compile(pattern, re.I))
        if btn.count() and btn.first.is_visible():
            btn.first.click(force=True)
            page.wait_for_timeout(2500)
            return True
    nxt = page.locator("[data-automation-id='pageFooterNextButton']")
    if nxt.count() and nxt.first.is_visible():
        nxt.first.click(force=True)
        page.wait_for_timeout(2500)
        return True
    return False


def is_submitted(page: Page) -> bool:
    url = page.url.lower()
    body = page.locator("body").inner_text().lower()
    if "jobtasks/completed/application" in url or "thank you" in body[:800]:
        return True
    if "application submitted" in body or "application received" in body:
        return True
    if "thanks for applying" in body or "thank you for applying" in body:
        return True
    if "careers.infor.com" in url and ("/thanks" in url or ("/applications/new" not in url and "/applications" in url)):
        return True
    return False


def infor_react_select(page: Page, container_id: str, option: str) -> bool:
    """Click a react-select dropdown by container id and pick an option."""
    cont = page.locator(f'[id="{container_id}"]')
    if not cont.count():
        return False
    cont.first.click(force=True)
    page.wait_for_timeout(400)
    inp = cont.locator("input")
    if inp.count():
        inp.first.fill(option[:30])
        page.wait_for_timeout(500)
    opt = page.get_by_role("option", name=re.compile(re.escape(option[:25]), re.I))
    if opt.count():
        opt.first.click(force=True)
        page.wait_for_timeout(300)
        return True
    return infor_select(page, f'select[id="{container_id}"]', option)


def infor_select(page: Page, select_css: str, label: str) -> bool:
    return page.evaluate(
        """([sel, label]) => {
        const el = document.querySelector(sel);
        if (!el || el.tagName !== 'SELECT') return false;
        for (const o of el.options) {
            if (o.text.trim() === label) {
                el.value = o.value;
                el.dispatchEvent(new Event('change', { bubbles: true }));
                el.dispatchEvent(new Event('input', { bubbles: true }));
                return true;
            }
        }
        return false;
    }""",
        [select_css, label],
    )


def infor_radio(page: Page, idx: int, yes: bool) -> bool:
    suffix = "true" if yes else "false"
    rid = f"application_form_application_answers_attributes_{idx}_boolean_answer_{suffix}"
    loc = page.locator(f"#{rid}")
    if not loc.count():
        return False
    loc.check(force=True)
    page.wait_for_timeout(200)
    return loc.is_checked()


def infor_acknowledgement(page: Page) -> bool:
    if infor_select(page, "select#application_form_application_answers_attributes_2_mobile_select", "I confirm"):
        page.wait_for_timeout(300)
    wrap = page.locator("fieldset#application-fieldset-questions").filter(has_text="Your Acknowledgement")
    ctrl = wrap.locator(".react-select__control, .react-select__value-container").first
    if ctrl.count():
        ctrl.click(force=True)
        page.wait_for_timeout(400)
        opt = page.get_by_role("option", name=re.compile(r"^I confirm$", re.I))
        if opt.count():
            opt.first.click(force=True)
            page.wait_for_timeout(300)
            return True
    return click_combobox_option(page, "Your Acknowledgement", "I confirm")


def fill_infor(page: Page, pdf: Path) -> str:
    page.wait_for_timeout(2000)
    by_ph = {
        "First name": APPLICANT_FIRST_NAME,
        "Preferred Name": APPLICANT_PREFERRED_NAME,
        "Last name": APPLICANT_LAST_NAME,
        "email@address.com": EMAIL,
        "Phone": PHONE,
        "https://www.linkedin.com/in/joebloggs": LINKEDIN,
        "Street Address": _addr("line1"),
        "City": _addr("city"),
        "Zipcode": _addr("zip"),
    }
    for ph, val in by_ph.items():
        loc = page.get_by_placeholder(ph)
        if loc.count() and not loc.first.input_value().strip():
            loc.first.fill(val)

    infor_react_select(page, "application_form[application][country]", "United States")
    infor_react_select(page, "application_form[application][town]", "California")

    cv = page.locator("input[type='file'][name*='cv'], input[type='file'][id*='cv']")
    if cv.count():
        cv.first.set_input_files(str(pdf))
        page.wait_for_timeout(2000)

    radios = [
        (0, True),   # 18+
        (1, True),   # authorized to work
        (3, False),  # relatives at Infor/Koch
        (4, False),  # non-compete
        (5, False),  # prior Infor employment
        (6, False),  # visa sponsorship
        (7, False),  # government entity
    ]
    for idx, yes in radios:
        infor_radio(page, idx, yes)

    infor_acknowledgement(page)

    infor_react_select(page, "application_form_equality_monitoring_Gender", "Prefer Not To Say")
    infor_react_select(page, "application_form_equality_monitoring_Ethnicity", "I do not want to answer")
    infor_react_select(page, "application_form_equality_monitoring_Disability", "I do not want to answer")
    infor_react_select(page, "application_form_equality_monitoring_Veteran Status", "I do not wish to answer")

    privacy = page.locator("#application_process_information")
    if privacy.count() and not privacy.is_checked():
        privacy.check(force=True)

    submit = page.get_by_role("button", name=re.compile(r"Submit Application", re.I))
    if submit.count() and submit.first.is_visible():
        submit.first.click(force=True)
        page.wait_for_timeout(6000)
        if is_submitted(page):
            return "submitted"
        body = page.locator("body").inner_text().lower()
        if "thank" in body or "received" in body or "success" in body:
            return "submitted"
        return "filled"
    return "filled"


def fill_workday(page: Page, pdf: Path) -> str:
    page.wait_for_timeout(2000)
    for label in ("Autofill with Resume", "Apply with Resume", "Apply Manually"):
        btn = page.get_by_role("button", name=re.compile(label, re.I))
        if btn.count():
            btn.first.click(force=True)
            page.wait_for_timeout(1500)
            break

    for _ in range(14):
        if is_submitted(page):
            return "submitted"

        body = page.locator("body").inner_text()
        if "Sign In" in body and page.locator("[data-automation-id='email']").count():
            page.locator("[data-automation-id='email']").fill(EMAIL)
            if WORKDAY_PASSWORD:
                page.locator("[data-automation-id='password']").fill(WORKDAY_PASSWORD)
            page.locator("[data-automation-id='signInSubmitButton']").click(force=True)
            page.wait_for_timeout(3000)
            continue

        fi = page.locator("input[type='file']")
        if fi.count():
            try:
                fi.first.set_input_files(str(pdf))
                page.wait_for_timeout(2000)
            except Exception:
                pass

        fill_empty_inputs(page)

        for q, ans in (
            ("authorized", "Yes"),
            ("sponsor", "No"),
            ("18", "Yes"),
            ("relocate", "No"),
            ("non-compete", "No"),
            ("previously employed", "No"),
        ):
            pick_radio_by_question(page, q, ans)

        if re.search(r"\bReview\b", body) and page.locator("[data-automation-id='pageFooterNextButton']").count():
            btn = page.locator("[data-automation-id='pageFooterNextButton']")
            if re.search(r"submit", btn.inner_text(), re.I):
                btn.click(force=True)
                page.wait_for_timeout(5000)
                return "submitted" if is_submitted(page) else "filled"
            break

        if not click_progress(page):
            break

    return "submitted" if is_submitted(page) else "filled"


def fill_generic(page: Page, pdf: Path) -> str:
    page.wait_for_timeout(2000)
    for step in range(12):
        if is_submitted(page):
            return "submitted"
        fi = page.locator("input[type='file']")
        if fi.count():
            try:
                fi.first.set_input_files(str(pdf))
                page.wait_for_timeout(1500)
            except Exception:
                pass
        fill_empty_inputs(page)
        for q, ans in (
            ("authorized", "Yes"),
            ("sponsor", "No"),
            ("18", "Yes"),
            ("visa", "No"),
        ):
            pick_radio_by_question(page, q, ans)
        if re.search(r"submit application|submit$", page.locator("body").inner_text(), re.I):
            btn = page.get_by_role("button", name=re.compile(r"Submit", re.I))
            if btn.count():
                btn.first.click(force=True)
                page.wait_for_timeout(4000)
                if is_submitted(page):
                    return "submitted"
        if not click_progress(page):
            break
    return "submitted" if is_submitted(page) else "filled"


def complete_external_application(page: Page, pdf: Path, cover: Path | None = None) -> str:
    """Fill external ATS form as far as possible; submit when detected."""
    url = page.url
    kind = detect_ats(url)
    print(f"  ATS: {kind} — filling application...", flush=True)
    if kind == "infor":
        return fill_infor(page, pdf)
    if kind == "workday":
        return fill_workday(page, pdf)
    if kind == "greenhouse" or kind == "lever":
        return fill_generic(page, pdf)
    return fill_generic(page, pdf)
