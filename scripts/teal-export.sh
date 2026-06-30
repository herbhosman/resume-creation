#!/usr/bin/env bash
# Build Teal-style Resume.pdf + Cover Letter.pdf for a job export folder.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PYTHON="${ROOT}/.venv/bin/python"
GEN="${ROOT}/resume/generators"
SLUG=""
COMPARE=0
REF=""

usage() {
  echo "Usage: $0 <job-slug> [--compare] [--ref PATH]"
  exit "${1:-0}"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help) usage 0 ;;
    --compare) COMPARE=1; shift ;;
    --ref) REF="${2:?--ref requires a path}"; shift 2 ;;
    -*) echo "Unknown option: $1" >&2; usage 1 ;;
    *)
      if [[ -z "$SLUG" ]]; then SLUG="$1"; else echo "Unexpected argument: $1" >&2; usage 1; fi
      shift
      ;;
  esac
done

[[ -n "$SLUG" ]] || usage 1

if [[ ! -x "$PYTHON" ]]; then
  echo "Missing venv. Run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

if [[ -d "${ROOT}/resume/exports/${SLUG}" ]]; then
  DIR="${ROOT}/resume/exports/${SLUG}"
elif [[ -d "${ROOT}/resume/job-exports/${SLUG}" ]]; then
  DIR="${ROOT}/resume/job-exports/${SLUG}"
else
  DIR="${ROOT}/resume/exports/${SLUG}"
fi

JSON="${DIR}/resume.json"
COVER_MD="${DIR}/cover-letter.md"
RESUME_PDF="${DIR}/Resume.pdf"
COVER_PDF="${DIR}/Cover Letter.pdf"

for f in "$JSON" "$COVER_MD"; do
  [[ -f "$f" ]] || { echo "Missing required file: $f" >&2; exit 1; }
done

mkdir -p "$DIR"

echo "==> Resume"
"$PYTHON" "$GEN/generate_teal_pdf.py" --json "$JSON" --out "$RESUME_PDF"

echo "==> Cover letter"
"$PYTHON" "$GEN/generate_teal_cover_pdf.py" --input "$COVER_MD" --out "$COVER_PDF"

if [[ "$COMPARE" -eq 1 && -n "$REF" && -f "$REF" ]]; then
  "$PYTHON" "$GEN/compare_teal_pdf.py" --ref "$REF" --gen "$RESUME_PDF" || true
fi

echo ""
echo "Done:"
echo "  $RESUME_PDF"
echo "  $COVER_PDF"
