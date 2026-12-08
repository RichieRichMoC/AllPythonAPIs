param(
    [string]$RemoteUrl = "https://github.com/RichieRichMoC/AllPythonAPIs.git",
    [string]$Branch = "main",
    [string]$CommitMessage = "Update VoiceCloningService API and Streamlit troubleshooting UI"
)

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $scriptDir

function Resolve-GitPath {
    $cmd = Get-Command git -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    $candidates = @(
        "C:\Program Files\Git\cmd\git.exe",
        "C:\Program Files\Microsoft Visual Studio\18\Enterprise\Common7\IDE\CommonExtensions\Microsoft\TeamFoundation\Team Explorer\Git\cmd\git.exe",
        "C:\Program Files\Microsoft Visual Studio\2022\Enterprise\Common7\IDE\CommonExtensions\Microsoft\TeamFoundation\Team Explorer\Git\cmd\git.exe",
        "C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\TeamFoundation\Team Explorer\Git\cmd\git.exe"
    )
    foreach ($p in $candidates) {
        if (Test-Path $p) { return $p }
    }
    throw "git.exe was not found on PATH or Visual Studio installation."
}

$git = Resolve-GitPath

if (-not (Test-Path (Join-Path $scriptDir ".git"))) {
    Write-Host "Initializing standalone Git repository..." -ForegroundColor Cyan
    & $git init -b $Branch
}

$currentOrigin = ""
try {
    $currentOrigin = (& $git remote get-url origin 2>$null | Out-String).Trim()
} catch {
    $currentOrigin = ""
}

if ([string]::IsNullOrWhiteSpace($currentOrigin)) {
    & $git remote add origin $RemoteUrl
} elseif ($currentOrigin -ne $RemoteUrl) {
    & $git remote set-url origin $RemoteUrl
}

& $git branch -M $Branch
& $git add -A

$status = (& $git status --porcelain | Out-String).Trim()
if (-not [string]::IsNullOrWhiteSpace($status)) {
    & $git commit -m $CommitMessage
    if ($LASTEXITCODE -ne 0) { throw "git commit failed with exit code $LASTEXITCODE." }
} else {
    Write-Host "Working tree already committed cleanly." -ForegroundColor Green
}

Write-Host "Fetching $RemoteUrl ..." -ForegroundColor Cyan
& $git fetch origin
if ($LASTEXITCODE -eq 0) {
    $remoteRef = (& $git ls-remote --heads origin $Branch | Out-String).Trim()
    if (-not [string]::IsNullOrWhiteSpace($remoteRef)) {
        & $git merge --no-edit "origin/$Branch" -X ours --allow-unrelated-histories
        if ($LASTEXITCODE -ne 0) { throw "git merge origin/$Branch failed with exit code $LASTEXITCODE." }
    }
}

Write-Host "Pushing branch '$Branch' to $RemoteUrl ..." -ForegroundColor Cyan
& $git push -u origin $Branch
if ($LASTEXITCODE -ne 0) { throw "git push failed with exit code $LASTEXITCODE." }
Write-Host "Done! Repository published to $RemoteUrl" -ForegroundColor Green
