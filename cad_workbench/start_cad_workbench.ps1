# MeetJewelry Track-B · Isolated Ring CAD Gray-Clay Workbench (Port 8775, Zero Main Conflict)
param(
    [int]$Port = 8775,
    [string]$BindHost = '127.0.0.1'
)

$ErrorActionPreference = 'Stop'
$wbDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$proj = Split-Path -Parent $wbDir

$tmpDir = Join-Path $proj '.cache\tmp'
$mplDir = Join-Path $proj '.cache\matplotlib'
New-Item -ItemType Directory -Force -Path $tmpDir, $mplDir | Out-Null

$env:TEMP = $tmpDir
$env:TMP = $tmpDir
$env:MPLCONFIGDIR = $mplDir
$env:PYTHONUTF8 = '1'
if (-not $env:BLENDER_PATH) {
    $env:BLENDER_PATH = 'D:\Blender\blender.exe'
}

$vpy = Join-Path $proj '.venv\Scripts\python.exe'
if (-not (Test-Path $vpy)) {
    throw "Project venv not found at $vpy."
}

Write-Host "Starting Track-B Ring CAD Gray-Clay Workbench at http://$BindHost`:$Port ..." -ForegroundColor Cyan
Push-Location $wbDir
try {
    & $vpy -m uvicorn server:app --host $BindHost --port $Port
} finally {
    Pop-Location
}
