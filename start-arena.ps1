param(
    [switch]$NoBackend,
    [switch]$BackendOnly,
    [switch]$AppOnly
)

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$RunBackend = Join-Path $ProjectRoot "run-backend.ps1"
$RunApp = Join-Path $ProjectRoot "run.ps1"

if (-not (Test-Path $RunBackend)) {
    Write-Error "Arquivo run-backend.ps1 nao encontrado."
    exit 1
}

if (-not (Test-Path $RunApp)) {
    Write-Error "Arquivo run.ps1 nao encontrado."
    exit 1
}

$shouldStartBackend = -not $NoBackend -and -not $AppOnly
$shouldStartApp = -not $BackendOnly

if ($shouldStartBackend) {
    Start-Process powershell -ArgumentList @(
        "-NoExit",
        "-ExecutionPolicy", "Bypass",
        "-File", $RunBackend
    ) -WorkingDirectory $ProjectRoot

    Start-Sleep -Seconds 2
}

if ($shouldStartApp) {
    & powershell -ExecutionPolicy Bypass -File $RunApp
    exit $LASTEXITCODE
}

exit 0
