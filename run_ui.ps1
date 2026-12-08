$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $scriptDir

$venvPython = Join-Path $scriptDir ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Error "Virtual environment not found. Run .\setup.ps1 first."
}

$env:COQUI_TOS_AGREED = "1"
$env:VOICE_API_URL = "http://127.0.0.1:8005"

$apiProcess = $null
$apiListening = $false
try {
    $tcp = New-Object System.Net.Sockets.TcpClient
    $async = $tcp.BeginConnect("127.0.0.1", 8005, $null, $null)
    if ($async.AsyncWaitHandle.WaitOne(350)) {
        $tcp.EndConnect($async)
        $apiListening = $true
    }
    $tcp.Close()
} catch {
    $apiListening = $false
}

if (-not $apiListening) {
    Write-Host "Starting FastAPI backend on http://127.0.0.1:8005 ..." -ForegroundColor Cyan
    $apiProcess = Start-Process -FilePath $venvPython `
        -ArgumentList "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "8005" `
        -WorkingDirectory $scriptDir `
        -PassThru `
        -NoNewWindow
    Start-Sleep -Seconds 2
} else {
    Write-Host "FastAPI backend is already running on http://127.0.0.1:8005" -ForegroundColor Green
}

try {
    Write-Host "Starting Streamlit Troubleshooting UI on http://127.0.0.1:8501 ..." -ForegroundColor Cyan
    & $venvPython -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.port 8501
} finally {
    if ($apiProcess -and -not $apiProcess.HasExited) {
        Write-Host "Stopping FastAPI backend (PID $($apiProcess.Id))..." -ForegroundColor Yellow
        Stop-Process -Id $apiProcess.Id -Force -ErrorAction SilentlyContinue
    }
}
