# Job Application Toolkit

JSON Resume → tailored PDFs, LinkedIn Easy Apply automation, and company-site ATS form filling — built for agents and humans who want repeatable, configurable job search workflows.

## What this repo does

| Area | Purpose |
|------|---------|
| **Resume** (`resume/`) | JSON Resume source, per-job exports, Teal-style PDF generation |
| **Apply** (`apply/`) | LinkedIn Easy Apply, external ATS (Workday, Infor, UltiPro, Paylocity) |
| **Tracking** (`apply/tracking/`) | Optional Google Sheets log of applications |
| **Browser** (`apply/browser/`) | Chrome CDP profile for Playwright automation |
| **Ops** (`scripts/`, `deploy/`) | Daemon wrapper, LaunchAgent example, PDF export scripts |

## Quick start

```bash
cd resume-creation
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium

cp .env.example .env
cp config/applicant-profile.example.json config/applicant-profile.json
cp resume/source/resume.example.json resume/source/resume.json
# Edit .env and config files with your details (never commit these)
```

### Generate PDFs for a job folder

```bash
# Create resume/exports/my-company-role/ with resume.json + cover-letter.md
./scripts/teal-export.sh my-company-role
```

### LinkedIn AEM apply (one shot)

```bash
./apply/browser/launch_chrome_cdp.sh
# Log into LinkedIn in the job Chrome window first

.venv/bin/python apply/linkedin/linkedin_aem_apply.py 5 \
  --search-url 'https://www.linkedin.com/jobs/search/?keywords=aem%20developer&f_WT=2'
```

### Daemon (macOS)

```bash
./scripts/run-aem-forever.sh install   # LaunchAgent
./scripts/run-aem-forever.sh status
./scripts/run-aem-forever.sh stop
```

## Repository layout

```
resume-creation/
├── lib/                    # Shared config + paths (load from .env)
├── config/                 # Your secrets (gitignored) + *.example.json
├── resume/
│   ├── source/             # Canonical resume.json (gitignored)
│   ├── templates/          # aem-general, ultipro template
│   ├── generators/         # PDF scripts
│   └── exports/            # Per-job folders (gitignored)
├── apply/
│   ├── linkedin/           # Easy Apply + external Apply routing
│   ├── ats/                # Workday, Infor, UltiPro, Paylocity
│   ├── browser/            # Chrome CDP helpers
│   └── tracking/           # Google Sheets job_tracker.py
├── scripts/                # teal-export.sh, run-aem-forever.sh
├── docs/                   # ATS playbooks
└── deploy/                 # LaunchAgent plist example
```

## Configuration

All personal data lives in **`.env`** and **`config/applicant-profile.json`** (both gitignored).

| Variable | Purpose |
|----------|---------|
| `APPLICANT_NAME`, `APPLICANT_EMAIL`, `APPLICANT_PHONE` | Identity for forms |
| `APPLICANT_LINKEDIN_URL`, `APPLICANT_ADDRESS_*` | Contact + address |
| `JOBS_SPREADSHEET_ID` | Google Sheets dedup + logging |
| `GOOGLE_SERVICE_ACCOUNT_PATH` | Service account JSON path |
| `AEM_SEARCH_URL` | LinkedIn search URL for daemon |
| `SKIP_COMPANIES` | Comma-separated companies to skip |
| `WORKDAY_PASSWORD` | Optional Workday portal password |
| `CDP_URL`, `CHROME_JOB_PROFILE` | Browser automation |

Per-job ATS credentials: `resume/exports/<slug>/account-credentials.txt` (gitignored).

## Job tracking spreadsheet

1. Create a Google Sheet with tab **Jobs** and columns: Date, Timestamp, Title, Link, Outcome, Applied, FT/PT, Remote, Notes
2. Enable Google Sheets API; create a service account key → `config/google-service-account.json`
3. Share the sheet with the service account email (Editor)
4. Set `JOBS_SPREADSHEET_ID` in `.env`

Dedup key: **LinkedIn job ID** from the Link column (`/jobs/view/1234567890/`).

## Security

- Never commit `.env`, `config/applicant-profile.json`, service account keys, `account-credentials.txt`, or `resume/exports/`
- Review `git diff` before pushing a public repo
- Use `resume/templates/` and `*.example.*` files as safe references

## Docs

- [Workday playbook](docs/WORKDAY_PLAYBOOK.md)
- [UltiPro playbook](docs/ULTIPRO_PLAYBOOK.md)
- [Paylocity playbook](docs/PAYLOCITY_PLAYBOOK.md)
- [Agent guide](AGENTS.md)

## License

MIT — use at your own risk. Automating job applications may violate some sites' terms of service.
