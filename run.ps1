param(
    [switch]$Check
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

if ($Check) {
    & $PythonExe -c "import app.main; print('app-ok')"
    exit $LASTEXITCODE
}

& $PythonExe -m app.main
exit $LASTEXITCODE
