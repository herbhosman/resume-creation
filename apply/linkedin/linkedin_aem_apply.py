#!/usr/bin/env python3
"""LinkedIn Easy Apply for AEM/Adobe roles — remote only (GM hybrid exception)."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import date
from urllib.parse import parse_qs, unquote, urlencode, urlparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from playwright.sync_api import Browser, Playwright, sync_playwright

from lib.config import (
    AEM_SEARCH_URL,
    APPLICANT_ADDRESS_LINE1,
    APPLICANT_CITY,
    APPLICANT_EMAIL,
    APPLICANT_FIRST_NAME,
    APPLICANT_LAST_NAME,
    APPLICANT_LINKEDIN,
    APPLICANT_NAME,
    APPLICANT_PHONE_DIGITS,
    APPLICANT_PREFERRED_NAME,
    APPLICANT_STATE,
    APPLICANT_ZIP,
    CDP_URL,
    JOBS_SPREADSHEET_ID,
    SKIP_COMPANIES as SKIP_COMPANIES_LIST,
    cover_letter_header,
)
from lib.paths import ROOT as PROJECT_ROOT, resolve_aem_template, resolve_exports_dir

SCRIPT_DIR = PROJECT_ROOT
AEM_TEMPLATE = resolve_aem_template()
EXPORTS = resolve_exports_dir()
DEFAULT_CDP = CDP_URL
SEARCH_URL = AEM_SEARCH_URL

SKIP_COMPANIES = set(SKIP_COMPANIES_LIST)

EASY_APPLY_LIMIT_FILE = Path("/tmp/aem-ea-limit-hit")
EASY_APPLY_LIMIT_RE = re.compile(
    r"easy apply limit|maximum number of jobs|max(?:imum)? number of applications|"
    r"limit daily submissions|reached today'?s easy apply|"
    r"great effort applying today|you'?ve applied to the maximum|"
    r"you have reached today'?s easy apply|daily submission limit",
    re.I,
)


def company_skipped(company: str) -> bool:
    c = company.lower().strip()
    return any(s in c for s in SKIP_COMPANIES)


def easy_apply_limit_in_text(text: str) -> bool:
    return bool(EASY_APPLY_LIMIT_RE.search(text))


def easy_apply_blocked() -> bool:
    """True when LinkedIn daily Easy Apply cap was hit (persists ~24h)."""
    if not EASY_APPLY_LIMIT_FILE.is_file():
        return False
    try:
        data = json.loads(EASY_APPLY_LIMIT_FILE.read_text(encoding="utf-8"))
        hit_at = datetime.fromisoformat(data["hit_at"])
        if datetime.now() - hit_at > timedelta(hours=24):
            EASY_APPLY_LIMIT_FILE.unlink(missing_ok=True)
            return False
        return True
    except Exception:
        return False


def mark_easy_apply_limit(reason: str = "") -> None:
    payload = {"hit_at": datetime.now().isoformat(), "reason": reason}
    EASY_APPLY_LIMIT_FILE.write_text(json.dumps(payload), encoding="utf-8")
    print(
        f"LinkedIn daily Easy Apply limit reached — skipping EA jobs for 24h ({reason})",
        flush=True,
    )


def clear_easy_apply_limit() -> None:
    EASY_APPLY_LIMIT_FILE.unlink(missing_ok=True)


def active_search_url() -> str:
    return os.environ.get("AEM_SEARCH_URL", SEARCH_URL)


def connect_cdp(playwright: Playwright, cdp: str = DEFAULT_CDP) -> Browser:
    """Connect to job Chrome; retry when another CDP client races us."""
    last_exc: Exception | None = None
    for attempt in range(8):
        try:
            return playwright.chromium.connect_over_cdp(cdp)
        except Exception as exc:
            last_exc = exc
            print(f"CDP connect retry {attempt + 1}: {exc}", flush=True)
            time.sleep(2)
    raise last_exc  # type: ignore[misc]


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
            if not row:
                continue
            cell = row[0]
            if "jobs/view/" in cell:
                ids.add(cell.split("jobs/view/")[-1].split("/")[0].split("?")[0])
            elif re.fullmatch(r"\d{8,12}", cell.strip()):
                ids.add(cell.strip())
    except Exception as exc:
        print(f"Warning: spreadsheet load failed: {exc}")
    return ids


def slugify(company: str, title: str) -> str:
    raw = f"{company}-{title}".lower()
    return re.sub(r"[^a-z0-9]+", "-", raw).strip("-")[:80].strip("-")


def log_job(title: str, link: str, notes: str, outcome: str = "Submitted") -> None:
    venv_py = SCRIPT_DIR / ".venv" / "bin" / "python"
    tracker = SCRIPT_DIR / "apply" / "tracking" / "job_tracker.py"
    subprocess.run(
        [
            str(venv_py), str(tracker), "log",
            "--title", title, "--link", link, "--outcome", outcome,
            "--applied", "Yes", "--employment", "FT", "--remote", "Yes",
            "--date", date.today().isoformat(), "--notes", notes,
        ],
        cwd=str(SCRIPT_DIR), check=True,
    )


def ensure_aem_export(slug: str, company: str, title: str, desc: str = "") -> Path:
    d = EXPORTS / slug
    d.mkdir(parents=True, exist_ok=True)
    resume_json = d / "resume.json"
    cover_md = d / "cover-letter.md"
    if not resume_json.is_file():
        shutil.copy2(AEM_TEMPLATE / "resume.json", resume_json)
        data = json.loads(resume_json.read_text(encoding="utf-8"))
        label = "AEM Developer | Java, React, Content Fragments, and Dispatcher"
        if re.search(r"architect|lead", title, re.I):
            label = "AEM Technical Architect | Java, React, and Enterprise Delivery"
        elif re.search(r"EDS|Edge Delivery", title + desc, re.I):
            label = "AEM Developer | Edge Delivery, React, Java, and Headless Content"
        data["basics"]["label"] = label
        data["basics"]["summary"] = (
            "Adobe Experience Manager developer with delivery experience at Adobe, Pluralsight, "
            "Hoodoo, and Caesars: Java, HTL, Sling models, OSGi, dispatcher, CDN, Content Fragments, "
            "and Experience Fragments. Hands-on React on AEM components, API integrations, and "
            "production debugging. Freelance contract AEM work plus scoped AI agents and workflow "
            "automation with human-in-the-loop guardrails."
        )
        for job in data.get("work", []):
            if job.get("company") == "Self-employed":
                job["summary"] = "Contract AEM delivery, AI agents, and workflow automation."
                job["highlights"] = [
                    "Built AEM components in Java and HTL with Sling models and OSGi for contract WCMS clients.",
                    "Built scoped AI agents and workflow automation with human-in-the-loop guardrails.",
                    "Used Cursor and Claude Code daily to accelerate debugging and implementation.",
                ]
        resume_json.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    if not cover_md.is_file():
        cover_md.write_text(
            f"""{cover_letter_header()}

Dear {company} hiring team,

I am applying for the {title} role. I have delivered Adobe Experience Manager work at Adobe, Pluralsight, Hoodoo, and Caesars—including Java, HTL, Sling models, dispatcher, Content Fragments, Experience Fragments, and React on AEM components. I hold Adobe Certified Expert credentials for AEM Sites Developer and Business Practitioner.

Recent freelance work adds contract AEM components plus scoped AI agents and workflow automation. Thank you for reviewing my application.

Sincerely,
{APPLICANT_NAME}
""",
            encoding="utf-8",
        )
    subprocess.run(["bash", str(SCRIPT_DIR / "scripts" / "teal-export.sh"), slug], cwd=str(SCRIPT_DIR), check=True)
    return d / "Resume.pdf"


def upload_job_resume(dlg, page, pdf: Path) -> bool:
    btn = dlg.get_by_role("button", name=re.compile(r"Upload resume", re.I))
    if not btn.count():
        btn = dlg.get_by_text(re.compile(r"Upload resume", re.I))
    if btn.count():
        with page.expect_file_chooser(timeout=8000) as fc:
            btn.first.click(force=True)
        fc.value.set_files(str(pdf))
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
    return "upload resume" in t or "updated resume" in t or (
        "resume" in t and (dlg.locator('input[type="radio"]').count() or dlg.locator('input[type="file"]').count())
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
        loc_text = f"{APPLICANT_CITY}, {APPLICANT_STATE}, United States"
        loc.first.fill(loc_text)
        page.wait_for_timeout(1200)
        opt = dlg.locator('[role="option"]').filter(has_text=re.compile(APPLICANT_CITY[:20], re.I))
        if opt.count():
            opt.first.click(force=True)
        else:
            loc.first.press("ArrowDown")
            loc.first.press("Enter")


def fill_questions(dlg, page, *, gm: bool = False) -> None:
    t = dlg.inner_text().lower()
    if "legal first name" in t:
        for label, val in [
            (r"legal first name", APPLICANT_PREFERRED_NAME), (r"legal last name", APPLICANT_LAST_NAME),
            (r"Address Line 1", APPLICANT_ADDRESS_LINE1), (r"City", APPLICANT_CITY),
            (r"Postal Code", APPLICANT_ZIP),
            (r"LinkedIn Profile", APPLICANT_LINKEDIN),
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
    for inp in dlg.locator('input[type="text"], input[type="number"]').all():
        if not inp.is_visible() or inp.input_value().strip():
            continue
        lbl = inp.evaluate(
            'el => String(el.labels?.[0]?.innerText || el.getAttribute("aria-label") || "")'
        ).lower()
        if any(x in lbl for x in ["phone", "location", "middle name", "address line 2"]):
            continue
        if re.search(r"year|experience|how many", lbl):
            inp.fill("15")
    dlg.evaluate(
        """(el, opts) => {
      const gm = opts && opts.gm;
      const dialog = el.closest('[role="dialog"]') || el;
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
          if (legend.includes('relocate') || legend.includes('relocation') || legend.includes('willing to move')) pick = 'no';
          else if (legend.includes('sponsor') || legend.includes('visa')) pick = 'no';
          else if (gm && (legend.includes('hybrid') || legend.includes('on-site') || legend.includes('onsite'))) {
            if (legend.includes('relocate') || legend.includes('commute') || legend.includes('report')) pick = 'no';
          }
          const target = radios.find(r => (r.labels?.[0]?.innerText || '').trim().toLowerCase() === pick)
            || radios.find(r => (r.labels?.[0]?.innerText || '').trim().toLowerCase() === 'yes')
            || radios[0];
          target.click();
        }
      }
    }""",
        {"gm": gm},
    )
    # explicit relocate questions in text fields / labels
    for label_pat, val in [
        (r"relocate", "No"),
        (r"relocation", "No"),
        (r"willing to move", "No"),
    ]:
        loc = dlg.get_by_label(re.compile(label_pat, re.I))
        if loc.count() and gm:
            try:
                loc.first.fill(val)
            except Exception:
                pass


def click_footer(dlg, page, label: str) -> bool:
    btn = dlg.locator("footer").locator("button").filter(has_text=re.compile(label, re.I))
    if btn.count():
        btn.first.click(force=True)
        page.wait_for_timeout(9000 if "Submit" in label else 2500)
        return True
    return False


def job_eligible(body: str, company: str = "") -> tuple[bool, bool]:
    """Return (eligible, is_gm). Remote only; GM hybrid is the sole exception."""
    gm = "general motors" in company.lower() or bool(
        re.search(r"general motors", body[:1200], re.I)
    )
    aem = bool(
        re.search(
            r"AEM|Adobe Experience|Experience Manager|Edge Delivery|EDS|CMS & Digital|Workfront",
            body,
            re.I,
        )
    )
    if not aem:
        return False, gm
    if gm:
        return True, True
    remote_markers = re.search(
        r"\(Remote\)|100% Remote|United States \(Remote\)|-REMOTE|remote with|^Remote$",
        body,
        re.I | re.M,
    )
    if re.search(r"\bbased onsite\b|\bonsite in\b|\bon-site\b|\bOn-site\b", body, re.I):
        if not gm:
            return False, gm
    if re.search(r"\(Hybrid\)", body[:2000]) and not remote_markers:
        return False, gm
    if remote_markers:
        return True, gm
    return False, gm


def apply_easy(
    page,
    job_id: str,
    company: str,
    title: str,
    slug: str,
    desc: str,
    gm: bool,
    search_url: str | None = None,
) -> str:
    if easy_apply_blocked():
        return "ea_limit"
    pdf = ensure_aem_export(slug, company, title, desc)
    cover = pdf.parent / "Cover Letter.pdf"
    link = f"https://www.linkedin.com/jobs/view/{job_id}/"
    body = ensure_job_open(page, job_id, search_url=search_url)
    if easy_apply_limit_in_text(body):
        mark_easy_apply_limit("job page banner")
        return "ea_limit"
    if "application submitted" in body.lower():
        return "already"
    if not page.locator('[aria-label="Easy Apply to this job"]').count():
        return "no_ea"
    page.locator('[aria-label="Easy Apply to this job"]').first.click(force=True)
    page.wait_for_timeout(3000)

    resume_uploaded = False
    for _ in range(25):
        dlg = page.locator('[role="dialog"]')
        if not dlg.count():
            break
        dlg = dlg.first
        dlg_text = dlg.inner_text()
        if easy_apply_limit_in_text(dlg_text) or easy_apply_limit_in_text(page.locator("body").inner_text()):
            mark_easy_apply_limit("Easy Apply dialog")
            return "ea_limit"
        if on_resume_step(dlg) and not resume_uploaded:
            if not upload_job_resume(dlg, page, pdf):
                return "failed_resume"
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
        if "phone country code" in txt or ("contact" in txt and "%" in dlg.inner_text()[:100]):
            fill_contact(dlg, page)
        elif not on_resume_step(dlg):
            fill_questions(dlg, page, gm=gm)
        for action in ["Submit application", "Review", "Next"]:
            if click_footer(dlg, page, action):
                break
        else:
            break
    if "application submitted" in page.locator("body").inner_text().lower():
        log_job(f"{title} | {company}", link, f"LinkedIn Easy Apply AEM; job {job_id}; {slug}")
        return "submitted"
    return "failed"


def decode_linkedin_safety_url(href: str | None) -> str | None:
    """Unwrap linkedin.com/safety/go redirect links."""
    if not href:
        return None
    if "linkedin.com/safety/go" not in href:
        return href if href.startswith("http") else None
    parsed = urlparse(href)
    qs = parse_qs(parsed.query)
    for key in ("url", "u"):
        if key in qs and qs[key]:
            return unquote(qs[key][0])
    return None


def _first_visible(locator):
    for i in range(locator.count()):
        el = locator.nth(i)
        try:
            if el.is_visible():
                return el
        except Exception:
            continue
    return None


def find_external_apply(page):
    """Locator for the blue company-site Apply button (2026 LinkedIn layout)."""
    try:
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(400)
    except Exception:
        pass

    for sel in (
        'a[aria-label="Apply on company website"]',
        'button[aria-label="Apply on company website"]',
        'a[aria-label*="Apply on company"]',
        'button[aria-label*="Apply on company"]',
        'a[data-tracking-control-name="public_jobs_apply-link-offsite"]',
        'a[data-tracking-control-name*="apply-link-offsite"]',
    ):
        loc = _first_visible(page.locator(sel))
        if loc:
            return loc

    for role in ("link", "button"):
        loc = _first_visible(
            page.get_by_role(role, name=re.compile(r"^Apply(\s+on\s+company\s+website)?$", re.I))
        )
        if loc:
            return loc

    for loc in (
        page.locator('a[href*="linkedin.com/safety/go"]'),
        page.locator("a.jobs-apply-button, button.jobs-apply-button"),
        page.locator(".jobs-unified-top-card a[href*='safety/go']"),
        page.locator(".job-details-jobs-unified-top-card a[href*='safety/go']"),
    ):
        for i in range(loc.count()):
            el = loc.nth(i)
            try:
                if not el.is_visible():
                    continue
                text = re.sub(r"\s+", " ", (el.inner_text() or "").strip())
                aria = (el.get_attribute("aria-label") or "").lower()
                if text.lower() == "apply" or "apply on company" in aria:
                    return el
            except Exception:
                continue

    return None


def resolve_external_apply_url(target) -> str | None:
    """Best-effort destination URL for the LinkedIn off-site Apply control."""
    for attr in ("href", "data-url", "data-href"):
        raw = target.get_attribute(attr)
        decoded = decode_linkedin_safety_url(raw)
        if decoded and "linkedin.com/jobs/view" not in decoded:
            return decoded
    onclick = target.get_attribute("onclick") or ""
    m = re.search(r"https?://[^'\"\\s]+", onclick)
    if m and "linkedin.com/jobs/view" not in m.group(0):
        return m.group(0)
    return None


def detect_apply_type(page) -> str:
    """Return easy, external, or none for the job detail page."""
    if page.locator('[aria-label="Easy Apply to this job"]').count():
        return "easy"
    if find_external_apply(page):
        return "external"
    return "none"


def try_workday_quick(page, pdf: Path) -> str:
    """First-step Workday automation: resume upload + Continue when possible."""
    url = page.url.lower()
    if "myworkdayjobs.com" not in url:
        return "external_opened"
    page.wait_for_timeout(2000)
    for label in ("Autofill with Resume", "Apply with Resume", "Apply Manually"):
        btn = page.get_by_role("button", name=re.compile(label, re.I))
        if btn.count():
            btn.first.click(force=True)
            page.wait_for_timeout(2000)
            break
    fi = page.locator("input[type='file']")
    if fi.count():
        fi.first.set_input_files(str(pdf))
        page.wait_for_timeout(2500)
        nxt = page.locator("[data-automation-id='pageFooterNextButton']")
        if nxt.count():
            nxt.first.click(force=True)
            page.wait_for_timeout(3000)
            return "workday_started"
        return "resume_uploaded"
    if "jobTasks/completed/application" in page.url:
        return "submitted"
    return "external_opened"


def try_external_ats(page, pdf: Path, cover: Path | None = None) -> str:
    from apply.ats.external_ats_apply import complete_external_application

    return complete_external_application(page, pdf, cover)


def wait_for_jobs_ready(page) -> None:
    """Wait for LinkedIn job search list + detail pane to finish loading."""
    try:
        page.wait_for_load_state("domcontentloaded", timeout=60000)
    except Exception:
        pass
    try:
        page.wait_for_load_state("networkidle", timeout=45000)
    except Exception:
        pass
    for sel in (
        "li.scaffold-layout__list-item",
        "ul.jobs-search-results__list li",
        ".jobs-search-results-list",
    ):
        loc = page.locator(sel)
        if loc.count():
            try:
                loc.first.wait_for(state="visible", timeout=30000)
                break
            except Exception:
                continue
    page.wait_for_timeout(2000)


def preserve_search_url(
    url: str,
    *,
    start: int | None = None,
    current_job_id: str | None = None,
) -> str:
    """Keep the user's LinkedIn search URL; only change pagination or currentJobId."""
    parsed = urlparse(url.strip())
    qs = parse_qs(parsed.query, keep_blank_values=True)
    if start is not None:
        if start > 0:
            qs["start"] = [str(start)]
        else:
            qs.pop("start", None)
    if current_job_id:
        qs["currentJobId"] = [current_job_id]
    flat = {k: v[-1] for k, v in qs.items() if v and str(v[-1]).strip()}
    path = parsed.path or "/jobs/search-results/"
    return f"{parsed.scheme}://{parsed.netloc}{path}?{urlencode(flat)}"


def job_detail_body(page) -> str:
    """Job description text from split-view detail pane or full page."""
    for sel in (
        ".jobs-search__job-details",
        ".jobs-details",
        ".job-view-layout",
        "div.scaffold-layout__detail",
        ".jobs-details__main-content",
    ):
        loc = page.locator(sel)
        if loc.count():
            try:
                if loc.first.is_visible():
                    text = loc.first.inner_text()
                    if len(text.strip()) > 200:
                        return text
            except Exception:
                continue
    return page.locator("body").inner_text()


def open_job_in_search(page, search_url: str, job_id: str) -> None:
    """Select a job on search-results without rewriting filters or path."""
    if current_job_id(page) == job_id:
        wait_for_jobs_ready(page)
        if len(job_detail_body(page)) > 300:
            return
    url = preserve_search_url(search_url, current_job_id=job_id)
    print(f"  open job {job_id} in search", flush=True)
    page.goto(url, wait_until="domcontentloaded", timeout=90000)
    wait_for_jobs_ready(page)
    for _ in range(12):
        if job_id in page.url:
            body = job_detail_body(page)
            if len(body) > 300:
                return
        page.wait_for_timeout(1000)
    raise RuntimeError(f"Job {job_id} detail did not load; at {page.url}")


def ensure_job_open(page, job_id: str, search_url: str | None = None) -> str:
    """Open job detail; return body text."""
    if search_url:
        open_job_in_search(page, search_url, job_id)
    else:
        goto_job_view(page, job_id)
        wait_for_jobs_ready(page)
    return job_detail_body(page)


def goto_job_view(page, job_id: str) -> None:
    """Open a job detail page and confirm we landed on the right listing."""
    link = f"https://www.linkedin.com/jobs/view/{job_id}/"
    for attempt in range(3):
        page.goto(link, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)
        if job_id in page.url:
            return
    raise RuntimeError(f"Could not open job {job_id}; at {page.url}")


def open_external_apply_page(page, job_link: str):
    """Click company Apply and return the external careers tab."""
    target = find_external_apply(page)
    if not target:
        print("  external Apply: button not found", flush=True)
        return None

    try:
        target.scroll_into_view_if_needed(timeout=5000)
        page.wait_for_timeout(500)
    except Exception:
        pass

    ctx = page.context
    known_urls = {pg.url for pg in ctx.pages}
    dest = resolve_external_apply_url(target)
    if dest:
        print(f"  external Apply: navigating to {dest[:100]}", flush=True)
        ext = ctx.new_page()
        ext.goto(dest, wait_until="domcontentloaded", timeout=60000)
        return ext

    for click_fn in (
        lambda: target.click(force=True, timeout=8000),
        lambda: target.click(force=True, no_wait_after=True, timeout=8000),
        lambda: target.dispatch_event("click"),
        lambda: target.evaluate("el => el.click()"),
    ):
        try:
            with ctx.expect_page(timeout=6000) as pinfo:
                click_fn()
            ext = pinfo.value
            ext.wait_for_load_state("domcontentloaded", timeout=60000)
            return ext
        except Exception:
            try:
                click_fn()
            except Exception:
                continue
            page.wait_for_timeout(2500)
            for pg in ctx.pages:
                url = pg.url
                if url not in known_urls and "/jobs/view/" not in url and "/jobs/search" not in url:
                    pg.wait_for_load_state("domcontentloaded", timeout=60000)
                    return pg
            for pg in ctx.pages:
                url = pg.url.lower()
                if "myworkdayjobs.com" in url or "careers." in url or "/applications/" in url:
                    return pg
                if "linkedin.com" not in url:
                    return pg

    print("  external Apply: click did not open a new tab", flush=True)
    return None


def apply_external(
    page,
    job_id: str,
    company: str,
    title: str,
    slug: str,
    desc: str,
    gm: bool,
    search_url: str | None = None,
) -> str:
    """Click LinkedIn Apply (company site) and run first-step ATS automation."""
    pdf = ensure_aem_export(slug, company, title, desc)
    link = f"https://www.linkedin.com/jobs/view/{job_id}/"
    ensure_job_open(page, job_id, search_url=search_url)
    ext = open_external_apply_page(page, link)
    if not ext:
        return "no_external"
    ext.wait_for_timeout(3000)
    print(f"  external site: {ext.url[:120]}", flush=True)
    cover = pdf.parent / "Cover Letter.pdf"
    status = try_external_ats(ext, pdf, cover if cover.is_file() else None)
    notes = f"LinkedIn external Apply AEM; job {job_id}; {slug}; site {ext.url[:120]}"
    if status == "submitted":
        log_job(f"{title} | {company}", link, notes, outcome="Submitted")
    elif status == "filled":
        log_job(f"{title} | {company}", link, notes, outcome="External — filled")
    elif status in ("workday_started", "resume_uploaded"):
        log_job(f"{title} | {company}", link, notes, outcome="External — in progress")
    elif status == "external_opened":
        log_job(f"{title} | {company}", link, notes, outcome="External — opened")
    return status


def apply_job(page, job: dict, slug: str, search_url: str | None = None) -> str:
    """Route to Easy Apply or company-site Apply."""
    apply_type = job.get("apply_type", "easy")
    if apply_type == "external":
        return apply_external(
            page,
            job["job_id"],
            job["company"],
            job["title"],
            slug,
            job.get("desc", ""),
            job["gm"],
            search_url=search_url,
        )
    return apply_easy(
        page,
        job["job_id"],
        job["company"],
        job["title"],
        slug,
        job.get("desc", ""),
        job["gm"],
        search_url=search_url,
    )


def extract_company(body: str) -> str:
    for marker in ("Promoted by hirer", "Actively reviewing applicants", "United States (Remote)"):
        idx = body.find(marker)
        if idx > 0:
            chunk = body[max(0, idx - 250):idx]
            lines = [l.strip() for l in chunk.split("\n") if l.strip()]
            if lines:
                return lines[-1]
    return "Unknown"


def parse_job_detail(body: str) -> tuple[str, str]:
    """Company and title from a /jobs/view/ page."""
    lines = [l.strip() for l in body.split("\n") if l.strip()]
    for i, line in enumerate(lines):
        if line == "Try Premium for $0" and i + 2 < len(lines):
            return lines[i + 1], lines[i + 2]
    for marker in ("Promoted by hirer", "Actively reviewing applicants"):
        idx = body.find(marker)
        if idx > 0:
            chunk = body[max(0, idx - 300):idx]
            chunk_lines = [l.strip() for l in chunk.split("\n") if l.strip()]
            if len(chunk_lines) >= 2:
                return chunk_lines[-2], chunk_lines[-1]
    return extract_company(body), "AEM Developer"


def current_job_id(page) -> str | None:
    m = re.search(r"currentJobId=(\d+)", page.url)
    return m.group(1) if m else None


def select_job_in_list(page, title: str) -> str | None:
    """Click a job row on search-results and return its LinkedIn job id."""
    btn = page.locator(f'button[aria-label="Dismiss {title} job"]')
    if not btn.count():
        btn = page.locator("button[aria-label^='Dismiss ']").filter(
            has_text=re.compile(re.escape(title[:35]), re.I)
        )
    if not btn.count():
        return None
    try:
        btn.first.scroll_into_view_if_needed(timeout=5000)
    except Exception:
        pass
    card = btn.first.locator("xpath=ancestor::*[self::li or self::div][position()<=6]").last
    try:
        card.click(force=True, timeout=8000)
    except Exception:
        page.get_by_text(title, exact=False).first.click(force=True)
    page.wait_for_timeout(2500)
    wait_for_jobs_ready(page)
    return current_job_id(page)


def collect_search_cards(page) -> list[dict]:
    """Job cards from classic /jobs/search/ or newer /jobs/search-results/ layout."""
    cards = page.evaluate(
        """() => {
        const out = [];
        const seen = new Set();
        for (const el of document.querySelectorAll('li.scaffold-layout__list-item')) {
            let jid = el.getAttribute('data-occludable-job-id') || el.getAttribute('data-job-id');
            if (!jid) {
                const a = el.querySelector('a[href*="currentJobId="], a[href*="/jobs/view/"]');
                if (a) {
                    const m = a.href.match(/currentJobId=(\\d+)/) || a.href.match(/\\/jobs\\/view\\/(\\d+)/);
                    jid = m ? m[1] : null;
                }
            }
            if (!jid || seen.has(jid)) continue;
            const raw = (el.innerText || '').trim();
            if (raw.length < 20) continue;
            const lines = raw.split('\\n').map(s => s.trim()).filter(Boolean);
            if (!lines.length) continue;
            const title = lines[0].replace(' (Verified job)', '');
            const company = lines[1] || '';
            const applied = lines.some(l => l === 'Applied');
            const viewed = lines.some(l => l === 'Viewed');
            seen.add(jid);
            out.push({ id: jid, title, company, applied, viewed });
        }
        for (const btn of document.querySelectorAll('button[aria-label^="Dismiss "]')) {
            const title = (btn.getAttribute('aria-label') || '')
                .replace(/^Dismiss /, '').replace(/ job$/, '').trim();
            if (!title || seen.has(title)) continue;
            let card = btn.parentElement;
            let raw = '';
            for (let i = 0; i < 12 && card; i++) {
                raw = (card.innerText || '').trim();
                if (raw.includes(title.slice(0, Math.min(28, title.length))) && raw.length > 40) break;
                card = card.parentElement;
            }
            const lines = raw.split('\\n').map(s => s.trim()).filter(Boolean);
            let company = '';
            for (const line of lines) {
                if (line === title || line.startsWith('Selected,')) continue;
                if (/\\(Remote\\)|\\(Hybrid\\)|\\(On-site\\)/.test(line)) continue;
                if (/Posted|Easy Apply|Viewed|Saved|ago|applicant|benefit|connection|alumni|Dismiss/i.test(line)) continue;
                if (line.length > 2 && line.length < 90) { company = line; break; }
            }
            const applied = /\\bApplied\\b/.test(raw);
            const viewed = /\\bViewed\\b/.test(raw);
            seen.add(title);
            out.push({ id: '', title, company, applied, viewed });
        }
        return out;
    }"""
    )
    return cards


def inspect_job_page(page, job_id: str, search_url: str | None = None, *, force: bool = False) -> dict:
    """Load job detail and return metadata + skip reason if not a candidate."""
    link = f"https://www.linkedin.com/jobs/view/{job_id}/"
    body = ensure_job_open(page, job_id, search_url=search_url)
    if easy_apply_limit_in_text(body):
        mark_easy_apply_limit("job page banner")
    company, title = parse_job_detail(body)
    if company_skipped(company):
        return {"skip": f"company {company}", "job_id": job_id}
    ok, gm = job_eligible(body, company)
    if not ok:
        return {"skip": "not eligible (AEM/remote filter)", "job_id": job_id, "title": title, "company": company}
    if re.search(r"\bbased onsite\b|\bonsite in\b", body, re.I) and not gm:
        return {"skip": "onsite", "job_id": job_id, "title": title, "company": company}
    applied_btn = page.locator("button").filter(has_text=re.compile("^Applied$", re.I)).count() > 0
    if not force and (applied_btn or "application submitted" in body.lower()):
        return {"skip": "already applied", "job_id": job_id, "title": title, "company": company}
    if force and re.search(r"\bViewed\b", body):
        print(f"  force: proceeding despite Viewed status", flush=True)
    apply_type = detect_apply_type(page)
    if apply_type == "none":
        return {"skip": "no apply button", "job_id": job_id, "title": title, "company": company}
    return {
        "job_id": job_id,
        "title": title,
        "company": company,
        "gm": gm,
        "desc": body,
        "apply_type": apply_type,
        "link": link,
    }


def process_search_list(
    page,
    applied: set[str],
    search_url: str,
    results: list[dict],
    max_jobs: int,
    force_job_id: str | None = None,
) -> int:
    """Walk the user's search URL job-by-job: inspect, apply, next."""
    submitted_round = 0
    seen_ids: set[str] = set()
    ea_blocked = easy_apply_blocked()
    base = search_url.strip()
    print(f"Search URL (exact): {base[:160]}", flush=True)
    if ea_blocked:
        print("Easy Apply daily limit — using company-site Apply where available", flush=True)
    if force_job_id:
        applied.discard(force_job_id)
        print(f"Force apply job {force_job_id} (ignore viewed/tracked)", flush=True)

    for start in range(0, 150, 25):
        list_url = preserve_search_url(base, start=start if "search-results" not in base else 0)
        print(f"\n--- Page start={start} ---", flush=True)
        print(f"Loading: {list_url[:160]}", flush=True)
        page.goto(list_url, wait_until="domcontentloaded", timeout=90000)
        wait_for_jobs_ready(page)
        try:
            page.mouse.wheel(0, 900)
            page.wait_for_timeout(1500)
        except Exception:
            pass
        cards = collect_search_cards(page)
        if not cards:
            page.wait_for_timeout(5000)
            cards = collect_search_cards(page)
        print(f"  {len(cards)} jobs on page", flush=True)
        if not cards:
            if start == 0:
                print("  No job cards found — check LinkedIn login/search page", flush=True)
            break

        for idx, card in enumerate(cards, 1):
            jid = str(card.get("id", "")).strip()
            card_title = (card.get("title") or "").strip()
            card_company = (card.get("company") or "").strip()
            if not jid and card_title:
                jid = select_job_in_list(page, card_title) or ""
            if not jid:
                print(f"  [{idx}] skip — could not resolve job id for {card_title[:40]}", flush=True)
                continue
            if jid in applied or jid in seen_ids:
                if force_job_id and jid == force_job_id:
                    print(f"  [{idx}] force {jid} (was tracked/viewed)", flush=True)
                else:
                    print(f"  [{idx}] skip {jid} already tracked", flush=True)
                    continue
            if force_job_id and jid != force_job_id:
                continue
            seen_ids.add(jid)
            if card.get("applied"):
                print(f"  [{idx}] skip {jid} applied (list card)", flush=True)
                continue
            if company_skipped(card_company):
                print(f"  [{idx}] skip {jid} company {card_company[:40]}", flush=True)
                continue

            print(f"\n  [{idx}/{len(cards)}] Job {jid}: {card_title[:50]} | {card_company[:30]}", flush=True)
            try:
                info = inspect_job_page(
                    page, jid, search_url=base, force=bool(force_job_id and jid == force_job_id)
                )
            except Exception as exc:
                print(f"  skip {jid} error: {exc}", flush=True)
                continue
            if info.get("skip"):
                print(f"  skip {jid} {info['skip']}", flush=True)
                continue
            apply_type = info.get("apply_type", "none")
            if apply_type == "easy" and ea_blocked:
                print(f"  skip {jid} Easy Apply only (daily limit)", flush=True)
                continue
            if apply_type == "none":
                print(f"  skip {jid} no apply button", flush=True)
                continue

            if len(
                [
                    r
                    for r in results
                    if r["status"] in ("submitted", "workday_started", "resume_uploaded", "external_opened", "filled")
                ]
            ) >= max_jobs:
                return submitted_round

            job = {
                "job_id": info["job_id"],
                "title": card_title or info["title"],
                "company": card_company or info["company"],
                "gm": info["gm"],
                "desc": info["desc"],
                "apply_type": apply_type,
            }
            slug = slugify(job["company"], job["title"])
            kind = "External" if apply_type == "external" else "Easy"
            print(f"  Applying ({kind}): {job['title']} | {job['company']}", flush=True)
            try:
                status = apply_job(page, job, slug, search_url=base)
            except Exception as exc:
                status = f"error:{exc}"
            results.append({**job, "status": status, "slug": slug})
            applied.add(jid)
            print(f"  -> {status}", flush=True)
            if status == "ea_limit":
                return submitted_round
            if status in ("submitted", "workday_started", "resume_uploaded", "filled"):
                submitted_round += 1
            if force_job_id and jid == force_job_id:
                return submitted_round

            # Back to list for the next job (same filters, same page)
            page.goto(list_url, wait_until="domcontentloaded", timeout=90000)
            wait_for_jobs_ready(page)

        nxt = page.locator('[data-testid="pagination-controls-next-button-visible"]')
        if "search-results" in base and nxt.count():
            try:
                if nxt.first.is_enabled():
                    print("  Next page...", flush=True)
                    nxt.first.click(force=True)
                    wait_for_jobs_ready(page)
                    continue
            except Exception:
                pass
        break

    return submitted_round


def scan_search(page, applied: set[str], search_url: str | None = None) -> list[dict]:
    found: list[dict] = []
    seen_ids: set[str] = set()
    ea_blocked = easy_apply_blocked()
    if ea_blocked:
        print("Easy Apply daily limit — using company-site Apply where available", flush=True)
    try:
        import subprocess as _sp
        _sp.run(
            ["osascript", "-e", 'tell application "Google Chrome" to activate'],
            capture_output=True,
            timeout=5,
        )
    except Exception:
        pass
    base = search_url or active_search_url()
    print(f"Search: {base[:120]}", flush=True)
    try:
        for start in range(0, 150, 25):
            if "search-results" in base:
                url = preserve_search_url(base, start=start)
            else:
                sep = "&" if "?" in base else "?"
                url = f"{base}{sep}start={start}"
            print(f"Scanning search page start={start}...", flush=True)
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=90000)
            except Exception as exc:
                print(f"Search navigation warning at start={start}: {exc}", flush=True)
                page.wait_for_timeout(3000)
                continue
            wait_for_jobs_ready(page)
            cards = collect_search_cards(page)
            print(f"  {len(cards)} job cards on page", flush=True)
            if not cards:
                continue
            for card in cards:
                jid = str(card.get("id", "")).strip()
                title = (card.get("title") or "").strip()
                company = (card.get("company") or "").strip()
                if not jid:
                    continue
                if jid in applied or jid in seen_ids:
                    continue
                seen_ids.add(jid)
                if card.get("applied"):
                    print(f"  skip {jid} applied (list card)", flush=True)
                    continue
                if company_skipped(company):
                    print(f"  skip {jid} company {company[:40]}", flush=True)
                    continue
                try:
                    info = inspect_job_page(page, jid, search_url=base if "search-results" in base else None)
                except Exception as exc:
                    print(f"  skip {jid} error: {exc}", flush=True)
                    continue
                if info.get("skip"):
                    print(f"  skip {jid} {info['skip']}", flush=True)
                    continue
                apply_type = info.get("apply_type", "none")
                if apply_type == "easy" and ea_blocked:
                    print(f"  skip {jid} Easy Apply only (daily limit)", flush=True)
                    continue
                if apply_type == "none":
                    print(f"  skip {jid} no apply button", flush=True)
                    continue
                found.append(
                    {
                        "job_id": info["job_id"],
                        "title": info["title"],
                        "company": info["company"],
                        "gm": info["gm"],
                        "desc": info["desc"],
                        "apply_type": apply_type,
                    }
                )
                kind = "external Apply" if apply_type == "external" else "Easy Apply"
                print(f"  + candidate ({kind}) {jid} {info['title'][:45]} | {info['company'][:30]}", flush=True)
    except Exception as exc:
        print(f"Scan error (partial results): {exc}", flush=True)
    return found


def get_linkedin_page(browser: Browser, search_url: str | None = None):
    ctx = browser.contexts[0]
    page = None
    if search_url:
        for pg in ctx.pages:
            if "linkedin.com/jobs" in pg.url:
                page = pg
                break
        if not page:
            page = ctx.new_page()
    else:
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.set_default_timeout(45000)
    page.set_default_navigation_timeout(90000)
    if search_url:
        url = search_url.strip()
        print(f"Opening search: {url[:160]}", flush=True)
        page.goto(url, wait_until="domcontentloaded", timeout=90000)
        wait_for_jobs_ready(page)
    elif "linkedin.com/jobs" not in page.url:
        page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=60000)
        wait_for_jobs_ready(page)
    return page


def run_round(
    page,
    results: list[dict],
    max_jobs: int,
    search_url: str | None = None,
    force_job_id: str | None = None,
) -> int:
    """One scan+apply cycle. Returns submission count."""
    applied = load_applied_ids()
    applied.update(r["job_id"] for r in results)
    if search_url and "search-results" in search_url:
        return process_search_list(
            page, applied, search_url, results, max_jobs, force_job_id=force_job_id
        )
    candidates = scan_search(page, applied, search_url=search_url)
    print(f"Scan round: {len(candidates)} eligible remote AEM jobs", flush=True)
    submitted_round = 0
    for job in candidates:
        if job.get("apply_type") == "easy" and easy_apply_blocked():
            continue
        if len([r for r in results if r["status"] in ("submitted", "workday_started", "resume_uploaded", "external_opened", "filled")]) >= max_jobs:
            break
        slug = slugify(job["company"], job["title"])
        kind = "External" if job.get("apply_type") == "external" else "Easy"
        print(f"Applying ({kind}): {job['title']} | {job['company']} ({job['job_id']})", flush=True)
        try:
            status = apply_job(page, job, slug, search_url=search_url)
        except Exception as exc:
            status = f"error:{exc}"
        results.append({**job, "status": status, "slug": slug})
        print(f"  -> {status}", flush=True)
        if status == "ea_limit":
            break
        if status in ("submitted", "workday_started", "resume_uploaded", "filled"):
            submitted_round += 1
    return submitted_round


def run_forever(max_jobs: int = 999, search_url: str | None = None) -> None:
    """Never exit; reconnect CDP after session errors."""
    results: list[dict] = []
    while True:
        try:
            with sync_playwright() as p:
                browser = connect_cdp(p)
                page = get_linkedin_page(browser, search_url=search_url)
                print(f"AEM forever session connected (search: {search_url or active_search_url()[:80]}...)", flush=True)
                while True:
                    try:
                        submitted = run_round(page, results, max_jobs, search_url=search_url)
                        if len([r for r in results if r["status"] == "submitted"]) >= max_jobs:
                            print("Max jobs reached; sleeping 10m...", flush=True)
                            time.sleep(600)
                            continue
                        if submitted == 0:
                            wait = 90
                            if easy_apply_blocked():
                                print(f"No submissions (EA limit) — rescanning in {wait}s...", flush=True)
                            else:
                                print(f"No new submissions — rescanning in {wait}s...", flush=True)
                            time.sleep(wait)
                        else:
                            time.sleep(5)
                    except Exception as exc:
                        print(f"Round error (reconnecting): {exc}", flush=True)
                        time.sleep(15)
                        break
                try:
                    browser.close()
                except Exception:
                    pass
        except Exception as exc:
            print(f"Session error (retry in 30s): {exc}", flush=True)
            time.sleep(30)


def run(
    max_jobs: int = 999,
    *,
    forever: bool = False,
    search_url: str | None = None,
    force_job_id: str | None = None,
) -> list[dict]:
    if forever:
        run_forever(max_jobs, search_url=search_url)
        return []
    results: list[dict] = []
    with sync_playwright() as p:
        browser = connect_cdp(p)
        page = get_linkedin_page(browser, search_url=search_url)
        run_round(page, results, max_jobs, search_url=search_url, force_job_id=force_job_id)
        browser.close()
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("max_jobs", nargs="?", type=int, default=999)
    parser.add_argument("--job-id", help="Apply to single job ID")
    parser.add_argument("--company", default="")
    parser.add_argument("--title", default="")
    parser.add_argument("--slug", default="")
    parser.add_argument("--forever", action="store_true", help="Loop until no new submissions for 3 rounds")
    parser.add_argument(
        "--search-url",
        default=os.environ.get("AEM_SEARCH_URL", ""),
        help="LinkedIn search-results URL (also AEM_SEARCH_URL env)",
    )
    parser.add_argument(
        "--force-job-id",
        help="Apply to this job ID even if Viewed or already in spreadsheet",
    )
    parser.add_argument(
        "--clear-ea-limit",
        action="store_true",
        help="Clear persisted daily Easy Apply limit flag",
    )
    args = parser.parse_args()
    if args.clear_ea_limit:
        clear_easy_apply_limit()
        print("Cleared Easy Apply limit flag")
        if not args.forever and args.max_jobs == 999 and not args.job_id:
            sys.exit(0)
    search_url = args.search_url or None
    if args.job_id:
        with sync_playwright() as p:
            browser = connect_cdp(p)
            page = browser.contexts[0].pages[0]
            page.goto(f"https://www.linkedin.com/jobs/view/{args.job_id}/", wait_until="domcontentloaded")
            page.wait_for_timeout(3000)
            body = page.locator("body").inner_text()
            company = args.company or "Company"
            title = args.title or "AEM Developer"
            ok, gm = job_eligible(body, company)
            if not ok:
                print("not_eligible"); sys.exit(1)
            slug = args.slug or slugify(company, title)
            status = apply_easy(page, args.job_id, company, title, slug, body, gm)
            print(status)
            browser.close()
        sys.exit(0 if status == "submitted" else 1)
    results = run(
        args.max_jobs,
        forever=args.forever,
        search_url=search_url,
        force_job_id=args.force_job_id or None,
    )
    submitted = [r for r in results if r["status"] == "submitted"]
    print(f"\nDone: {len(submitted)} submitted / {len(results)} attempted")


if __name__ == "__main__":
    main()
