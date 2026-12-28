# Build standalone native Windows desktop EXE for Compound Compass
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "[1/3] Building frontend production bundle..." -ForegroundColor Cyan
Push-Location "$root\frontend"
npm run build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Pop-Location

Write-Host "[2/3] Packaging native desktop EXE with PyInstaller + PyWebView..." -ForegroundColor Cyan
# Stop any running CompoundCompass.exe so PyInstaller can replace dist\CompoundCompass cleanly
$running = Get-Process -Name "CompoundCompass" -ErrorAction SilentlyContinue
if ($running) {
    Write-Host "Closing running CompoundCompass.exe before rebuild..." -ForegroundColor Yellow
    $running | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
}
# Protect any legacy DB placed inside dist\CompoundCompass\data before PyInstaller cleans dist
$legacyDistDb = Join-Path $root "dist\CompoundCompass\data\compass.db"
$userDataDir = Join-Path $env:LOCALAPPDATA "CompoundCompass\data"
if (Test-Path $legacyDistDb) {
    New-Item -ItemType Directory -Force -Path $userDataDir | Out-Null
    $targetUserDb = Join-Path $userDataDir "compass.db"
    if (-not (Test-Path $targetUserDb)) {
        Copy-Item $legacyDistDb $targetUserDb -Force
        Write-Host "Backed up existing DB to $targetUserDb" -ForegroundColor Yellow
    }
}
$pyi = Join-Path $root ".venv\Scripts\pyinstaller.exe"
if (-not (Test-Path $pyi)) {
    Write-Error "PyInstaller not found at $pyi. Run setup.bat first."
    exit 1
}

& $pyi `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name "CompoundCompass" `
    --add-data "frontend\dist;frontend\dist" `
    --collect-data "akshare" `
    --collect-submodules "uvicorn" `
    --collect-submodules "webview" `
    --hidden-import "clr" `
    --hidden-import "pythonnet" `
    --hidden-import "backend.app.main" `
    desktop_app.py

if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$exePath = Join-Path $root "dist\CompoundCompass\CompoundCompass.exe"
Write-Host "[3/3] Running automated smoke test on built EXE..." -ForegroundColor Cyan
$proc = Start-Process -FilePath $exePath -ArgumentList "--smoke-test" -PassThru -Wait
if ($proc.ExitCode -ne 0) {
    Write-Error "EXE smoke test failed with exit code $($proc.ExitCode)"
    exit $proc.ExitCode
}

Write-Host "BUILD_AND_EXE_SMOKE_PASS: $exePath" -ForegroundColor Green
