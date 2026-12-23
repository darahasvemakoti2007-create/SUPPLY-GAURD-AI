<#
.SYNOPSIS
  Starts SUPPLYGUARD AI locally (FastAPI backend + Vite frontend) using WSL Ubuntu 24.04.

.DESCRIPTION
  Local-only startup orchestrator. Validates WSL Ubuntu, Python/Node/pnpm, virtual
  environment, dependencies, backend/.env (including JWT_SECRET_KEY length without
  printing the value), runs pending Alembic migrations, launches both servers in
  the background with tracked PID files under .runtime/, and polls health endpoints.
#>

[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$RepoRootWin = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$RuntimeDirWin = Join-Path $RepoRootWin '.runtime'
$BackendEnvWin = Join-Path $RepoRootWin 'backend\.env'
$BackendPidFile = Join-Path $RuntimeDirWin 'backend.pid'
$FrontendPidFile = Join-Path $RuntimeDirWin 'frontend.pid'
$BackendLogFile = Join-Path $RuntimeDirWin 'backend.log'
$FrontendLogFile = Join-Path $RuntimeDirWin 'frontend.log'

function Write-Step([string]$Msg) { Write-Host "[SUPPLYGUARD] $Msg" -ForegroundColor Cyan }
function Write-Ok([string]$Msg)   { Write-Host "  [OK] $Msg" -ForegroundColor Green }
function Write-Warn([string]$Msg) { Write-Host "  [WARN] $Msg" -ForegroundColor Yellow }
function Fail([string]$Msg)       { Write-Host "  [ERROR] $Msg" -ForegroundColor Red; exit 1 }

function Convert-ToWslPath([string]$WinPath) {
    $norm = $WinPath -replace '\\', '/'
    if ($norm -match '^([A-Za-z]):/(.*)$') {
        $drive = $matches[1].ToLower()
        return "/mnt/$drive/$($matches[2])"
    }
    Fail "Could not convert path to WSL path: $WinPath"
}

function Invoke-WslBash([string]$Script) {
    $clean = $Script -replace "`r`n", "`n" -replace "`r", "`n"
    $clean | & wsl.exe -e bash -c "sed '1s/^\xef\xbb\xbf//' | tr -d '\r' | bash" | Out-Host
    return [int]$LASTEXITCODE
}

function Test-HttpReady([string]$Url) {
    try {
        $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
        return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 500)
    } catch {
        return $false
    }
}

$RepoRootWsl = Convert-ToWslPath $RepoRootWin
$RuntimeDirWsl = "$RepoRootWsl/.runtime"

Write-Step "Checking WSL Ubuntu environment..."
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    Fail "wsl.exe not found. Install WSL2 with Ubuntu 24.04 before running this script."
}
$wslList = (& wsl.exe -l -q 2>&1 | Out-String) -replace "`0", ''
if ($LASTEXITCODE -ne 0 -or -not ($wslList -match 'Ubuntu')) {
    Fail "WSL Ubuntu distribution not found. Installed distributions:`n$wslList"
}
Write-Ok "WSL Ubuntu detected."

Write-Step "Checking runtime dependencies inside WSL..."
$depCheck = @'
set -e
ROOT='__ROOT__'
if [ ! -x "$ROOT/backend/.venv-linux/bin/python" ]; then
  echo "MISSING_VENV"
  exit 10
fi
if [ ! -d "$ROOT/frontend/node_modules" ]; then
  echo "MISSING_NODE_MODULES"
  exit 11
fi
command -v node >/dev/null 2>&1 || { echo "MISSING_NODE"; exit 12; }
command -v pnpm >/dev/null 2>&1 || { echo "MISSING_PNPM"; exit 13; }
source "$ROOT/backend/.venv-linux/bin/activate"
echo "PYTHON=$(python --version 2>&1)"
echo "NODE=$(node --version 2>&1)"
echo "PNPM=$(pnpm --version 2>&1)"
python -c "import fastapi, uvicorn, sqlalchemy, alembic, argon2, jwt, networkx, sklearn, reportlab" || { echo "MISSING_PY_DEPS"; exit 14; }
'@.Replace('__ROOT__', $RepoRootWsl).Replace("`r`n", "`n").Replace("`r", "`n")
$depOutput = @($depCheck | & wsl.exe -e bash -c "sed '1s/^\xef\xbb\xbf//' | tr -d '\r' | bash")
$depExit = $LASTEXITCODE
if ($depExit -ne 0) {
    Write-Host ($depOutput -join "`n") -ForegroundColor Red
    Fail "Dependency check failed (exit $depExit). See docs/local-setup.md for first-time setup."
}
foreach ($line in $depOutput) {
    if ($line -match '^(PYTHON|NODE|PNPM)=') { Write-Ok $line }
}
Write-Ok "Required Python packages and frontend node_modules verified."

Write-Step "Validating local environment configuration..."
if (-not (Test-Path $BackendEnvWin)) {
    Fail @"
backend/.env is missing.
Create it from backend/.env.example and set a strong JWT_SECRET_KEY (>=32 chars):
  Copy-Item backend\.env.example backend\.env
Generate a random key with:
  wsl -e bash -c "cd '$RepoRootWsl/backend' && source .venv-linux/bin/activate && python -c 'import secrets; print(secrets.token_urlsafe(48))'"
"@
}

$envLines = Get-Content $BackendEnvWin | Where-Object { $_ -match '^[A-Za-z_][A-Za-z0-9_]*=' }
$envMap = @{}
foreach ($l in $envLines) {
    $idx = $l.IndexOf('=')
    $k = $l.Substring(0, $idx).Trim()
    $v = $l.Substring($idx + 1).Trim()
    $envMap[$k] = $v
}
$jwtKey = $envMap['JWT_SECRET_KEY']
if (-not $jwtKey -or $jwtKey.Length -lt 32) {
    Fail @"
JWT_SECRET_KEY in backend/.env is missing or shorter than 32 characters.
Generate a strong random key (never commit it):
  wsl -e bash -c "cd '$RepoRootWsl/backend' && source .venv-linux/bin/activate && python -c 'import secrets; print(secrets.token_urlsafe(48))'"
"@
}
Write-Ok "JWT_SECRET_KEY configured (length >= 32, value hidden)."

if ($envMap['GEMINI_API_KEY']) {
    Write-Ok "GEMINI_API_KEY is configured (value hidden)."
} else {
    Write-Warn "GEMINI_API_KEY is empty. AI Assistant /chat will return HTTP 503 until configured."
}

New-Item -ItemType Directory -Force -Path $RuntimeDirWin | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $RepoRootWin 'backend\data\db') | Out-Null

# Refuse to silently collide with already-running tracked or external listeners
foreach ($pair in @(@{ Port = 8000; Name = 'Backend'; Url = 'http://localhost:8000/api/v1/health' }, @{ Port = 5173; Name = 'Frontend'; Url = 'http://localhost:5173' })) {
    if (Test-HttpReady $pair.Url) {
        Fail "$($pair.Name) port $($pair.Port) is already responding at $($pair.Url). Run .\scripts\stop-local.ps1 first if this is a previous SUPPLYGUARD session."
    }
}

Write-Step "Running pending Alembic database migrations..."
$migExit = Invoke-WslBash @"
set -e
cd '$RepoRootWsl/backend'
source .venv-linux/bin/activate
alembic upgrade head
alembic current
"@
if ($migExit -ne 0) {
    Fail "Alembic migration failed (exit $migExit). Existing database was not deleted."
}
Write-Ok "SQLite database schema is up to date."

Write-Step "Starting FastAPI backend (http://localhost:8000)..."
$beExit = Invoke-WslBash @"
set -e
mkdir -p '$RuntimeDirWsl'
cd '$RepoRootWsl/backend'
setsid nohup '$RepoRootWsl/backend/.venv-linux/bin/python' -m uvicorn app.main:app --host 0.0.0.0 --port 8000 > '$RuntimeDirWsl/backend.log' 2>&1 < /dev/null &
echo `$! > '$RuntimeDirWsl/backend.pid'
sleep 0.5
"@
if ($beExit -ne 0) { Fail "Failed to launch FastAPI backend." }

Write-Step "Starting Vite frontend (http://localhost:5173)..."
$feExit = Invoke-WslBash @"
set -e
mkdir -p '$RuntimeDirWsl'
cd '$RepoRootWsl/frontend'
setsid nohup pnpm dev --host 0.0.0.0 --port 5173 > '$RuntimeDirWsl/frontend.log' 2>&1 < /dev/null &
echo `$! > '$RuntimeDirWsl/frontend.pid'
sleep 0.5
"@
if ($feExit -ne 0) {
    & (Join-Path $PSScriptRoot 'stop-local.ps1') | Out-Null
    Fail "Failed to launch Vite frontend."
}

Write-Step "Waiting for services to become ready..."
$backendReady = $false
$frontendReady = $false
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $deadline) {
    if (-not $backendReady)  { $backendReady  = Test-HttpReady 'http://127.0.0.1:8000/api/v1/health' }
    if (-not $frontendReady) { $frontendReady = Test-HttpReady 'http://127.0.0.1:5173' }
    if ($backendReady -and $frontendReady) { break }
    Start-Sleep -Milliseconds 1000
}

if (-not $backendReady -or -not $frontendReady) {
    Write-Host ""
    if (-not $backendReady -and (Test-Path $BackendLogFile)) {
        Write-Host "--- Backend log tail (.runtime/backend.log) ---" -ForegroundColor Yellow
        Get-Content $BackendLogFile -Tail 25
    }
    if (-not $frontendReady -and (Test-Path $FrontendLogFile)) {
        Write-Host "--- Frontend log tail (.runtime/frontend.log) ---" -ForegroundColor Yellow
        Get-Content $FrontendLogFile -Tail 25
    }
    Fail "Startup timed out (backendReady=$backendReady, frontendReady=$frontendReady). Run .\scripts\stop-local.ps1 to clean up."
}

Write-Host ""
Write-Host "=====================================================" -ForegroundColor Green
Write-Host "  SUPPLYGUARD AI is running locally" -ForegroundColor Green
Write-Host "=====================================================" -ForegroundColor Green
Write-Host "  Frontend:   http://localhost:5173"
Write-Host "  Backend:    http://localhost:8000"
Write-Host "  API Health: http://localhost:8000/api/v1/health"
Write-Host "  Logs:       .runtime\backend.log | .runtime\frontend.log"
Write-Host "  Stop:       .\scripts\stop-local.ps1"
Write-Host "=====================================================" -ForegroundColor Green
