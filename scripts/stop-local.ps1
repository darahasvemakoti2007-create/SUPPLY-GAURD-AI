<#
.SYNOPSIS
  Stops only the SUPPLYGUARD AI backend and frontend processes launched by start-local.ps1.

.DESCRIPTION
  Reads tracked PID files from .runtime/backend.pid and .runtime/frontend.pid and
  terminates their process groups inside WSL Ubuntu without touching unrelated
  Python or Node processes.
#>

[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$RepoRootWin = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$norm = $RepoRootWin -replace '\\', '/'
if ($norm -match '^([A-Za-z]):/(.*)$') {
    $RepoRootWsl = "/mnt/$($matches[1].ToLower())/$($matches[2])"
} else {
    Write-Host "[ERROR] Could not convert path to WSL path: $RepoRootWin" -ForegroundColor Red
    exit 1
}
$RuntimeDirWsl = "$RepoRootWsl/.runtime"

$stopScript = @'
set -u
RUNTIME='__RUNTIME__'
stop_pid_file() {
  local label="$1"
  local file="$2"
  if [ ! -f "$file" ]; then
    echo "NOT_TRACKED:$label"
    return 0
  fi
  local pid
  pid=$(tr -d '[:space:]' < "$file")
  rm -f "$file"
  if ! [[ "$pid" =~ ^[0-9]+$ ]]; then
    echo "INVALID_PID:$label"
    return 1
  fi
  if ! kill -0 "$pid" 2>/dev/null; then
    echo "ALREADY_STOPPED:$label:$pid"
    return 0
  fi
  # Terminate the dedicated process group created by setsid
  kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "STOPPED:$label:$pid"
      return 0
    fi
    sleep 0.3
  done
  kill -KILL -- "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null || true
  sleep 0.2
  if kill -0 "$pid" 2>/dev/null; then
    echo "FAILED:$label:$pid"
    return 1
  fi
  echo "FORCE_STOPPED:$label:$pid"
  return 0
}

rc=0
stop_pid_file "Backend" "$RUNTIME/backend.pid" || rc=1
stop_pid_file "Frontend" "$RUNTIME/frontend.pid" || rc=1
exit $rc
'@.Replace('__RUNTIME__', $RuntimeDirWsl).Replace("`r`n", "`n").Replace("`r", "`n")

$output = @($stopScript | & wsl.exe -e bash -c "sed '1s/^\xef\xbb\xbf//' | tr -d '\r' | bash")
$exitCode = $LASTEXITCODE

foreach ($line in $output) {
    if ($line -match '^STOPPED:(.+):(\d+)$')         { Write-Host "  [OK] $($matches[1]) stopped cleanly (PID $($matches[2]))." -ForegroundColor Green }
    elseif ($line -match '^FORCE_STOPPED:(.+):(\d+)$') { Write-Host "  [WARN] $($matches[1]) force-stopped (PID $($matches[2]))." -ForegroundColor Yellow }
    elseif ($line -match '^ALREADY_STOPPED:(.+):(\d+)$') { Write-Host "  [OK] $($matches[1]) was already stopped (PID $($matches[2]))." -ForegroundColor Gray }
    elseif ($line -match '^NOT_TRACKED:(.+)$')        { Write-Host "  [INFO] $($matches[1]) has no tracked PID file (nothing started by start-local.ps1)." -ForegroundColor Gray }
    else                                              { Write-Host "  $line" -ForegroundColor Red }
}

if ($exitCode -ne 0) {
    exit $exitCode
}
Write-Host "[SUPPLYGUARD] Local shutdown complete." -ForegroundColor Cyan
