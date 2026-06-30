#!/usr/bin/env python3
"""Append job application rows to the Jobs Google Sheet.

Columns: Date, Timestamp, Title, Link, Outcome, Applied, FT/PT, Remote, Notes

Setup:
  1. Copy config/google-service-account.example.json → config/google-service-account.json
  2. Set JOBS_SPREADSHEET_ID in .env
  3. Share the spreadsheet with the service account email (Editor)

Examples:
  python apply/tracking/job_tracker.py test
  python apply/tracking/job_tracker.py log \\
      --title "AEM Developer | Example Co" \\
      --link "https://www.linkedin.com/jobs/view/1234567890/" \\
      --outcome Submitted --notes "Easy Apply"
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.config import JOBS_SPREADSHEET_ID  # noqa: E402
from lib.sheets import sheets_service  # noqa: E402

JOBS_TAB = "Jobs"

COLUMNS = (
    "Date",
    "Timestamp",
    "Title",
    "Link",
    "Outcome",
    "Applied",
    "Full time/Part time",
    "Remote",
    "Notes",
)


def append_job_row(
    *,
    title: str,
    link: str = "",
    outcome: str = "",
    applied: str = "Yes",
    employment: str = "FT",
    remote: str = "Yes",
    notes: str = "",
    applied_date: str | None = None,
    timestamp: str | None = None,
) -> int:
    if not JOBS_SPREADSHEET_ID:
        raise SystemExit("Set JOBS_SPREADSHEET_ID in .env to log applications.")
    now = datetime.now()
    row = [
        applied_date or date.today().isoformat(),
        timestamp or now.strftime("%H:%M:%S"),
        title,
        link,
        outcome,
        applied,
        employment,
        remote,
        notes,
    ]
    service = sheets_service()
    result = (
        service.spreadsheets()
        .values()
        .append(
            spreadsheetId=JOBS_SPREADSHEET_ID,
            range=f"'{JOBS_TAB}'!A:I",
            valueInputOption="USER_ENTERED",
            insertDataOption="INSERT_ROWS",
            body={"values": [row]},
        )
        .execute()
    )
    updated = result.get("updates", {})
    row_num = int(updated.get("updatedRange", "A0").split("!A")[-1].split(":")[0])
    return row_num


def cmd_test(_: argparse.Namespace) -> None:
    row = append_job_row(
        title="TEST: Job tracker integration",
        link="https://example.com/jobs/test",
        outcome="Test row — safe to delete",
        applied="No",
        notes=f"Written by job_tracker.py on {date.today().isoformat()}",
    )
    print(f"Appended test row at Jobs!A{row}")


def cmd_log(args: argparse.Namespace) -> None:
    row = append_job_row(
        title=args.title,
        link=args.link or "",
        outcome=args.outcome or "",
        applied=args.applied,
        employment=args.employment,
        remote=args.remote,
        notes=args.notes or "",
        applied_date=args.applied_date,
        timestamp=args.timestamp,
    )
    print(f"Logged job at Jobs!A{row}: {args.title}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Log job applications to Google Sheets Jobs tab")
    sub = p.add_subparsers(dest="command", required=True)

    test = sub.add_parser("test", help="Append a single test row")
    test.set_defaults(func=cmd_test)

    log = sub.add_parser("log", help="Append a job application row")
    log.add_argument("--title", required=True)
    log.add_argument("--link", default="")
    log.add_argument("--outcome", default="")
    log.add_argument("--applied", default="Yes", choices=["Yes", "No"])
    log.add_argument("--employment", default="FT", choices=["FT", "PT"])
    log.add_argument("--remote", default="Yes", choices=["Yes", "No"])
    log.add_argument("--notes", default="")
    log.add_argument("--date", dest="applied_date", default=None)
    log.add_argument("--timestamp", default=None)
    log.set_defaults(func=cmd_log)

    return p


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
