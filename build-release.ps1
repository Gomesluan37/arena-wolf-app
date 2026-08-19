param(
    [string]$OutputRoot = "dist"
)

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Timestamp = Get-Date -Format "yyyy-MM-dd_HHmm"
$ReleaseRoot = Join-Path $ProjectRoot $OutputRoot
$ReleaseDir = Join-Path $ReleaseRoot ("arena-wolf-app-release_" + $Timestamp)

New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null

$excludeDirs = @(
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".runtime",
    "dist",
    "build"
)

$excludeFiles = @(
    ".env",
    "pip_install_log.txt"
)

Get-ChildItem -LiteralPath $ProjectRoot -Force | ForEach-Object {
    if ($excludeDirs -contains $_.Name) {
        return
    }

    if ($excludeFiles -contains $_.Name) {
        return
    }

    $destination = Join-Path $ReleaseDir $_.Name

    if ($_.PSIsContainer) {
        Copy-Item -LiteralPath $_.FullName -Destination $destination -Recurse -Force
    } else {
        Copy-Item -LiteralPath $_.FullName -Destination $destination -Force
    }
}

Write-Host "Release pronto em: $ReleaseDir"
Write-Host "Copie o .env da arena para dentro dessa pasta antes de rodar."
