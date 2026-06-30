"""Google Sheets helpers for job tracking."""

from __future__ import annotations

from pathlib import Path

from lib.config import GOOGLE_SERVICE_ACCOUNT_PATH, JOBS_SPREADSHEET_ID


def sheets_service(credentials_path: Path | None = None):
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    path = Path(credentials_path or GOOGLE_SERVICE_ACCOUNT_PATH)
    if not path.is_file():
        raise FileNotFoundError(
            f"Google service account not found: {path}\n"
            "Copy config/google-service-account.example.json and set GOOGLE_SERVICE_ACCOUNT_PATH."
        )
    creds = service_account.Credentials.from_service_account_file(
        str(path),
        scopes=["https://www.googleapis.com/auth/spreadsheets"],
    )
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def spreadsheet_configured() -> bool:
    return bool(JOBS_SPREADSHEET_ID) and Path(GOOGLE_SERVICE_ACCOUNT_PATH).is_file()
