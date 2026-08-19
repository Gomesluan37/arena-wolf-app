param(
    [switch]$Reload
)

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonCandidates = @(
    (Join-Path $ProjectRoot "venv\Scripts\python.exe"),
    (Join-Path $ProjectRoot ".venv\Scripts\python.exe")
)

$PythonExe = $null

foreach ($Candidate in $PythonCandidates) {
    if (-not (Test-Path $Candidate)) {
        continue
    }

    & $Candidate --version *> $null
    if ($LASTEXITCODE -eq 0) {
        $PythonExe = $Candidate
        break
    }
}

if (-not $PythonExe) {
    Write-Error "Nenhum ambiente virtual utilizavel encontrado. Verifique venv\\Scripts\\python.exe ou .venv\\Scripts\\python.exe"
    exit 1
}

Set-Location $ProjectRoot

$HostAddress = if ($env:BACKEND_HOST) { $env:BACKEND_HOST } else { "0.0.0.0" }
$Port = if ($env:BACKEND_PORT) { $env:BACKEND_PORT } else { "8000" }

$Args = @("-m", "uvicorn", "app.api.main:app", "--host", $HostAddress, "--port", $Port)
if ($Reload) {
    $Args += "--reload"
}

& $PythonExe @Args
exit $LASTEXITCODE
