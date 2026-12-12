#!/usr/bin/env bash
# Deploy one commit on the VM (run as the app user):
#
#   sudo -u jobify bash /opt/jobify/infra/gcp/deploy.sh [git-ref]     # default: origin/main
#
# CI calls this through the forced-command key (infra/gcp/ci_deploy.sh) with the exact commit
# SHA that passed CI. Order: code -> backend deps -> frontend build -> migrations -> settings
# check -> PM2 reload -> /readyz. Until the reload, the old processes keep serving.
#
# Rollback: the deployed SHAs are recorded in $APP_DIR/.deploy/{current,previous}. If any step
# fails (or /readyz never turns ready), the script redeploys the previous SHA automatically.
# Migrations are NOT reversed: keep them backward compatible (expand -> deploy -> contract),
# so the previous release can run against the newer schema.
set -euo pipefail

APP_DIR="${JOBIFY_DIR:-/opt/jobify}"
# api (default) = nginx + API + worker + beat; worker = worker + beat only (API runs on Vercel).
ROLE="${JOBIFY_ROLE:-$(cat /etc/jobify-role 2>/dev/null || echo api)}"
export JOBIFY_ROLE="$ROLE"   # read by infra/gcp/ecosystem.config.js
REF="${1:-origin/main}"
STATE="$APP_DIR/.deploy"
ROLLING_BACK="${JOBIFY_ROLLING_BACK:-0}"
cd "$APP_DIR"
mkdir -p "$STATE"

[ -f .env ] || { echo "missing $APP_DIR/.env (copy .env.production.example)"; exit 1; }

# One deploy at a time on this machine (CI also serialises, this covers manual runs).
exec 9>"$STATE/lock"
flock -n 9 || { echo "!! another deploy is running"; exit 1; }

PREV="$(cat "$STATE/current" 2>/dev/null || git rev-parse HEAD)"

rollback() {
  local code=$?
  trap - ERR
  if [ "$ROLLING_BACK" = "1" ] || [ -z "$PREV" ] || [ "$PREV" = "${TARGET:-}" ]; then
    echo "!! deploy failed (exit $code); no rollback target"; exit "$code"
  fi
  echo "!! deploy of ${TARGET:-$REF} failed (exit $code): rolling back to $PREV"
  flock -u 9
  JOBIFY_ROLLING_BACK=1 bash "$APP_DIR/infra/gcp/deploy.sh" "$PREV" || echo "!! ROLLBACK FAILED: fix by hand (pm2 logs)"
  exit "$code"
}
trap rollback ERR

echo "== code: $REF"
git fetch --prune origin
TARGET="$(git rev-parse --verify "$REF^{commit}")"
git checkout --force --detach "$TARGET"
echo "   $PREV -> $TARGET"

echo "== backend dependencies"
[ -d .venv ] || python3.12 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements.txt

.venv/bin/python -c 'from src.core.config import settings; print(int(settings.apply_browser_enabled))' > "$STATE/apply-enabled"
if grep -qx 1 "$STATE/apply-enabled"; then
  echo "== application browser"
  .venv/bin/pip install --quiet "$(grep '^playwright==' requirements-scrapers.txt | cut -d' ' -f1)"
  .venv/bin/python -m playwright install chromium
  .venv/bin/python - <<'PYTHON'
from playwright.sync_api import sync_playwright

with sync_playwright() as runner:
    browser = runner.chromium.launch()
    browser.close()
PYTHON
fi

if [ "$ROLE" = "api" ]; then
  echo "== frontend build (VITE_* values are baked in at build time)"
  set -a; [ -f jobify/.env.production ] && . jobify/.env.production; set +a
  ( cd jobify && npm ci --no-audit --no-fund && npm run build )
fi

echo "== database migrations"
.venv/bin/alembic upgrade head

if [ "$ROLE" = "api" ]; then
  echo "== production settings check (API refuses to start if unsafe)"
  ENV=production .venv/bin/python -c "import main" >/dev/null
else
  echo "== worker import check (Celery app + task modules; API-only settings not required)"
  ENV=production .venv/bin/python -c "import src.tasks" >/dev/null
fi

echo "== processes"
if pm2 describe jobify-beat >/dev/null 2>&1; then
  pm2 reload infra/gcp/ecosystem.config.js --update-env
else
  pm2 start infra/gcp/ecosystem.config.js
fi
pm2 save

echo "== health"
ready=0
for _ in $(seq 1 30); do
  if [ "$ROLE" = "api" ]; then
    curl -fsS http://127.0.0.1:8000/readyz >/dev/null && { ready=1; break; }
  else
    # Worker role has no HTTP port: healthy = worker and the single beat both online AND stable.
    # "Online for 1s" is not enough: a crash loop restarts every few seconds, so require 15s of
    # uninterrupted uptime (pm_uptime resets on each restart).
    ok="$(pm2 jlist | python3 -c 'import json,sys,time
now=time.time()*1000
p={x["name"]:x["pm2_env"] for x in json.load(sys.stdin)}
ok=all(n in p and p[n]["status"]=="online" and now-p[n]["pm_uptime"]>15000 for n in ("jobify-worker","jobify-beat"))
print(int(ok))')"
    if [ "$ok" = 1 ]; then ready=1; break; fi
  fi
  sleep 2
done
[ "$ready" = 1 ] || { echo "!! not healthy (pm2 logs --lines 100)"; false; }

if [ "$PREV" != "$TARGET" ]; then echo "$PREV" > "$STATE/previous"; fi
echo "$TARGET" > "$STATE/current"
echo "$(date -u +%FT%TZ) $TARGET$([ "$ROLLING_BACK" = 1 ] && echo " (rollback)")" >> "$STATE/history"
pm2 status
echo "deployed $TARGET"
