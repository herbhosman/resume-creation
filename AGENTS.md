# Agent guide — resume-creation

Use this file when an AI agent is asked to run resume generation or job-application automation in this repo.

## Before you act

1. Read `README.md` for layout and env vars.
2. Confirm `.env` and `config/applicant-profile.json` exist (copy from `*.example.*` if missing).
3. Confirm Chrome CDP is up: `curl -sf http://127.0.0.1:9222/json/version`
4. Never commit or log values from `.env`, credentials files, or `resume/exports/`.

## Three subsystems

### 1. Resume creation (`resume/`)

**Goal:** Produce `Resume.pdf` and `Cover Letter.pdf` for a job slug.

```
resume/templates/aem-general/resume.json  → copy/adapt
resume/exports/<company-title-slug>/
  resume.json
  cover-letter.md
  Resume.pdf          (generated)
  Cover Letter.pdf    (generated)
```

**Commands:**
```bash
./scripts/teal-export.sh <slug>
.venv/bin/python resume/generators/generate_teal_pdf.py --json PATH --out PATH
```

**Config:** Contact info comes from `lib/config.py` (env + applicant-profile). Tailor `resume.json` per role; do not hardcode PII in Python.

### 2. Auto apply (`apply/`)

**LinkedIn** (`apply/linkedin/linkedin_aem_apply.py`):
- Connects to job Chrome via CDP (`apply/browser/launch_chrome_cdp.sh`)
- Scans search URL, filters remote AEM roles, Easy Apply or external Apply
- `--force-job-id ID` — apply even if Viewed / in spreadsheet
- `--search-url URL` — use exact LinkedIn search-results URL (preserves filters)

**External ATS** (`apply/ats/external_ats_apply.py`):
- Called after LinkedIn "Apply on company website"
- Detects: Workday, Infor, Greenhouse/Lever, generic
- Fills from `lib/config` + `config/applicant-profile.json`

**ATS-specific scripts:** `workday_apply_*.py`, `ultipro_apply.py`, `paylocity.py` — see `docs/*_PLAYBOOK.md`

### 3. Job tracking (`apply/tracking/job_tracker.py`)

- Appends rows to Google Sheets **Jobs** tab
- Requires `JOBS_SPREADSHEET_ID` + `config/google-service-account.json`
- Dedup in LinkedIn scripts reads column D (Link) for job IDs

## Common agent tasks

| Task | Command |
|------|---------|
| Apply to one LinkedIn job | `.venv/bin/python apply/linkedin/linkedin_aem_apply.py 1 --job-id ID --company Co --title Title` |
| Apply from search list | `.venv/bin/python apply/linkedin/linkedin_aem_apply.py 10 --search-url '...'` |
| Force apply (ignore Viewed) | add `--force-job-id ID` |
| Log application manually | `.venv/bin/python apply/tracking/job_tracker.py log --title "..." --link "..." --outcome Submitted` |
| Start daemon | `./scripts/run-aem-forever.sh install` |
| Stop daemon | `./scripts/run-aem-forever.sh uninstall` |

## Path resolution

Use `lib/paths.py`:
- `resolve_exports_dir()` — `resume/exports/` (falls back to legacy `resume/job-exports/`)
- `resolve_aem_template()` — `resume/templates/aem-general/`
- `resolve_applicant_profile()` — `config/applicant-profile.json`

## Skip / eligibility rules (LinkedIn AEM)

- `SKIP_COMPANIES` env (comma-separated)
- Remote required except General Motors hybrid exception
- Skips jobs already in spreadsheet (by LinkedIn job ID)
- "Viewed" does **not** skip unless `--force-job-id` is absent and list card says **Applied**

## Failure modes

| Symptom | Check |
|---------|-------|
| CDP connect fails | Run `launch_chrome_cdp.sh`; log into LinkedIn |
| Spreadsheet load failed | `JOBS_SPREADSHEET_ID`, service account, sheet shared |
| 0 jobs on search page | LinkedIn layout changed; user must be logged in |
| Easy Apply daily limit | Flag at `/tmp/aem-ea-limit-hit`; use `--clear-ea-limit` or external Apply |

## Do not

- Put real names, emails, phones, or passwords in tracked Python files
- Commit `resume/exports/`, PDFs, or credential files
- Rewrite user's search URL to a different LinkedIn path (use `preserve_search_url`)
