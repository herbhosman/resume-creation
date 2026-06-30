#!/usr/bin/env python3
"""Autonomous LinkedIn Easy Apply — tailored resume upload every time."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright

from lib.config import (
    APPLICANT_ADDRESS_LINE1,
    APPLICANT_CITY,
    APPLICANT_EMAIL,
    APPLICANT_LINKEDIN,
    APPLICANT_NAME,
    APPLICANT_PHONE_DIGITS,
    APPLICANT_STATE,
    APPLICANT_ZIP,
    CDP_URL,
    JOBS_SPREADSHEET_ID,
    SKIP_COMPANIES as SKIP_COMPANIES_LIST,
    cover_letter_header,
)
from lib.paths import resolve_exports_dir

SCRIPT_DIR = ROOT
DEFAULT_CDP = CDP_URL
TEMPLATE = resolve_exports_dir() / "fieldguide-software-engineer"
EXPORTS = resolve_exports_dir()
SEARCH_URL = (
    "https://www.linkedin.com/jobs/search-results/"
    "?keywords=Software%20Engineer%20remote&f_WT=2&f_AL=true"
)

SKIP_COMPANIES = set(SKIP_COMPANIES_LIST)


def load_applied_ids() -> set[str]:
    ids: set[str] = set()
    if not JOBS_SPREADSHEET_ID:
        return ids
    try:
        from lib.sheets import sheets_service

        svc = sheets_service()
        res = svc.spreadsheets().values().get(
            spreadsheetId=JOBS_SPREADSHEET_ID,
            range="'Jobs'!D2:D500",
        ).execute()
        for row in res.get("values", []):
            if row and "jobs/view/" in row[0]:
                ids.add(row[0].split("jobs/view/")[-1].split("/")[0].split("?")[0])
    except Exception as exc:
        print(f"Warning: could not load spreadsheet IDs: {exc}")
    return ids


def slugify(company: str, title: str) -> str:
    raw = f"{company}-{title}".lower()
    return re.sub(r"[^a-z0-9]+", "-", raw).strip("-")[:80].strip("-")


def label_for_title(title: str) -> str:
    t = title.lower()
    if "staff" in t:
        return "Staff Software Engineer | Backend, AI Agents, and Integrations"
    if "senior" in t and "front" in t:
        return "Senior Software Engineer | React, TypeScript, and API Integrations"
    if "senior" in t or "sr." in t or "snr" in t:
        return "Senior Software Engineer | Backend, AI Workflow Automation, and Integrations"
    if "backend" in t:
        return "Backend Engineer | Python, APIs, and AI Workflow Automation"
    if "front" in t or "full stack" in t or "fullstack" in t:
        return "Software Engineer | React, TypeScript, Python, and Integrations"
    if "product" in t:
        return "Product Engineer | TypeScript, Python, and AI-Assisted Delivery"
    return "Software Engineer | TypeScript, Python, AI Agents, and Integrations"


def log_job(title: str, link: str, notes: str) -> None:
    venv_py = SCRIPT_DIR / ".venv" / "bin" / "python"
    tracker = SCRIPT_DIR / "apply" / "tracking" / "job_tracker.py"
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


def ensure_export(slug: str, company: str, title: str) -> Path:
    d = EXPORTS / slug
    d.mkdir(parents=True, exist_ok=True)
    resume_json = d / "resume.json"
    cover_md = d / "cover-letter.md"

    if not resume_json.is_file():
        shutil.copy2(TEMPLATE / "resume.json", resume_json)
        data = json.loads(resume_json.read_text(encoding="utf-8"))
        data["basics"]["label"] = label_for_title(title)
        data["basics"]["summary"] = (
            "Hands-on software engineer with enterprise web and API integration experience at "
            "Adobe, Pluralsight, Hoodoo, and Caesars. Recent freelance work centers on scoped AI "
            "agents, workflow automation, Python services, and REST integrations—with "
            "human-in-the-loop guardrails and log-driven debugging. Comfortable shipping "
            "reliable features, owning defined scopes end-to-end, and partnering with product "
            "and external teams in fully remote environments."
        )
        for job in data.get("work", []):
            if job.get("company") == "Self-employed":
                job["summary"] = "AI agents, workflow automation, and integration delivery for contract clients."
                job["highlights"] = [
                    "Built scoped AI agents and workflow automation with human-in-the-loop guardrails; traced failures across prompts, tool calls, and backend integrations.",
                    "Shipped Python services with REST APIs, webhook-style integrations, and operational alerts; reproduced production issues from logs and user reports.",
                    "Used Cursor and Claude Code daily to accelerate debugging, analysis, and implementation while keeping human review on correctness.",
                ]
        resume_json.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    if not cover_md.is_file():
        cover_md.write_text(
            f"""{cover_letter_header()}

Dear {company} hiring team,

I am applying for the {title} role. [Tailor this paragraph to the job posting.]

Thank you for reviewing my application.

Sincerely,
{APPLICANT_NAME}
""",
            encoding="utf-8",
        )

    subprocess.run(["bash", str(SCRIPT_DIR / "scripts" / "teal-export.sh"), slug], cwd=str(SCRIPT_DIR), check=True)
    return d / "Resume.pdf"


def upload_job_resume(dlg, page, pdf: Path) -> bool:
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


def on_resume_step(dlg) -> bool:
    t = dlg.inner_text().lower()
    if "upload resume" in t or "upload cover letter" in t:
        return True
    if "resume" in t and dlg.locator('input[type="radio"]').count() > 0:
        return True
    return "updated resume" in t or ("resume" in t and dlg.locator('input[type="file"]').count() > 0)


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
        loc.first.fill("Ventura, California, United States")
        page.wait_for_timeout(1200)
        opt = dlg.locator('[role="option"]').filter(has_text=re.compile("Ventura", re.I))
        if opt.count():
            opt.first.click(force=True)
        else:
            loc.first.press("ArrowDown")
            loc.first.press("Enter")


def fill_questions(dlg, page) -> None:
    t = dlg.inner_text().lower()
    if "legal first name" in t:
        for label, val in [
            (r"legal first name", "Herb"),
            (r"legal last name", "Hosman"),
            (r"Address Line 1", APPLICANT_ADDRESS_LINE1),
            (r"City", APPLICANT_CITY),
            (r"Postal Code", APPLICANT_ZIP),
            (r"LinkedIn Profile", APPLICANT_LINKEDIN),
            (r"Website", APPLICANT_LINKEDIN),
        ]:
            loc = dlg.get_by_label(re.compile(label, re.I))
            if loc.count() and not loc.first.input_value().strip():
                loc.first.fill(val)
    for sel in dlg.locator("select").all():
        lbl = sel.evaluate('el => el.labels?.[0]?.innerText || ""')
        if sel.input_value() not in ("", "Select an option"):
            continue
        if re.search(r"^State", lbl):
            try:
                sel.select_option(label="California")
            except Exception:
                pass
        elif re.search(r"authorized", lbl, re.I):
            try:
                sel.select_option(label="Yes")
            except Exception:
                pass
        elif re.search(r"sponsor|immigration", lbl, re.I):
            try:
                sel.select_option(label="No")
            except Exception:
                pass
        else:
            try:
                sel.select_option(label="Yes")
            except Exception:
                try:
                    sel.select_option(index=1)
                except Exception:
                    pass
    for inp in dlg.locator('input[type="text"], input[type="number"], input[type="url"]').all():
        if not inp.is_visible() or inp.input_value().strip():
            continue
        lbl = inp.evaluate(
            'el => String(el.labels?.[0]?.innerText || el.getAttribute("aria-label") || "")'
        ).lower()
        if any(x in lbl for x in ["phone", "location", "middle name", "address line 2"]):
            continue
        if re.search(r"year|experience|how many|decimal", lbl):
            inp.fill("15")
        elif "linkedin" in lbl:
            inp.fill(APPLICANT_LINKEDIN)
    dlg.evaluate(
        """(dlg) => {
      const dialog = dlg.closest('[role="dialog"]') || dlg;
      for (const fs of dialog.querySelectorAll('fieldset')) {
        const legend = (fs.querySelector('legend')?.innerText || fs.innerText || '').toLowerCase();
        const radios = [...fs.querySelectorAll('input[type="radio"]')];
        const checks = [...fs.querySelectorAll('input[type="checkbox"]')];
        if (checks.length && !checks.some(c => c.checked)) {
          for (const c of checks) {
            const lbl = (c.labels?.[0]?.innerText || c.value || '').trim();
            if (['1','2','3'].includes(lbl)) c.click();
          }
          if (!checks.some(c => c.checked) && checks[0]) checks[0].click();
        } else if (radios.length && !radios.some(r => r.checked)) {
          let pick = 'yes';
          if (legend.includes('sponsor') || legend.includes('visa') || legend.includes('relocation')) pick = 'no';
          const target = radios.find(r => (r.labels?.[0]?.innerText || '').trim().toLowerCase() === pick)
            || radios.find(r => (r.labels?.[0]?.innerText || '').trim().toLowerCase() === 'yes') || radios[0];
          target.click();
        }
      }
    }""",
        dlg.element_handle(),
    )


def click_footer(dlg, page, label: str) -> bool:
    btn = dlg.locator("footer").locator("button").filter(has_text=re.compile(label, re.I))
    if btn.count():
        btn.first.click(force=True)
        page.wait_for_timeout(9000 if "Submit" in label else 2500)
        return True
    return False


def apply_job(page, job_id: str, company: str, title: str, slug: str) -> str:
    pdf = ensure_export(slug, company, title)
    cover = pdf.parent / "Cover Letter.pdf"
    link = f"https://www.linkedin.com/jobs/view/{job_id}/"

    page.goto(link, wait_until="domcontentloaded")
    page.wait_for_timeout(3500)
    if "application submitted" in page.locator("body").inner_text().lower():
        return "already"
    if not page.locator('[aria-label="Easy Apply to this job"]').count():
        return "already" if page.locator("button").filter(has_text=re.compile("^Applied$", re.I)).count() else "no_ea"

    page.locator('[aria-label="Easy Apply to this job"]').first.click(force=True)
    page.wait_for_timeout(3000)

    resume_uploaded = False
    for _ in range(25):
        dlg = page.locator('[role="dialog"]')
        if not dlg.count():
            break
        dlg = dlg.first

        if on_resume_step(dlg) and not resume_uploaded:
            if not upload_job_resume(dlg, page, pdf):
                return "failed_resume_upload"
            if cover.is_file() and "cover letter" in dlg.inner_text().lower():
                btn = dlg.get_by_text(re.compile(r"Upload cover letter", re.I))
                if btn.count():
                    with page.expect_file_chooser(timeout=8000) as fc:
                        btn.first.click(force=True)
                    fc.value.set_files(str(cover))
                    page.wait_for_timeout(2500)
            resume_uploaded = True
            for action in ["Review", "Next"]:
                if click_footer(dlg, page, action):
                    break
            continue

        txt = dlg.inner_text().lower()
        if "phone country code" in txt or ("contact" in txt and "%" in dlg.inner_text()[:80]):
            fill_contact(dlg, page)
        elif not on_resume_step(dlg):
            fill_questions(dlg, page)

        for action in ["Submit application", "Review", "Next"]:
            if click_footer(dlg, page, action):
                break
        else:
            break

    if "application submitted" in page.locator("body").inner_text().lower():
        log_job(f"{title} | {company}", link, f"LinkedIn Easy Apply; job {job_id}; resume from {slug}")
        return "submitted"
    return "failed"


def collect_jobs(page) -> list[dict]:
    for _ in range(14):
        page.mouse.wheel(0, 2000)
        page.wait_for_timeout(200)
    body = page.locator("body").inner_text()
    lines = [l.strip() for l in body.split("\n") if l.strip()]
    skip = {
        "easy apply", "remote", "full-time", "contract", "part-time", "viewed", "saved",
        "united states", "be an early applicant", "actively reviewing applicants",
        "promoted by hirer", "medical", "401(k)", "vision", "dental",
    }
    jobs: list[dict] = []
    for i in range(len(lines) - 2):
        title = lines[i].replace(" (Verified job)", "").strip()
        if i + 1 < len(lines) and lines[i + 1] == lines[i]:
            company = lines[i + 2] if i + 2 < len(lines) else ""
        elif re.match(r"^(Software|Senior|Staff|Backend|Frontend|Product|Snr|Full|Implementation)", title, re.I):
            company = lines[i + 1]
        else:
            continue
        if company.lower() in skip or len(company) < 2:
            continue
        block = "\n".join(lines[i : i + 18])
        if "Easy Apply" in block and "Applied" not in block:
            if not any(s in company.lower() for s in SKIP_COMPANIES):
                jobs.append({"title": title, "company": company})
    seen: set[tuple[str, str]] = set()
    out = []
    for j in jobs:
        key = (j["company"].lower(), j["title"].lower())
        if key not in seen:
            seen.add(key)
            out.append(j)
    return out


def run_batch(max_jobs: int = 999) -> list[dict]:
    applied_ids = load_applied_ids()
    results: list[dict] = []
    consecutive_empty = 0

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(DEFAULT_CDP)
        page = browser.contexts[0].pages[0]

        while len(results) < max_jobs and consecutive_empty < 3:
            page.goto(SEARCH_URL, wait_until="domcontentloaded")
            page.wait_for_timeout(3500)
            candidates = collect_jobs(page)
            print(f"Scan: {len(candidates)} candidates, {len(applied_ids)} already logged")

            progress = False
            for job in candidates:
                if len(results) >= max_jobs:
                    break
                company, title = job["company"], job["title"]
                try:
                    page.get_by_text(company, exact=False).first.click(force=True)
                    page.wait_for_timeout(2500)
                except Exception:
                    continue
                m = re.search(r"currentJobId=(\d+)", page.url)
                if not m:
                    continue
                job_id = m.group(1)
                if job_id in applied_ids:
                    continue

                slug = slugify(company, title)
                print(f"Applying: {title} | {company} ({job_id})")
                try:
                    status = apply_job(page, job_id, company, title, slug)
                except Exception as exc:
                    status = f"error:{exc}"
                applied_ids.add(job_id)
                results.append({"job_id": job_id, "title": title, "company": company, "status": status})
                print(f"  -> {status}")
                progress = True
                if status == "submitted":
                    consecutive_empty = 0

            if not progress:
                consecutive_empty += 1
                page.keyboard.press("End")
                page.wait_for_timeout(1000)
            else:
                consecutive_empty = 0

        browser.close()
    return results


def main() -> None:
    max_jobs = int(sys.argv[1]) if len(sys.argv) > 1 else 999
    results = run_batch(max_jobs)
    submitted = [r for r in results if r["status"] == "submitted"]
    print(f"\nDone: {len(submitted)} submitted / {len(results)} attempted")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
