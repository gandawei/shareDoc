# PowerShell script: Install ShareDoc as a Windows service (using NSSM)
# Run this script as Administrator
# Usage: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass ; .\deploy\install-service.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

$ServiceName = "ShareDocServer"
$Port = 8002

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  ShareDoc Server - Install Windows Service" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# --- Check admin ---
if (-NOT ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole] "Administrator")) {
    Write-Host "[ERROR] Please run this script as Administrator" -ForegroundColor Red
    pause
    exit 1
}

# --- Check .env ---
if (-not (Test-Path "server\.env")) {
    Write-Host "[ERROR] server\.env not found. Run: copy server\.env.example server\.env then edit it." -ForegroundColor Red
    pause
    exit 1
}

# --- Create directories ---
if (-not (Test-Path "uploads")) { New-Item -ItemType Directory -Path "uploads" | Out-Null }
if (-not (Test-Path "logs")) { New-Item -ItemType Directory -Path "logs" | Out-Null }

# --- Find system Python ---
$SystemPython = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $SystemPython) {
    Write-Host "[ERROR] Python not found. Install Python 3.11+ with 'Add to PATH' checked." -ForegroundColor Red
    pause
    exit 1
}
Write-Host "[OK] System Python: $SystemPython" -ForegroundColor Green

# --- Auto-create venv ---
if (-not (Test-Path "venv\Scripts\python.exe")) {
    Write-Host "[INFO] Creating virtual environment..." -ForegroundColor Yellow
    & $SystemPython -m venv venv
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Failed to create venv" -ForegroundColor Red
        pause
        exit 1
    }
    Write-Host "[OK] Virtual environment created" -ForegroundColor Green
}
$Python = (Resolve-Path "venv\Scripts\python.exe").ToString()
Write-Host "[OK] Using: $Python" -ForegroundColor Green

# --- Install dependencies ---
Write-Host "[INFO] Installing dependencies..." -ForegroundColor Yellow
& $Python -m pip install -r server\requirements.txt -q
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] pip install failed" -ForegroundColor Red
    pause
    exit 1
}
Write-Host "[OK] Dependencies installed" -ForegroundColor Green

# --- Download NSSM ---
$NssmZip = "$env:TEMP\nssm.zip"
$NssmExtract = "$env:TEMP\nssm_extract"
$NssmExe = $null

Write-Host "[INFO] Downloading NSSM (service manager)..." -ForegroundColor Yellow
if (Test-Path $NssmExtract) { Remove-Item $NssmExtract -Recurse -Force -ErrorAction SilentlyContinue }
if (Test-Path $NssmZip) { Remove-Item $NssmZip -Force -ErrorAction SilentlyContinue }

try {
    Invoke-WebRequest -Uri "https://nssm.cc/release/nssm-2.24.zip" -OutFile $NssmZip
} catch {
    Write-Host "[ERROR] Download failed: $_" -ForegroundColor Red
    Write-Host "[INFO] Please download NSSM manually from https://nssm.cc/download" -ForegroundColor Yellow
    pause
    exit 1
}

Expand-Archive -Path $NssmZip -DestinationPath $NssmExtract -Force
# Find nssm.exe (e.g., nssm-2.24/win64/nssm.exe)
$NssmExe = Get-ChildItem -Path $NssmExtract -Recurse -Name "nssm.exe" | Select-Object -First 1
if (-not $NssmExe) {
    Write-Host "[ERROR] nssm.exe not found in archive" -ForegroundColor Red
    pause
    exit 1
}
$NssmExe = Resolve-Path (Join-Path $NssmExtract $NssmExe)
Write-Host "[OK] NSSM ready: $NssmExe" -ForegroundColor Green

# --- Remove existing service if present ---
$existing = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "[INFO] Removing existing service..." -ForegroundColor Yellow
    try {
        & $NssmExe stop $ServiceName 2>&1 | Out-Null
        & $NssmExe remove $ServiceName confirm 2>&1 | Out-Null
    } catch { }
    Start-Sleep -Seconds 2
}
# Also try sc.exe to clean up any broken/stuck service entries
sc.exe delete $ServiceName 2>$null | Out-Null
Start-Sleep -Seconds 1

# --- Install service ---
$AppDir = Resolve-Path "."
Write-Host "[INFO] Installing Windows service..." -ForegroundColor Yellow

$installArgs = @(
    "install", $ServiceName, $Python,
    "-m", "uvicorn", "server.main:app",
    "--host", "0.0.0.0", "--port", "$Port",
    "--log-level", "info"
)
$installResult = & $NssmExe @installArgs 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] nssm install failed:" -ForegroundColor Red
    Write-Host $installResult -ForegroundColor Red
    pause
    exit 1
}

# Configure service
& $NssmExe set $ServiceName AppDirectory $AppDir 2>&1 | Out-Null
& $NssmExe set $ServiceName AppStdout "$AppDir\logs\service.log" 2>&1 | Out-Null
& $NssmExe set $ServiceName AppStderr "$AppDir\logs\service_error.log" 2>&1 | Out-Null
& $NssmExe set $ServiceName AppRotateFiles 1 2>&1 | Out-Null
& $NssmExe set $ServiceName AppRotateOnline 1 2>&1 | Out-Null

& $NssmExe set $ServiceName Start SERVICE_AUTO_START 2>&1 | Out-Null
Write-Host "[OK] Service configured" -ForegroundColor Green

# --- Verify service exists ---
$installed = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if (-not $installed) {
    Write-Host "[ERROR] Service not found in Windows after install. Check Event Viewer for details." -ForegroundColor Red
    pause
    exit 1
}

# --- Start service ---
Write-Host "[INFO] Starting service..." -ForegroundColor Yellow
& $NssmExe start $ServiceName 2>&1 | Out-Null
Start-Sleep -Seconds 2
$status = (Get-Service -Name $ServiceName).Status
Write-Host "[OK] Service status: $status" -ForegroundColor Green

# --- Cleanup temp files ---
Remove-Item $NssmExtract -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $NssmZip -Force -ErrorAction SilentlyContinue

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  [DONE] Deployment complete" -ForegroundColor Green
Write-Host "  Service : $ServiceName ($status)" -ForegroundColor Green
Write-Host "  URL     : http://localhost:$Port" -ForegroundColor Green
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Useful commands:" -ForegroundColor Yellow
Write-Host "  Check status : Get-Service $ServiceName" -ForegroundColor White
Write-Host "  View logs    : Get-Content .\logs\service.log -Tail 20" -ForegroundColor White
Write-Host "  Uninstall    : $NssmExe remove $ServiceName confirm" -ForegroundColor White
Write-Host ""

pause
