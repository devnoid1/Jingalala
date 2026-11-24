#!/usr/bin/env bash
# Release from a developer machine: the same steps, in the same order, as the three GitHub workflows
# (CI -> Deploy (worker VM) -> Deploy to Vercel), for when GitHub Actions minutes run out or Actions is down.
#
#   bash scripts/release.sh                 # checks, then worker VM (migrations), then API, then website
#   bash scripts/release.sh --dry-run       # print what would run, change nothing
#   bash scripts/release.sh --skip-checks   # deploy only (when the checks just passed on this exact commit)
#   bash scripts/release.sh --only web      # one target: worker | api | web (still in that order if several)
#
# What it deploys: the tip of origin/main, which must equal your local HEAD with a clean tree, so production always matches
# a pushed commit. Push (or merge your PR) first, then run this.
#
# Needs: git, curl, node/npm, Python with requirements-dev.txt installed (set PYTHON=... to choose it; a venv on old
# FastAPI/httpx versions fails the TestClient tests for reasons unrelated to the code), gcloud signed in to the worker
# project (`gcloud compute ssh jobify-worker` must work), and the Vercel CLI signed in as the team owner (`npx vercel whoami`)
# or VERCEL_TOKEN in the environment.
#
# Order matters: the worker VM's deploy.sh runs `alembic upgrade head` on the production database, so it goes first; the API
# must never run against a schema missing a column it reads. deploy.sh rolls the VM back by itself on failure. A failed API or
# website deploy leaves the previous Vercel deployment serving (Vercel only switches on success).
set -euo pipefail

VM="${JOBIFY_VM:-jobify-worker}"
ZONE="${JOBIFY_ZONE:-asia-south1-a}"
API_URL="${JOBIFY_API_URL:-https://api.jingalala.work}"
WEB_URL="${JOBIFY_WEB_URL:-https://jingalala.work}"
# Identifiers, not credentials (the same ones .github/workflows/deploy-vercel.yml uses).
VERCEL_ORG="team_goqSkXjkcVA9Nl7xK7FG61IM"
VERCEL_API_PROJECT="prj_clmNEE5SWSWdJqaDKBP13tje0KCF"
VERCEL_WEB_PROJECT="prj_HC66lrBoUly8nDt3dAiHbGaHjT6a"
VERCEL_CLI="vercel@66.6.0"

DRY=0; CHECKS=1; ONLY=""
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --skip-checks) CHECKS=0 ;;
    --only) ONLY="${2:?--only needs worker, api or web}"; shift ;;
    -h|--help) sed -n '2,21p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done
wants() { [ -z "$ONLY" ] || [[ ",$ONLY," == *",$1,"* ]]; }
run() { echo "+ $*"; [ "$DRY" = 1 ] || "$@"; }
step() { printf '\n== %s\n' "$*"; }

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
PY="${PYTHON:-python}"

step "commit"
git fetch --quiet origin main --tags
sha="$(git rev-parse origin/main)"
[ "$(git rev-parse HEAD)" = "$sha" ] || { echo "!! HEAD is not origin/main ($sha). Check out and pull main first." >&2; exit 1; }
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "!! uncommitted changes to tracked files: commit or stash them" >&2; exit 1; }
echo "   releasing ${sha:0:7}: $(git log -1 --format=%s "$sha")"

if [ "$CHECKS" = 1 ]; then
  step "checks (what backend-ci.yml runs, minus Docker and the PostgreSQL job)"
  run "$PY" -m ruff check src main.py scripts --select E9,F63,F7,F82
  run "$PY" -m ruff check src/jobify src/job_sources src/api/deps.py src/api/contract.py src/api/hardening.py
  heads="$("$PY" -m alembic heads 2>/dev/null | grep -c '(head)' || true)"
  [ "$heads" = 1 ] || { echo "!! expected one Alembic head, found $heads" >&2; exit 1; }
  echo "   one Alembic head"
  # Two pytest runs, as CI has separate steps: when these lists share one process some tests leak settings into later
  # ones (an inbox SMTP test and the full-app route snapshot failed only when combined; each passes on its own).
  # 1) the release gate, the same list as CI
  run "$PY" -m pytest -q -p no:cacheprovider -W ignore \
    tests/test_jobify_phase1.py tests/test_jobify_phase2.py tests/test_jobify_phase3.py \
    tests/test_jobify_phase4.py tests/test_jobify_phase5.py tests/test_jobify_phase6.py \
    tests/test_jobify_inbox.py tests/test_chat_providers.py \
    tests/test_job_sources.py tests/test_job_sources_adapters.py tests/test_provider_endpoints.py \
    tests/test_groundwork_contract_auth.py tests/test_multi_tenant_auth_and_credits.py tests/test_tenant_isolation.py \
    tests/test_catalog_refresh.py tests/test_production_hardening.py \
    tests/test_models.py tests/test_database.py tests/test_database_schema.py
  # 2) every Network test + the architecture and customer-app guards
  run "$PY" -m pytest -q -p no:cacheprovider -W ignore \
    tests/test_network_*.py tests/test_architecture.py tests/test_customer_app.py tests/test_release_script.py
  (cd jobify && run npm run check)
fi

ssh_vm() { gcloud compute ssh "$VM" --zone "$ZONE" --quiet --command "$1"; }

if wants worker; then
  step "worker VM: code, dependencies, migrations, reload (rolls back by itself on failure)"
  run ssh_vm "sudo -u jobify bash /opt/jobify/infra/gcp/deploy.sh $sha"
  if [ "$DRY" = 0 ]; then
    now="$(ssh_vm "cat /opt/jobify/.deploy/current" | tr -d '\r' | tail -1)"
    [ "$now" = "$sha" ] || { echo "!! the VM reports $now, not $sha (it rolled back: read its output above)" >&2; exit 1; }
    echo "   VM is on ${sha:0:7}"
  fi
fi

vercel_deploy() {   # <staged dir> <project id>
  mkdir -p "$1/.vercel"
  printf '{"orgId":"%s","projectId":"%s"}\n' "$VERCEL_ORG" "$2" > "$1/.vercel/project.json"
  local tok=(); [ -n "${VERCEL_TOKEN:-}" ] && tok=(--token "$VERCEL_TOKEN")
  for attempt in 1 2 3; do
    (cd "$1" && npx --yes "$VERCEL_CLI" deploy --prod --yes "${tok[@]}") && return 0
    echo "   Vercel deploy attempt $attempt failed; retrying"; sleep 15
  done
  return 1
}
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT

if wants api; then
  step "API (jobify-api on Vercel)"
  # Staged outside the repo with no git history, as the workflow does (Hobby plan blocks deploys of others' commits).
  run bash infra/vercel-api/stage.sh "$tmp/api"
  [ "$DRY" = 1 ] || vercel_deploy "$tmp/api" "$VERCEL_API_PROJECT"
  run curl --fail --silent --show-error --retry 10 --retry-delay 6 --retry-all-errors "$API_URL/readyz"
  echo
fi

if wants web; then
  step "website (jingalala on Vercel)"
  mkdir -p "$tmp/web"
  run sh -c "git archive '$sha' | tar -x -C '$tmp/web'"
  [ "$DRY" = 1 ] || vercel_deploy "$tmp/web" "$VERCEL_WEB_PROJECT"
  run curl --fail --silent --show-error --output /dev/null --retry 5 --retry-delay 6 --retry-all-errors "$WEB_URL/"
fi

if [ -z "$ONLY" ] && [ "$DRY" = 0 ]; then
  tag="prod-$(date -u +%Y%m%d-%H%M)-${sha:0:7}"
  git tag "$tag" "$sha" && git push --quiet origin "$tag" && echo "   tagged $tag"
fi
step "done: ${sha:0:7} is live (worker VM, API, website as selected)"
