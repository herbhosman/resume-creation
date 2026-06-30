#!/usr/bin/env bash
# Daemon: visible job Chrome + self-healing AEM Easy Apply loop.
# Usage: ./scripts/run-aem-forever.sh {start|stop|status|restart|run|install|uninstall}
set -o pipefail
trap '' HUP

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PIDFILE="${AEM_FOREVER_PIDFILE:-/tmp/aem-forever-runner.pid}"
LOG="${AEM_FOREVER_LOG:-/tmp/aem-forever.log}"
CDP_URL="${CDP_URL:-http://127.0.0.1:9222}"
PLIST_LABEL="${AEM_PLIST_LABEL:-com.local.aem-apply}"
PLIST_SRC="$ROOT/deploy/aem-apply.plist.example"
PLIST_DST="$HOME/Library/LaunchAgents/${PLIST_LABEL}.plist"

ensure_chrome() {
  if curl -sf "${CDP_URL}/json/version" >/dev/null 2>&1; then
    return 0
  fi
  echo "$(date): CDP down — launching Chrome" >> "$LOG"
  export JOB_BROWSER_STEAL_FOCUS=1
  bash "$ROOT/apply/browser/launch_chrome_cdp.sh" >> "$LOG" 2>&1 || true
  for _ in $(seq 1 20); do
    curl -sf "${CDP_URL}/json/version" >/dev/null 2>&1 && return 0
    sleep 1
  done
  echo "$(date): Chrome CDP failed to start" >> "$LOG"
  return 1
}

worker_loop() {
  echo "AEM forever worker started $(date)" >> "$LOG"
  while true; do
    ensure_chrome || { sleep 30; continue; }
    osascript -e 'tell application "Google Chrome" to activate' 2>/dev/null || true
    echo "--- $(date) ---" >> "$LOG"
    PY_ARGS=(999 --forever)
    if [[ -n "${AEM_SEARCH_URL:-}" ]]; then
      PY_ARGS+=(--search-url "$AEM_SEARCH_URL")
    fi
    "$ROOT/.venv/bin/python" -u "$ROOT/apply/linkedin/linkedin_aem_apply.py" "${PY_ARGS[@]}" >> "$LOG" 2>&1 || true
    echo "$(date): Python exited; restarting in 15s..." >> "$LOG"
    sleep 15
  done
}

is_running() {
  [[ -f "$PIDFILE" ]] || return 1
  local pid
  pid="$(cat "$PIDFILE" 2>/dev/null)" || return 1
  [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null
}

start_daemon() {
  if is_running; then
    echo "Already running (PID $(cat "$PIDFILE"))"
    return 0
  fi
  export JOB_BROWSER_STEAL_FOCUS=1
  bash "$ROOT/apply/browser/launch_chrome_cdp.sh" >/dev/null 2>&1 || true
  nohup "$0" run >> "${LOG%.log}-runner.log" 2>&1 &
  echo $! > "$PIDFILE"
  disown 2>/dev/null || true
  sleep 2
  if is_running; then
    echo "Started AEM forever daemon (PID $(cat "$PIDFILE"))"
    echo "Log: $LOG"
  else
    echo "Failed to start — check ${LOG%.log}-runner.log"
    return 1
  fi
}

stop_daemon() {
  if ! is_running; then
    rm -f "$PIDFILE"
    echo "Not running"
    return 0
  fi
  local pid
  pid="$(cat "$PIDFILE")"
  pkill -P "$pid" 2>/dev/null || true
  kill "$pid" 2>/dev/null || true
  sleep 2
  kill -9 "$pid" 2>/dev/null || true
  rm -f "$PIDFILE"
  echo "Stopped"
}

status_daemon() {
  if launchctl list 2>/dev/null | grep -q "$PLIST_LABEL"; then
    echo "LaunchAgent installed ($PLIST_LABEL)"
    launchctl list "$PLIST_LABEL" 2>/dev/null || true
    tail -5 "$LOG" 2>/dev/null || true
    return 0
  fi
  if is_running; then
    echo "Running (PID $(cat "$PIDFILE"))"
    tail -5 "$LOG" 2>/dev/null || true
  else
    echo "Not running"
    rm -f "$PIDFILE"
    return 1
  fi
}

install_launchagent() {
  if [[ ! -f "$PLIST_SRC" ]]; then
    echo "Missing $PLIST_SRC" >&2
    exit 1
  fi
  mkdir -p "$HOME/Library/LaunchAgents"
  sed "s|__REPO_ROOT__|${ROOT}|g" "$PLIST_SRC" > "$PLIST_DST"
  launchctl bootout "gui/$(id -u)/$PLIST_LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST_DST"
  launchctl enable "gui/$(id -u)/$PLIST_LABEL" 2>/dev/null || true
  echo "Installed LaunchAgent ($PLIST_LABEL)"
  echo "Log: $LOG"
}

uninstall_launchagent() {
  launchctl bootout "gui/$(id -u)/$PLIST_LABEL" 2>/dev/null || true
  rm -f "$PLIST_DST"
  stop_daemon
  echo "LaunchAgent removed"
}

cmd="${1:-start}"
case "$cmd" in
  start) start_daemon ;;
  stop) stop_daemon ;;
  restart) stop_daemon; start_daemon ;;
  status) status_daemon ;;
  run) worker_loop ;;
  install) install_launchagent ;;
  uninstall) uninstall_launchagent ;;
  *) echo "Usage: $0 {start|stop|status|restart|run|install|uninstall}"; exit 1 ;;
esac
