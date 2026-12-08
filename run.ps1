$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $scriptDir

$venvPython = Join-Path $scriptDir ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Error "Virtual environment not found. Run .\setup.ps1 first."
}

$env:COQUI_TOS_AGREED = "1"
Write-Host "Starting WeightGoals Voice Cloning Service (Coqui XTTS-v2) on http://127.0.0.1:8005 ..." -ForegroundColor Cyan
& $venvPython -m uvicorn app:app --host 127.0.0.1 --port 8005
