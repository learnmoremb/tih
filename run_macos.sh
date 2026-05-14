#!/usr/bin/env bash
# FIM Monitor — macOS run script
# Usage: bash run_macos.sh
set -euo pipefail

PROJ="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJ"

VENV="$PROJ/venv/bin"
DJANGO_SETTINGS_MODULE="fim_monitor.settings"
export DJANGO_SETTINGS_MODULE

LOG_DIR="$PROJ/logs"
mkdir -p "$LOG_DIR"

# ── helpers ──────────────────────────────────────────────────────────────────
green()  { printf '\033[0;32m%s\033[0m\n' "$*"; }
yellow() { printf '\033[0;33m%s\033[0m\n' "$*"; }
red()    { printf '\033[0;31m%s\033[0m\n' "$*"; }

CELERY_WORKER_PID=0
CELERY_BEAT_PID=0

cleanup() {
  yellow "\n[FIM] Shutting down background processes..."
  [[ $CELERY_WORKER_PID -gt 0 ]] && kill "$CELERY_WORKER_PID" 2>/dev/null || true
  [[ $CELERY_BEAT_PID   -gt 0 ]] && kill "$CELERY_BEAT_PID"   2>/dev/null || true
  wait 2>/dev/null || true
  green "[FIM] All processes stopped."
}
trap cleanup EXIT INT TERM

# ── .env ─────────────────────────────────────────────────────────────────────
if [[ ! -f "$PROJ/.env" ]]; then
  cat > "$PROJ/.env" <<'ENV'
SECRET_KEY=dev-secret-key-change-in-production
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
REDIS_URL=redis://127.0.0.1:6379
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
DEFAULT_FROM_EMAIL=fim-monitor@localhost
ALERT_RECIPIENTS=
FIM_WATCHED_PATHS=/Users/dev_cs/Documents/pr
FIM_SCAN_INTERVAL_SECONDS=300
ENV
  yellow "[FIM] Created .env with defaults (console email backend — no SMTP needed)."
fi

# Load .env into environment
set -o allexport
# shellcheck source=/dev/null
source "$PROJ/.env"
set +o allexport

# ── Redis check ───────────────────────────────────────────────────────────────
green "[FIM] Checking Redis..."
if ! redis-cli ping &>/dev/null; then
  yellow "[FIM] Redis not responding — starting it..."
  brew services start redis
  sleep 2
  if ! redis-cli ping &>/dev/null; then
    red "[FIM] ERROR: Redis failed to start. Install via: brew install redis"
    exit 1
  fi
fi
green "[FIM] Redis OK"

# ── Migrations ────────────────────────────────────────────────────────────────
green "[FIM] Running migrations..."
"$VENV/python" manage.py migrate --run-syncdb --verbosity 0

# ── Superuser + path sync + periodic tasks ───────────────────────────────────
green "[FIM] Running startup setup..."
"$VENV/python" fim_setup.py

# ── Flush stale Celery task queue ────────────────────────────────────────────
green "[FIM] Flushing stale task queue..."
redis-cli DEL celery &>/dev/null || true

# ── Celery worker ─────────────────────────────────────────────────────────────
green "[FIM] Starting Celery worker..."
"$VENV/celery" -A fim_monitor worker \
  --loglevel=info \
  --logfile="$LOG_DIR/celery_worker.log" \
  --concurrency=1 \
  &
CELERY_WORKER_PID=$!
green "[FIM] Celery worker PID=$CELERY_WORKER_PID"

# ── Celery beat ───────────────────────────────────────────────────────────────
green "[FIM] Starting Celery beat..."
"$VENV/celery" -A fim_monitor beat \
  --loglevel=info \
  --logfile="$LOG_DIR/celery_beat.log" \
  --scheduler django_celery_beat.schedulers:DatabaseScheduler \
  &
CELERY_BEAT_PID=$!
green "[FIM] Celery beat PID=$CELERY_BEAT_PID"

sleep 1

# ── Server ────────────────────────────────────────────────────────────────────
green ""
green "============================================="
green "  FIM Monitor running at http://localhost:8000"
green "  Login: admin / admin123"
green "  API:   http://localhost:8000/api/"
green "  Logs:  $LOG_DIR/"
green "  Press Ctrl+C to stop all services."
green "============================================="
green ""

# Enable file watcher only in the server process, not in management commands
export FIM_START_WATCHER=1

# Daphne serves both HTTP and WebSocket (Django Channels)
"$VENV/daphne" -b 127.0.0.1 -p 8000 fim_monitor.asgi:application
