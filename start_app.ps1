# MeetJewelry Studio v4 · One-Click Local Launcher (100% project-local, Zero C-Drive writes)
param(
    [int]$Port = 8765,
    [string]$BindHost = '127.0.0.1',
    [switch]$RebuildFrontend
)

$ErrorActionPreference = 'Stop'
$proj = Split-Path -Parent $MyInvocation.MyCommand.Path

# Enforce strictly project-local temporary & tool caches (never write to C:\)
$tmpDir = Join-Path $proj '.cache\tmp'
$mplDir = Join-Path $proj '.cache\matplotlib'
$npmDir = Join-Path $proj '.cache\npm'
New-Item -ItemType Directory -Force -Path $tmpDir, $mplDir, $npmDir | Out-Null

$env:TEMP = $tmpDir
$env:TMP = $tmpDir
$env:MPLCONFIGDIR = $mplDir
$env:npm_config_cache = $npmDir
$env:PYTHONUTF8 = '1'
if (-not $env:BLENDER_PATH) {
    $env:BLENDER_PATH = 'D:\Blender\blender.exe'
}

if ($RebuildFrontend) {
    Write-Host "Rebuilding frontend (TypeScript check + Vite production bundle)..." -ForegroundColor Yellow
    Push-Location (Join-Path $proj 'frontend')
    & npx tsc --noEmit
    if ($LASTEXITCODE -ne 0) { Pop-Location; throw "TypeScript check failed." }
    & npm run build
    if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Vite build failed." }
    Pop-Location
}

$vpy = Join-Path $proj '.venv\Scripts\python.exe'
if (-not (Test-Path $vpy)) {
    throw "Project venv not found at $vpy. See README.md for zero-C-drive setup instructions."
}

# Detect if an older server is already bound to $Port so users never hit stale JS bundles
$existingConn = Get-NetTCPConnection -LocalAddress $BindHost -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($existingConn) {
    $ownerProc = Get-Process -Id $existingConn.OwningProcess -ErrorAction SilentlyContinue
    Write-Host "[WARN] Port $Port is already occupied by PID $($existingConn.OwningProcess) ($($ownerProc.ProcessName))." -ForegroundColor Yellow
    Write-Host "       Please stop the old window (Ctrl+C) or run with -Port $($Port + 1) so you load the latest build." -ForegroundColor Yellow
}

Write-Host "Starting MeetJewelry Studio v4 Workbench at http://$BindHost`:$Port ..." -ForegroundColor Cyan
Push-Location (Join-Path $proj 'backend')
try {
    & $vpy -m uvicorn api.server:app --host $BindHost --port $Port
} finally {
    Pop-Location
}
