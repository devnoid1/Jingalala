"""The automatic Vercel deploy: same API bundle as the manual script, owner-only token, runs after migrations, no secrets."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STAGE_SH = ROOT / "infra" / "vercel-api" / "stage.sh"
DEPLOY_PS1 = ROOT / "infra" / "vercel-api" / "deploy.ps1"
WORKFLOW = ROOT / ".github" / "workflows" / "deploy-vercel.yml"


def _config_files(text: str) -> set[str]:
    return set(re.findall(r"(profile\.example\.yml|target_companies\.example\.yml|boolean_queries\.yml)", text))


def test_the_linux_staging_script_copies_what_the_windows_one_does():
    sh, ps1 = STAGE_SH.read_text(encoding="utf-8"), DEPLOY_PS1.read_text(encoding="utf-8")
    assert _config_files(sh) == _config_files(ps1) == {"profile.example.yml", "target_companies.example.yml", "boolean_queries.yml"}
    for needle in ("jobify_app.py", "requirements.txt", "index.py", "vercel.json", ".python-version", "3.12", "__pycache__"):
        assert needle in sh and needle in ps1, needle


def test_the_staging_script_never_ships_personal_files():
    # Commands only: the script's own comment names the files it must never copy.
    sh = chr(10).join(line for line in STAGE_SH.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#"))
    for forbidden in ("profile.yml", "target_companies.yml", ".env", "data/"):
        assert forbidden not in sh.replace("profile.example.yml", "").replace("target_companies.example.yml", ""), forbidden


@pytest.mark.skipif(os.name == "nt" or shutil.which("bash") is None, reason="runs on Linux CI (Windows resolves bash to WSL)")
def test_the_staging_script_builds_a_bundle_with_no_git_history(tmp_path):
    dest = tmp_path / "api"
    subprocess.run(["bash", str(STAGE_SH), str(dest)], check=True, capture_output=True)
    assert sorted(p.name for p in dest.iterdir()) == [".python-version", "config", "index.py", "jobify_app.py", "requirements.txt", "src", "vercel.json"]
    assert sorted(p.name for p in (dest / "config").iterdir()) == ["boolean_queries.yml", "profile.example.yml", "target_companies.example.yml"]
    assert not any(dest.rglob("__pycache__")) and not any(dest.rglob("*.pyc"))
    assert not (dest / ".git").exists()


def test_the_workflow_runs_only_after_a_successful_worker_deploy_and_keeps_the_token_secret():
    wf = WORKFLOW.read_text(encoding="utf-8")
    assert "workflows: [Deploy]" in wf and "branches: [main]" in wf                 # after migrations on the worker VM
    assert "github.event.workflow_run.conclusion == 'success'" in wf
    assert "head_sha" in wf                                                       # deploys the exact commit that was migrated
    assert "contents: read" in wf and "cancel-in-progress: false" in wf
    assert wf.count("secrets.VERCEL_TOKEN") >= 3 and "echo \"$VERCEL_TOKEN\"" not in wf and "set -x" not in wf
    assert "RUNNER_TEMP" in wf and "git archive HEAD" in wf                       # staged outside the repo: no commit author
    assert "--prod" in wf and "readyz" in wf
    assert "VERCEL_TOKEN is not set: skipping" in wf                              # a missing token skips instead of failing
    # The CLI reads VERCEL_ORG_ID from the environment and then insists on VERCEL_PROJECT_ID (the first live run failed on it).
    assert "VERCEL_PROJECT_ID: ${{ env.VERCEL_API_PROJECT_ID }}" in wf and "VERCEL_PROJECT_ID: ${{ env.VERCEL_WEB_PROJECT_ID }}" in wf
