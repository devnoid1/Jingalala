<#
  Stage a clean copy of the FastAPI backend into .vercel-api/ and deploy it to its own Vercel project.

  Why staging: the repo root is shared with the frontend project (root vercel.json + .vercelignore
  are frontend-only), and the backend must not upload personal data (data/, config/profile*.yml),
  tests, or the frontends. .vercel-api/ is git-ignored and keeps its .vercel/ link between deploys.

  Usage (repo root):
    .\infra\vercel-api\deploy.ps1 -StageOnly        # build the bundle, no deploy
    .\infra\vercel-api\deploy.ps1                   # preview deploy
    .\infra\vercel-api\deploy.ps1 -Prod             # production deploy
  First run needs: npx vercel login ; then npx vercel link inside .vercel-api (project "jobify-api").
#>
param(
  [switch]$Prod,
  [switch]$StageOnly
)

$ErrorActionPreference = "Stop"
$root  = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$stage = Join-Path $root ".vercel-api"
$src   = $PSScriptRoot

New-Item -ItemType Directory -Force $stage | Out-Null

# Mirror the backend code. /XD keeps .vercel (project link); caches and bytecode are dropped.
robocopy (Join-Path $root "src") (Join-Path $stage "src") /MIR /XD __pycache__ .pytest_cache /XF *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy src failed ($LASTEXITCODE)" }

# Staged as jobify_app.py, not main.py: Vercel auto-detects a root-level main.py as the FastAPI
# entrypoint and would bypass api/index.py (which sets up the writable working directory).
Copy-Item (Join-Path $root "main.py")          (Join-Path $stage "jobify_app.py") -Force
if (Test-Path (Join-Path $stage "main.py")) { Remove-Item (Join-Path $stage "main.py") -Force }
Copy-Item (Join-Path $root "requirements.txt") $stage -Force

# Non-personal config only: example templates + shared query list. Never profile*.yml / target_companies.yml.
$cfg = Join-Path $stage "config"
if (Test-Path $cfg) { Remove-Item $cfg -Recurse -Force }
New-Item -ItemType Directory -Force $cfg | Out-Null
foreach ($f in "profile.example.yml", "target_companies.example.yml", "boolean_queries.yml") {
  Copy-Item (Join-Path $root "config\$f") $cfg -Force
}

# Vercel entrypoint + config (Python pinned to 3.12: psycopg2-binary 2.9.9 has no 3.14 wheel).
# Entrypoint at the project root (zero-config FastAPI detection keeps the original request path).
if (Test-Path (Join-Path $stage "api")) { Remove-Item (Join-Path $stage "api") -Recurse -Force }
Copy-Item (Join-Path $src "index.py") (Join-Path $stage "index.py") -Force
Copy-Item (Join-Path $src "vercel.json")  $stage -Force
Set-Content -Path (Join-Path $stage ".python-version") -Value "3.12" -Encoding ascii

Write-Host "Staged backend bundle: $stage"
if ($StageOnly) { return }

Push-Location $stage
try {
  if (-not (Test-Path ".vercel\project.json")) {
    throw "Not linked. Run: cd .vercel-api ; npx vercel link  (create/choose project 'jobify-api')"
  }
  if ($Prod) { npx vercel deploy --prod } else { npx vercel deploy }
} finally { Pop-Location }
