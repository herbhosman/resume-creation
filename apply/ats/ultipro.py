"""
UKG UltiPro / recruiting.ultipro.com automation helpers (Playwright over CDP).

Learned from OneStream application flow. See ULTIPRO_PLAYBOOK.md for details.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

from playwright.sync_api import Page

# Question group ids used on most UltiPro apply forms
MC_QUESTIONS = {
    "over_18": 0,
    "non_compete": 1,
    "authorized_to_work": 3,
    "requires_sponsorship": 4,
    "government_or_military": 5,
    "previously_employed": 6,
    "certify_agree": 8,
}


def is_submitted(page: Page) -> bool:
    if "ApplicationSubmitted" in page.url:
        return True
    body = page.inner_text("body").lower()
    return any(
        phrase in body
        for phrase in (
            "thank you! your application was submitted",
            "application was submitted",
            "application has been submitted",
            "received your application",
        )
    )


def on_questions_step(page: Page) -> bool:
    return "over the age of 18" in page.inner_text("body").lower()


def visible_locator(page: Page, selector: str):
    """UltiPro duplicates many controls (mobile + desktop). Always prefer visible."""
    loc = page.locator(selector)
    for i in range(loc.count()):
        if loc.nth(i).is_visible():
            return loc.nth(i)
    return loc.first


def select_native(page: Page, selector: str, label: str) -> None:
    select = visible_locator(page, selector)
    if select.count() == 0:
        return
    try:
        chosen = select.locator("option:checked").first.inner_text().strip()
        if chosen and chosen.lower() not in ("", "choose..."):
            return
    except Exception:
        pass
    try:
        select.select_option(label=label)
        page.wait_for_timeout(300)
        return
    except Exception:
        pass
    ok = select.evaluate(
        """(el, wanted) => {
            for (const opt of el.options) {
                if (opt.text.trim().toLowerCase() === wanted.toLowerCase()) {
                    el.value = opt.value;
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    return true;
                }
            }
            return false;
        }""",
        label,
    )
    if not ok:
        raise RuntimeError(f"Could not select {label!r} for {selector}")


def click_mc_answer(page: Page, question_num: int, answer: str) -> None:
    group = page.locator(f"[aria-labelledby='MultipleChoiceQuestion{question_num}']").first
    if group.count() == 0:
        return
    idx_map = {"yes": 0, "no": 1, "i agree": 0, "i disagree": 1}
    idx = idx_map.get(answer.lower())
    if idx is not None:
        group.locator("input[type='radio']").nth(idx).evaluate(
            """(el) => {
                el.checked = true;
                el.dispatchEvent(new Event('change', { bubbles: true }));
            }"""
        )
        page.wait_for_timeout(150)


def dismiss_document_save_modal(page: Page, save: bool = True) -> bool:
    """
    After uploading documents UltiPro often shows:
    "You've made changes to your documents. Would you like to save these changes to your presence?"
    Click Yes before Submit or the form will not advance.
    """
    if page.get_by_text("Would you like to save these changes to your presence", exact=False).count() == 0:
        return False
    label = "Yes" if save else "No"
    btn = page.locator("ukg-button").filter(has_text=re.compile(f"^{label}$", re.I))
    if btn.count():
        btn.first.click(force=True)
    else:
        page.get_by_role("button", name=re.compile(f"^{label}$", re.I)).first.click(force=True)
    page.wait_for_timeout(3000)
    return True


def click_save_and_continue(page: Page) -> bool:
    btn = page.get_by_role("button", name=re.compile(r"save and continue", re.I))
    if btn.count():
        btn.last.click(force=True)
        page.wait_for_load_state("domcontentloaded")
        page.wait_for_timeout(2500)
        return True
    return False


def click_submit(page: Page) -> bool:
    """Submit is usually a ukg-button, not a native button role."""
    dismiss_document_save_modal(page)
    for selector in ("[data-automation*='submit']", "ukg-button"):
        loc = page.locator(selector).filter(has_text=re.compile(r"^Submit$", re.I))
        if loc.count():
            loc.last.scroll_into_view_if_needed()
            loc.last.click(force=True)
            page.wait_for_timeout(5000)
            return True
    return False


def upload_file_input(page: Page, index: int, file_path: Path) -> None:
    inputs = page.locator("input[type='file']")
    if inputs.count() <= index:
        raise RuntimeError(f"Need file input index {index}, found {inputs.count()}")
    inputs.nth(index).set_input_files(str(file_path))
    page.wait_for_timeout(2000)
    dismiss_document_save_modal(page)


def fill_contact(page: Page, profile: dict) -> None:
    addr = profile["address"]
    page.locator("h2", has_text="Contact Information").first.scroll_into_view_if_needed()
    page.wait_for_timeout(300)

    select_native(page, "#ApplyContactSection select#Country", addr["country"])
    page.wait_for_timeout(800)
    state = addr["state"]
    if len(state) == 2:
        state = {"CA": "California", "NY": "New York", "UT": "Utah"}.get(state.upper(), state)
    select_native(page, "#ApplyContactSection select#State", state)

    for automation, value in (
        ("address-line1-textbox", addr["line1"]),
        ("city-textbox", addr["city"]),
        ("postal-code-textbox", addr["zip"]),
    ):
        if not value:
            continue
        field = visible_locator(page, f"[data-automation='{automation}']")
        if field.count() and not field.input_value().strip():
            field.fill(value)

    if addr.get("line2"):
        line2 = visible_locator(page, "[data-automation='address-line2-textbox']")
        if line2.count() and not line2.input_value().strip():
            line2.fill(addr["line2"])

    title = profile.get("title") or "Mr."
    select_native(page, "select#Prefix", title)


def fill_document_types(page: Page) -> None:
    """Mark uploaded files as Resume / Cover Letter when type dropdowns are present."""
    doc = page.locator("select").filter(has=page.locator("option", has_text="Cover Letter"))
    visible = [doc.nth(i) for i in range(doc.count()) if doc.nth(i).is_visible()]
    types = ["Resume", "Cover Letter"]
    for i, typ in enumerate(types):
        if i < len(visible):
            try:
                visible[i].select_option(label=typ)
            except Exception:
                pass


def fill_screening(page: Page, profile: dict) -> None:
    s = profile["screening"]
    hear = page.locator("select").filter(has=page.locator("option", has_text="LinkedIn")).first
    if hear.count():
        hear.select_option(label=profile["how_did_you_hear"])

    ref = page.get_by_text("Were you referred", exact=False).locator(
        "xpath=ancestor::div[contains(@class,'form-group')][1]"
    )
    if ref.count():
        ans = 0 if s["referred_by_employee"].lower() == "yes" else 1
        ref.locator("input[type=radio]").nth(ans).evaluate(
            "(el)=>{el.checked=true;el.dispatchEvent(new Event('change',{bubbles:true}))}"
        )

    related = page.get_by_label(re.compile("related to anyone currently employed", re.I)).first
    if related.count() and not related.input_value().strip():
        related.fill(s["related_to_employee"])

    salary = page.get_by_label(re.compile("yearly salary", re.I)).first
    if salary.count() and not salary.input_value().strip():
        salary.fill(str(profile["salary_expectation"]))

    for key, qnum in MC_QUESTIONS.items():
        if key in s:
            click_mc_answer(page, qnum, s[key])


def fill_eeo(page: Page, profile: dict) -> None:
    eeo = profile.get("eeo", {})
    if eeo.get("decline_all"):
        for fragment in (
            "I decline to say\nRace",
            "I decline to say\nGender",
            "I decline to say\nEthnic Origin",
            "I decline to say\nAre you a protected veteran?",
        ):
            box = page.locator("label").filter(has_text=fragment.replace("\n", " "))
            if box.count():
                cb = box.first.locator("input[type=checkbox]")
                if cb.count() and not cb.first.is_checked():
                    cb.first.click(force=True)
    else:
        if eeo.get("gender"):
            select_native(page, "select#Gender", eeo["gender"])
        if eeo.get("hispanic_origin"):
            select_native(page, "select#HispanicOrigin", eeo["hispanic_origin"])
        if eeo.get("race"):
            select_native(page, "select#EthnicOrigin", eeo["race"])
        if eeo.get("veteran"):
            select_native(page, "select#USFederalContractor", eeo["veteran"])

    page.get_by_label("Your Name", exact=False).first.fill(profile.get("basics", {}).get("name", ""))
    dis = eeo.get("disability", "I do not want to answer")
    radio = page.get_by_role("radio", name=dis)
    if radio.count():
        radio.first.evaluate("(el)=>{el.checked=true;el.dispatchEvent(new Event('change',{bubbles:true}))}")

    for label, option in (
        ("What is your work style", eeo.get("work_style", "Team Player")),
        ("What gets you out of bed", eeo.get("motivation", "Growth Opportunities")),
    ):
        sel = page.get_by_label(label, exact=False).first
        if sel.count():
            try:
                sel.select_option(label=option)
            except Exception:
                sel.select_option(index=1)


def apply_on_current_page(
    page: Page,
    profile: dict,
    *,
    resume_pdf: Path | None = None,
    cover_pdf: Path | None = None,
    submit: bool = True,
) -> bool:
    """Fill whatever sections are visible on the current UltiPro apply tab."""
    if is_submitted(page):
        return True

    if not on_questions_step(page):
        fill_contact(page, profile)
        if resume_pdf and resume_pdf.is_file():
            upload_file_input(page, 0, resume_pdf)
        if cover_pdf and cover_pdf.is_file():
            upload_file_input(page, 1, cover_pdf)
            fill_document_types(page)
        if click_save_and_continue(page):
            page.wait_for_timeout(2000)

    fill_screening(page, profile)
    fill_eeo(page, profile)
    dismiss_document_save_modal(page)

    if submit:
        click_submit(page)
        time.sleep(2)
    return is_submitted(page)
