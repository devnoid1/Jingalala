#!/usr/bin/env bash
# Stage the FastAPI backend for the `jobify-api` Vercel project into a directory OUTSIDE the repository.
# The same bundle as deploy.ps1 -StageOnly (tests/test_vercel_auto_deploy.py keeps the two in step), for Linux CI.
# Staging outside the repo matters: a bundle with no git history carries no commit author, so Vercel's Hobby plan does not
# block it as "not the account owner" the way it blocks Git-triggered deploys of commits merged by a collaborator.
set -euo pipefail

dest="${1:?usage: stage.sh <destination directory outside the repo>}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
here="$root/infra/vercel-api"

rm -rf "$dest"
mkdir -p "$dest/src" "$dest/config"
# Backend code, without caches or bytecode.
tar -C "$root/src" --exclude='__pycache__' --exclude='.pytest_cache' --exclude='*.pyc' -cf - . | tar -C "$dest/src" -xf -
# Staged as jobify_app.py, not main.py: Vercel would auto-detect a root main.py and bypass index.py.
cp "$root/main.py" "$dest/jobify_app.py"
cp "$root/requirements.txt" "$dest/"
# Non-personal config only: example templates and the shared query list. Never profile*.yml or target_companies.yml.
for f in profile.example.yml target_companies.example.yml boolean_queries.yml; do
  cp "$root/config/$f" "$dest/config/"
done
cp "$here/index.py" "$here/vercel.json" "$dest/"
printf '3.12\n' > "$dest/.python-version"
echo "Staged backend bundle: $dest"
