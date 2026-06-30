"""Load applicant identity, screening defaults, and integration settings from env + config files."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from lib.paths import (
    GOOGLE_CREDENTIALS,
    ensure_config_dir,
    resolve_applicant_profile,
)

# Optional: load .env from repo root without extra dependency
_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def _load_dotenv() -> None:
    if not _ENV_FILE.is_file():
        return
    for line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key, val = key.strip(), val.strip().strip("'\"")
        os.environ.setdefault(key, val)


_load_dotenv()


def env(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


def env_list(key: str, default: str = "") -> list[str]:
    raw = env(key, default)
    if not raw:
        return []
    return [x.strip().lower() for x in raw.split(",") if x.strip()]


@lru_cache(maxsize=1)
def applicant_profile() -> dict:
    path = resolve_applicant_profile()
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    ensure_config_dir()
    example = Path(__file__).resolve().parent.parent / "config" / "applicant-profile.example.json"
    if example.is_file():
        return json.loads(example.read_text(encoding="utf-8"))
    return {}


def basics() -> dict:
    return applicant_profile().get("basics", {})


def address() -> dict:
    return applicant_profile().get("address", {})


def screening() -> dict:
    return applicant_profile().get("screening", {})


def eeo() -> dict:
    return applicant_profile().get("eeo", {})


# Identity (env overrides profile file)
APPLICANT_NAME = env("APPLICANT_NAME") or basics().get("name", "Jane Applicant")
APPLICANT_FIRST_NAME = env("APPLICANT_FIRST_NAME") or APPLICANT_NAME.split()[0]
APPLICANT_PREFERRED_NAME = env("APPLICANT_PREFERRED_NAME") or APPLICANT_FIRST_NAME
APPLICANT_LAST_NAME = env("APPLICANT_LAST_NAME") or (
    APPLICANT_NAME.split()[-1] if len(APPLICANT_NAME.split()) > 1 else "Applicant"
)
APPLICANT_EMAIL = env("APPLICANT_EMAIL") or basics().get("email", "you@example.com")
APPLICANT_PHONE = env("APPLICANT_PHONE") or basics().get("phone", "5555550100")
APPLICANT_PHONE_DIGITS = "".join(c for c in APPLICANT_PHONE if c.isdigit())
APPLICANT_LINKEDIN = env("APPLICANT_LINKEDIN_URL") or basics().get(
    "linkedin", "https://www.linkedin.com/in/your-handle"
)
APPLICANT_CITY = env("APPLICANT_CITY") or address().get("city", "Your City")
APPLICANT_STATE = env("APPLICANT_STATE") or address().get("state", "CA")
APPLICANT_ZIP = env("APPLICANT_ZIP") or address().get("zip", "00000")
APPLICANT_ADDRESS_LINE1 = env("APPLICANT_ADDRESS_LINE1") or address().get("line1", "123 Main St")
APPLICANT_COUNTRY = env("APPLICANT_COUNTRY") or address().get("country", "United States")

SALARY_EXPECTATION = env("SALARY_EXPECTATION") or applicant_profile().get("salary_expectation", "120000")
START_DATE = env("START_DATE") or applicant_profile().get("start_date", "2026-07-01")

# Integrations
JOBS_SPREADSHEET_ID = env("JOBS_SPREADSHEET_ID")
GOOGLE_SERVICE_ACCOUNT_PATH = Path(
    env("GOOGLE_SERVICE_ACCOUNT_PATH") or str(GOOGLE_CREDENTIALS)
)
CDP_URL = env("CDP_URL", "http://127.0.0.1:9222")
CHROME_JOB_PROFILE = env("CHROME_JOB_PROFILE", str(Path.home() / ".cursor-job-chrome-profile"))

# LinkedIn search defaults
AEM_SEARCH_URL = env(
    "AEM_SEARCH_URL",
    "https://www.linkedin.com/jobs/search/?keywords=aem%20developer&location=United%20States&f_WT=2",
)

SKIP_COMPANIES = env_list(
    "SKIP_COMPANIES",
    "adobe,netflix,trade desk,the trade desk,frontdoor,tata consultancy services,tcs",
)

# ATS portal passwords (never commit real values)
WORKDAY_PASSWORD = env("WORKDAY_PASSWORD")


def cover_letter_header() -> str:
    return env("COVER_LETTER_HEADER") or (
        f"{APPLICANT_NAME}\n"
        f"{APPLICANT_CITY}, {APPLICANT_STATE} • {APPLICANT_PHONE} • {APPLICANT_EMAIL} • "
        f"{APPLICANT_LINKEDIN.replace('https://www.', '').replace('http://www.', '')}"
    )


def addr(key: str) -> str:
    mapping = {
        "line1": APPLICANT_ADDRESS_LINE1,
        "city": APPLICANT_CITY,
        "state": APPLICANT_STATE,
        "zip": APPLICANT_ZIP,
        "country": APPLICANT_COUNTRY,
    }
    return mapping.get(key, "")
