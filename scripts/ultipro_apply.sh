#!/usr/bin/env bash
# Apply to a UKG UltiPro job using the job export folder.
#
# Usage:
#   ./ultipro_apply.sh resume/job-exports/onestream-software-engineer-i

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
JOB_DIR="${1:?job export folder required}"

bash "${SCRIPT_DIR}/launch_chrome_cdp.sh"
"${SCRIPT_DIR}/.venv/bin/python" "${SCRIPT_DIR}/ultipro_apply.py" --job-dir "${JOB_DIR}"
