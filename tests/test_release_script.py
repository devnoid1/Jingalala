"""scripts/release.sh is the release path when GitHub Actions can't run: keep it in step with the workflows it replaces."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "scripts" / "release.sh").read_text(encoding="utf-8")
VERCEL_WORKFLOW = (ROOT / ".github" / "workflows" / "deploy-vercel.yml").read_text(encoding="utf-8")


def test_worker_migrations_run_before_the_api_and_the_website():
    worker = SCRIPT.index("infra/gcp/deploy.sh")
    api = SCRIPT.index("infra/vercel-api/stage.sh")
    web = SCRIPT.index('git archive')
    assert worker < api < web


def test_it_deploys_the_same_vercel_projects_as_the_workflow():
    for ident in ("team_goqSkXjkcVA9Nl7xK7FG61IM", "prj_clmNEE5SWSWdJqaDKBP13tje0KCF", "prj_HC66lrBoUly8nDt3dAiHbGaHjT6a"):
        assert ident in SCRIPT and ident in VERCEL_WORKFLOW


def test_it_only_releases_a_pushed_commit_with_a_clean_tree():
    assert 'git rev-parse origin/main' in SCRIPT
    assert "HEAD is not origin/main" in SCRIPT
    assert "git status --porcelain" in SCRIPT


def test_it_holds_no_secret():
    assert "dodo_live" not in SCRIPT and "BEGIN OPENSSH" not in SCRIPT
    assert "VERCEL_TOKEN:-" in SCRIPT  # read from the environment only, never written down
