$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $scriptDir

$pythonCmd = $null
foreach ($candidate in @("py", "python", "python3")) {
    $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notlike "*\WindowsApps\*") {
        $pythonCmd = $cmd.Source
        break
    }
}

if (-not $pythonCmd) {
    $knownPaths = @(
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python310\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "C:\Program Files\Python311\python.exe",
        "C:\Program Files\Python310\python.exe"
    )
    foreach ($p in $knownPaths) {
        if (Test-Path $p) {
            $pythonCmd = $p
            break
        }
    }
}

if (-not $pythonCmd) {
    Write-Error "Python 3.10 or 3.11 was not found on PATH (excluding Windows Store stub). Install Python 3.11 from https://www.python.org/downloads/ and re-run setup.ps1."
}

$venvPath = Join-Path $scriptDir ".venv"
if (-not (Test-Path $venvPath)) {
    Write-Host "Creating Python virtual environment at $venvPath..."
    & $pythonCmd -m venv $venvPath
}

$venvPython = Join-Path $venvPath "Scripts\python.exe"
& $venvPython -m pip install --upgrade pip
$reqFile = Join-Path $scriptDir "requirements-local.txt"
if (-not (Test-Path $reqFile)) {
    $reqFile = Join-Path $scriptDir "requirements.txt"
}
& $venvPython -m pip install -r $reqFile

$ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
if (-not $ffmpeg) {
    Write-Warning "ffmpeg was not found on PATH. Install ffmpeg (e.g. 'winget install Gyan.FFmpeg') so .mp3/.m4a/.ogg uploads can be converted for XTTS-v2."
}

Write-Host "Setup complete. Run .\run.ps1 to start the local Voice Cloning Service on http://127.0.0.1:8005" -ForegroundColor Green
