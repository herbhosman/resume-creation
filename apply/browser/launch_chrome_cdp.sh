#!/usr/bin/env bash
# Launch Chrome with remote debugging for Playwright job-application automation.
# Uses a dedicated profile so it does not interfere with your daily Chrome.

set -euo pipefail

PORT="${CDP_PORT:-9222}"
PROFILE_DIR="${CHROME_JOB_PROFILE:-$HOME/.cursor-job-chrome-profile}"
CDP_URL="http://127.0.0.1:${PORT}"

if curl -sf "${CDP_URL}/json/version" >/dev/null 2>&1; then
  echo "Chrome CDP already running at ${CDP_URL}"
  exit 0
fi

CHROME_APP="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
if [[ ! -x "${CHROME_APP}" ]]; then
  echo "Google Chrome not found at ${CHROME_APP}" >&2
  exit 1
fi

mkdir -p "${PROFILE_DIR}"

echo "Starting Chrome with CDP on port ${PORT}"
echo "Profile: ${PROFILE_DIR}"
echo "Focus: background launch on macOS (set JOB_BROWSER_STEAL_FOCUS=1 to activate during automation)"

if [[ "$(uname -s)" == "Darwin" ]]; then
  OPEN_FLAGS=(-na "Google Chrome")
  if [[ "${JOB_BROWSER_STEAL_FOCUS:-0}" != "1" ]]; then
    OPEN_FLAGS=(-g -na "Google Chrome")
  fi
  nohup open "${OPEN_FLAGS[@]}" --args \
    "--remote-debugging-port=${PORT}" \
    "--user-data-dir=${PROFILE_DIR}" \
    --no-first-run \
    --no-default-browser-check \
    >/dev/null 2>&1 &
else
  nohup "${CHROME_APP}" \
    --remote-debugging-port="${PORT}" \
    --user-data-dir="${PROFILE_DIR}" \
    --no-first-run \
    --no-default-browser-check \
    >/dev/null 2>&1 &
fi

for _ in $(seq 1 30); do
  if curl -sf "${CDP_URL}/json/version" >/dev/null 2>&1; then
    echo "Ready: ${CDP_URL}"
    exit 0
  fi
  sleep 0.5
done

echo "Chrome did not expose CDP on ${CDP_URL} within 15s" >&2
exit 1
