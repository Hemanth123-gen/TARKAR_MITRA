# Takrar Mitra - ONE command to run the whole app on any Windows laptop with Docker Desktop:
#
#     .\start.ps1        (if Windows blocks scripts:  powershell -ExecutionPolicy Bypass -File .\start.ps1)
#
# First run: creates .env with fresh secrets for THIS laptop (never committed), builds and starts every service,
# downloads the AI models, creates demo staff + tickets. Later runs just start the stack again (secrets kept).
# Then open https://localhost  (the browser warns once about the local certificate: that is expected).
$ErrorActionPreference = "Continue"   # Docker writes progress to stderr; every step's exit code is checked below
Set-Location $PSScriptRoot

function Say($msg) { Write-Host "`n== $msg" }
function Fail($msg) { Write-Host "`nERROR: $msg" -ForegroundColor Red; exit 1 }
function Run($exe, [string[]]$argList) {
    & $exe @argList
    if ($LASTEXITCODE -ne 0) { Fail "$exe $($argList -join ' ') failed (exit $LASTEXITCODE)" }
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Fail "Docker is not installed: get Docker Desktop from https://docs.docker.com/get-docker/" }
docker info *> $null
if ($LASTEXITCODE -ne 0) { Fail "Docker is not running: start Docker Desktop and run .\start.ps1 again" }

$hostOllama = "0"
try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:11434/api/tags | Out-Null; $hostOllama = "1" } catch { }

if (-not (Test-Path .env)) {
    Say "1/5 Creating .env with fresh secrets for this laptop (git-ignored, nothing printed)"
    # the script is mounted read-only (Windows PowerShell 5.1 mangles quotes in long command-line arguments)
    $envText = Get-Content -Raw .env.example | docker run --rm -i -e HOST_OLLAMA=$hostOllama `
        -v "${PSScriptRoot}\scripts\quickstart:/q:ro" python:3.12-alpine python /q/make_env.py
    if ($LASTEXITCODE -ne 0 -or -not $envText) { Fail "could not create .env" }
    $bytes = New-Object byte[] 18
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $opsPw = [Convert]::ToBase64String($bytes).Replace("+", "-").Replace("/", "_").TrimEnd("=")
    $opsHash = (docker run --rm caddy:2.11.9-alpine caddy hash-password --plaintext $opsPw | Out-String).Trim()
    if (-not $opsHash.StartsWith('$2')) { Fail "could not create the operations password" }
    $content = (($envText -join "`n").TrimEnd() + "`nOPS_PASSWORD_HASH='$opsHash'`n")
    [System.IO.File]::WriteAllText("$PSScriptRoot\.env", $content.Replace("`r`n", "`n"))   # LF: read on Linux
    New-Item -ItemType Directory -Force secrets | Out-Null
    [System.IO.File]::WriteAllText("$PSScriptRoot\secrets\ops_credentials.txt",
        "Operations screens (Mailpit inbox): https://localhost/ops/mailpit/`nuser: ops`npassword: $opsPw`n")
    Remove-Variable opsPw, opsHash
} else {
    Say "1/5 .env already exists: keeping its secrets"
}

if (-not (Test-Path infra/caddy/worker-ca.crt -PathType Leaf)) {
    Say "1b Creating the private certificates for the AI worker link (git-ignored)"
    if (Test-Path infra/caddy/worker-ca.crt) {   # folder left by an earlier failed run (Docker made it): clean up
        & docker compose -f infra/docker/docker-compose.yml --env-file .env rm -sf caddy *> $null
        Remove-Item -Recurse -Force infra/caddy/worker-ca.crt
    }
    Run docker @("run", "--rm", "-v", "${PSScriptRoot}:/w", "-w", "/w", "python:3.12-alpine", "sh", "-c",
        "pip install --quiet --disable-pip-version-check cryptography==51.0.1 && python scripts/make_worker_certs.py")
}

$compose = @("compose", "-f", "infra/docker/docker-compose.yml", "--env-file", ".env")

Say "2/5 Building and starting the services (first time: 10-20 minutes)"
Run docker ($compose + @("up", "-d", "--build"))

if (Select-String -Path .env -Pattern '^LLM_BACKUP_URL=http://ollama:11434' -Quiet) {
    Say "3/5 Starting the AI model server and downloading the models (first time: ~3 GB)"
    Run docker ($compose + @("--profile", "server", "up", "-d", "ollama", "ollama-pull"))
} else {
    Say "3/5 Using the Ollama already running on this laptop (models: see README, 'ollama pull ...')"
}

Say "4/5 Waiting for the app to be ready"
$ready = $false
for ($i = 0; $i -lt 120; $i++) {
    curl.exe -skf https://localhost/api/v1/health/ready *> $null
    if ($LASTEXITCODE -eq 0) { $ready = $true; break }
    Start-Sleep -Seconds 5
}
if (-not $ready) { Fail "the app did not become ready in 10 minutes; see: docker compose -f infra/docker/docker-compose.yml logs api" }

Say "5/5 Creating demo staff accounts and demo tickets (only the first time)"
New-Item -ItemType Directory -Force secrets | Out-Null
$creds = (& docker @($compose + @("exec", "-T", "api", "python", "-m", "app.mock.mock_data_service", "staff")) | Out-String)
if ($LASTEXITCODE -ne 0) { Fail "could not create the staff accounts" }
if ($creds.Trim()) { [System.IO.File]::AppendAllText("$PSScriptRoot\secrets\staff_credentials.txt", $creds) }
Remove-Variable creds
& docker @($compose + @("exec", "-T", "api", "python", "-m", "app.mock.mock_data_service", "tickets")) | Out-Null

Write-Host @"

Takrar Mitra is running.
  Citizen app        https://localhost
  Officer login      https://localhost/login     (passwords: secrets\staff_credentials.txt)
  Trust centre       https://localhost/trust-centre
  Mailpit (SMS/mail) https://localhost/ops/mailpit/   (login: secrets\ops_credentials.txt)
Stop:   docker compose -f infra/docker/docker-compose.yml --env-file .env down
Voice speech-to-text needs the optional laptop AI worker (README, "AI worker"); without it the app asks to type.
"@
