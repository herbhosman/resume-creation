#!/usr/bin/env python3
"""
LinkedIn Easy Apply helper — job-specific resume upload.

Examples:
  ./teal-export.sh tebra-staff-software-engineer-front-end
  python linkedin_easy_apply.py apply \\
      --job-id 4405249938 \\
      --job-slug tebra-staff-software-engineer-front-end \\
      --title "Staff Software Engineer, Front End" \\
      --company Tebra \\
      --pause-at-resume
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright

from lib.config import (
    APPLICANT_EMAIL,
    APPLICANT_LAST_NAME,
    APPLICANT_PREFERRED_NAME,
    APPLICANT_PHONE_DIGITS,
    linkedin_location_label,
)
from lib.paths import resolve_exports_dir

SCRIPT_DIR = ROOT
DEFAULT_CDP = "http://127.0.0.1:9222"


def job_dir(slug: str) -> Path:
    return resolve_exports_dir() / slug


def resume_pdf(slug: str) -> Path:
    p = job_dir(slug) / "Resume.pdf"
    if not p.is_file():
        raise SystemExit(f"Missing {p}. Run: ./teal-export.sh {slug}")
    return p


def export_pdfs(slug: str) -> None:
    script = SCRIPT_DIR / "teal-export.sh"
    subprocess.run(["bash", str(script), slug], cwd=str(SCRIPT_DIR), check=True)


def log_job(title: str, link: str, notes: str) -> None:
    tracker = SCRIPT_DIR / "job_tracker.py"
    venv_py = SCRIPT_DIR.parent / "rental_spreadsheet_email" / ".venv" / "bin" / "python"
    subprocess.run(
        [
            str(venv_py),
            str(tracker),
            "log",
            "--title",
            title,
            "--link",
            link,
            "--outcome",
            "Submitted",
            "--applied",
            "Yes",
            "--employment",
            "FT",
            "--remote",
            "Yes",
            "--date",
            date.today().isoformat(),
            "--notes",
            notes,
        ],
        cwd=str(SCRIPT_DIR),
        check=True,
    )


def fill_contact(dlg, page) -> None:
    for sel in dlg.locator("select").all():
        opts = sel.evaluate("el => Array.from(el.options).map(o => o.text)")
        if APPLICANT_EMAIL in opts:
            sel.select_option(value=APPLICANT_EMAIL)
        elif "United States (+1)" in opts:
            sel.select_option(value="United States (+1)")
    if dlg.get_by_text("Contact info").count():
        dlg.get_by_text("Contact info").first.click(force=True)
    page.wait_for_timeout(200)
    phone = dlg.locator('input[id*="phoneNumber-nationalNumber"]')
    if phone.count():
        phone.first.fill(APPLICANT_PHONE_DIGITS)
    loc = dlg.get_by_label(re.compile(r"Location \(city\)", re.I))
    if loc.count() and not loc.first.input_value().strip():
        loc.first.fill(linkedin_location_label())
        page.wait_for_timeout(1200)
        city_pat = re.compile(re.escape(linkedin_location_label().split(",")[0]), re.I)
        opt = dlg.locator('[role="option"]').filter(has_text=city_pat)
        if opt.count():
            opt.first.click(force=True)
        else:
            loc.first.press("ArrowDown")
            loc.first.press("Enter")
        page.wait_for_timeout(400)


def upload_job_resume(dlg, page, pdf: Path) -> bool:
    """Always upload job-specific PDF — never select LinkedIn stored resume radio."""
    # Prefer explicit Upload resume control (never pick saved-resume radio).
    upload_btn = dlg.get_by_role("button", name=re.compile(r"Upload resume", re.I))
    if not upload_btn.count():
        upload_btn = dlg.get_by_text(re.compile(r"Upload resume", re.I))
    if upload_btn.count():
        with page.expect_file_chooser(timeout=8000) as fc_info:
            upload_btn.first.click(force=True)
        fc_info.value.set_files(str(pdf))
        page.wait_for_timeout(3000)
        return True
    fi = dlg.locator('input[type="file"]')
    if fi.count():
        fi.first.set_input_files(str(pdf))
        page.wait_for_timeout(3000)
        return True
    return False


def upload_cover_letter(dlg, page, pdf: Path) -> bool:
    upload_btn = dlg.get_by_role("button", name=re.compile(r"Upload cover letter", re.I))
    if not upload_btn.count():
        upload_btn = dlg.get_by_text(re.compile(r"Upload cover letter", re.I))
    if upload_btn.count():
        with page.expect_file_chooser(timeout=8000) as fc_info:
            upload_btn.first.click(force=True)
        fc_info.value.set_files(str(pdf))
        page.wait_for_timeout(2500)
        return True
    return False


def on_resume_step(dlg) -> bool:
    t = dlg.inner_text().lower()
    if "upload resume" in t or "upload cover letter" in t:
        return True
    if "resume" in t and dlg.locator('input[type="file"]').count() > 0:
        return True
    # LinkedIn saved-resume picker (radio list) — still the resume step.
    if "resume" in t and dlg.locator('input[type="radio"]').count() > 0:
        return True
    return "updated resume" in t


def fill_questions(dlg, page) -> None:
    t = dlg.inner_text().lower()
    if "legal first name" in t:
        ins = dlg.locator('input[type="text"]').all()
        vals = [APPLICANT_PREFERRED_NAME, "", APPLICANT_LAST_NAME]
        for i, inp in enumerate(ins[:3]):
            if not inp.input_value().strip():
                inp.fill(vals[i] if i < len(vals) else "N/A")
    for sel in dlg.locator("select").all():
        if sel.input_value() in ("", "Select an option"):
            opts = sel.evaluate("el => Array.from(el.options).map(o => o.text)")
            if "United States" in opts:
                try:
                    sel.select_option(label="United States")
                    continue
                except Exception:
                    pass
            try:
                sel.select_option(label="Yes")
            except Exception:
                try:
                    sel.select_option(index=1)
                except Exception:
                    pass
    for inp in dlg.locator('input[type="text"], input[type="number"]').all():
        if not inp.is_visible():
            continue
        iid = (inp.get_attribute("id") or "").lower()
        if any(x in iid for x in ["phone", "location", "firstname", "lastname"]):
            continue
        if inp.input_value().strip():
            continue
        lbl = inp.evaluate(
            "el => String(el.labels?.[0]?.innerText || el.getAttribute('aria-label') || '')"
        ).lower()
        if re.search(r"year|experience|how many|decimal", lbl):
            inp.fill("15" if "engineer" in lbl or "software" in lbl else "8")
    for fs in dlg.locator("fieldset").all():
        if fs.locator('input[type="radio"]:checked').count():
            continue
        r = fs.locator('input[type="radio"]').first
        if r.count():
            try:
                r.check(force=True)
            except Exception:
                pass


def click_footer(dlg, page, label: str) -> bool:
    btn = dlg.locator("footer").locator("button").filter(
        has_text=re.compile(f"^{re.escape(label)}$", re.I)
    )
    if not btn.count():
        btn = dlg.locator("footer").locator("button").filter(has_text=re.compile(label, re.I))
    if btn.count():
        btn.first.click(force=True)
        page.wait_for_timeout(9000 if "Submit" in label else 2500)
        return True
    return False


def apply(
    *,
    cdp: str,
    job_id: str,
    job_slug: str,
    title: str,
    company: str,
    pause_at_resume: bool,
    do_export: bool,
) -> str:
    if do_export:
        export_pdfs(job_slug)
    pdf = resume_pdf(job_slug)
    cover = job_dir(job_slug) / "Cover Letter.pdf"

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp)
        page = browser.contexts[0].pages[0]
        page.goto(f"https://www.linkedin.com/jobs/view/{job_id}/", wait_until="domcontentloaded")
        page.wait_for_timeout(3500)

        if "application submitted" in page.locator("body").inner_text().lower():
            browser.close()
            return "already"

        ea = page.locator('[aria-label="Easy Apply to this job"]')
        if not ea.count():
            browser.close()
            return "no_ea"
        ea.first.click(force=True)
        page.wait_for_timeout(3500)

        resume_uploaded = False
        paused = False
        for _step in range(25):
            dlg = page.locator('[role="dialog"]')
            if not dlg.count():
                break
            dlg = dlg.first

            if on_resume_step(dlg) and not resume_uploaded:
                uploaded = upload_job_resume(dlg, page, pdf)
                if cover.is_file() and "cover letter" in dlg.inner_text().lower():
                    upload_cover_letter(dlg, page, cover)
                page.screenshot(path=f"/tmp/ea-resume-pause-{job_slug}.png", full_page=True)
                dlg.screenshot(path=f"/tmp/ea-resume-pause-{job_slug}-dlg.png")
                if pause_at_resume:
                    print(f"PAUSED at resume step for {company}")
                    print(f"  Upload resume clicked: {uploaded}")
                    print(f"  Uploaded: {pdf}")
                    print(f"  Screenshot: /tmp/ea-resume-pause-{job_slug}-dlg.png")
                    paused = True
                    break
                if not uploaded:
                    print(f"WARNING: Upload resume failed for {company}")
                    paused = True
                    break
                resume_uploaded = True
                for action in ["Review", "Next"]:
                    if click_footer(dlg, page, action):
                        break
                continue

            txt = dlg.inner_text().lower()
            if "phone country code" in txt or txt.startswith("dialog") and "0%" in dlg.inner_text():
                fill_contact(dlg, page)
            else:
                fill_questions(dlg, page)

            if paused:
                break

            for action in ["Submit application", "Review", "Next"]:
                if click_footer(dlg, page, action):
                    break
            else:
                break

        if paused:
            # Leave browser open for user review
            return "paused_at_resume"

        ok = "application submitted" in page.locator("body").inner_text().lower()
        browser.close()
        if ok:
            log_job(
                f"{title} | {company}",
                f"https://www.linkedin.com/jobs/view/{job_id}",
                f"LinkedIn Easy Apply; job {job_id}; resume from {job_slug}; submitted {date.today().isoformat()}",
            )
            return "submitted"
        return "failed"


def main() -> None:
    parser = argparse.ArgumentParser(description="LinkedIn Easy Apply with job-specific resume")
    parser.add_argument("--cdp", default=DEFAULT_CDP)
    sub = parser.add_subparsers(dest="command", required=True)

    apply_p = sub.add_parser("apply", help="Run Easy Apply for one job")
    apply_p.add_argument("--job-id", required=True)
    apply_p.add_argument("--job-slug", required=True)
    apply_p.add_argument("--title", required=True)
    apply_p.add_argument("--company", required=True)
    apply_p.add_argument("--pause-at-resume", action="store_true")
    apply_p.add_argument("--export", action="store_true")

    args = parser.parse_args()
    if args.command == "apply":
        status = apply(
            cdp=args.cdp,
            job_id=args.job_id,
            job_slug=args.job_slug,
            title=args.title,
            company=args.company,
            pause_at_resume=args.pause_at_resume,
            do_export=args.export,
        )
        print(status)
        sys.exit(0 if status in ("submitted", "already", "paused_at_resume") else 1)


if __name__ == "__main__":
    main()
