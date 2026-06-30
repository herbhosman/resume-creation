#!/usr/bin/env bash
# One-command CDP upload for job applications.
#
# Usage:
#   ./cdp_upload.sh resume/job-exports/onestream-software-engineer-i/resume-ats.pdf \
#       "Upload Resume" \
#       "https://recruiting.ultipro.com/.../OpportunityApply?opportunityId=..."
#
# Optional 4th arg: credentials file (email + password lines)
# Optional 5th arg: button index when multiple buttons match (default 0)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FILE="${1:?file path required}"
BUTTON="${2:?button label required}"
APPLY_URL="${3:-}"
CREDS="${4:-}"
INDEX="${5:-0}"

ARGS=(
  upload
  --button "${BUTTON}"
  --button-index "${INDEX}"
  --file "${FILE}"
)

if [[ -n "${APPLY_URL}" ]]; then
  ARGS+=(--apply-url "${APPLY_URL}")
else
  ARGS+=(--page-url "ultipro.com")
fi

if [[ -n "${CREDS}" ]]; then
  ARGS+=(--password-file "${CREDS}")
fi

bash "${SCRIPT_DIR}/launch_chrome_cdp.sh"
"${SCRIPT_DIR}/.venv/bin/python" "${SCRIPT_DIR}/job_browser.py" "${ARGS[@]}"
